from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Protocol, TypeVar

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

from app.config import Settings

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


class LLMProviderError(RuntimeError):
    """Base exception for centralized LLM provider errors."""


class LLMUnavailableError(LLMProviderError):
    """Raised when the configured LLM runtime or model is unreachable/missing."""


class LLMTimeoutError(LLMProviderError):
    """Raised when an LLM request exceeds the configured timeout."""


class MalformedLLMOutputError(LLMProviderError):
    """Raised when model output cannot be parsed into the required Pydantic schema."""


@dataclass(slots=True)
class LLMStatusInfo:
    provider: str
    model: str
    base_url: str
    reachable: bool
    model_available: bool
    error: str | None
    temperature: float
    connect_timeout_seconds: float
    request_timeout_seconds: float
    max_tokens: int
    num_ctx: int


class LLMProvider(Protocol):
    provider_name: str
    model_name: str

    async def check_status(self) -> LLMStatusInfo: ...

    async def invoke_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT: ...


def _extract_json_object(raw_text: str) -> str:
    text = raw_text.strip()
    fence = _JSON_FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


class OllamaLLMProvider:
    """Centralized Ollama LLM provider using langchain-ollama with bounded 16GB-RAM defaults."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        temperature: float = 0.1,
        connect_timeout_seconds: float = 5.0,
        request_timeout_seconds: float = 90.0,
        max_tokens: int = 768,
        num_ctx: int = 4096,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model_name = model.strip()
        self._temperature = temperature
        self._connect_timeout = connect_timeout_seconds
        self._request_timeout = request_timeout_seconds
        self._max_tokens = max_tokens
        self._num_ctx = num_ctx

    def _build_client(self) -> ChatOllama:
        return ChatOllama(
            base_url=self._base_url,
            model=self.model_name,
            temperature=self._temperature,
            num_predict=self._max_tokens,
            num_ctx=self._num_ctx,
            format="json",
            client_kwargs={"timeout": self._request_timeout},
        )

    async def check_status(self) -> LLMStatusInfo:
        tags_url = f"{self._base_url}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=self._connect_timeout) as client:
                resp = await client.get(tags_url)
                if resp.status_code != 200:
                    return LLMStatusInfo(
                        provider=self.provider_name,
                        model=self.model_name,
                        base_url=self._base_url,
                        reachable=False,
                        model_available=False,
                        error=f"Ollama returned HTTP {resp.status_code}",
                        temperature=self._temperature,
                        connect_timeout_seconds=self._connect_timeout,
                        request_timeout_seconds=self._request_timeout,
                        max_tokens=self._max_tokens,
                        num_ctx=self._num_ctx,
                    )
                models = resp.json().get("models", [])
                names = {str(m.get("name", "")) for m in models}
                names.update(str(m.get("model", "")) for m in models)
                available = self.model_name in names or f"{self.model_name}:latest" in names
                error = (
                    None
                    if available
                    else f"Model '{self.model_name}' not found in Ollama. Available: {sorted(names)}"
                )
                return LLMStatusInfo(
                    provider=self.provider_name,
                    model=self.model_name,
                    base_url=self._base_url,
                    reachable=True,
                    model_available=available,
                    error=error,
                    temperature=self._temperature,
                    connect_timeout_seconds=self._connect_timeout,
                    request_timeout_seconds=self._request_timeout,
                    max_tokens=self._max_tokens,
                    num_ctx=self._num_ctx,
                )
        except httpx.HTTPError as exc:
            return LLMStatusInfo(
                provider=self.provider_name,
                model=self.model_name,
                base_url=self._base_url,
                reachable=False,
                model_available=False,
                error=f"Ollama unreachable at {self._base_url}: {type(exc).__name__}",
                temperature=self._temperature,
                connect_timeout_seconds=self._connect_timeout,
                request_timeout_seconds=self._request_timeout,
                max_tokens=self._max_tokens,
                num_ctx=self._num_ctx,
            )

    async def invoke_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        client = self._build_client()
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        try:
            response = await asyncio.wait_for(
                client.ainvoke(messages),
                timeout=self._request_timeout,
            )
        except TimeoutError as exc:
            raise LLMTimeoutError(
                f"Ollama request timed out after {self._request_timeout}s"
            ) from exc
        except (httpx.HTTPError, OSError, ConnectionError) as exc:
            raise LLMUnavailableError(
                f"Ollama connection failed during inference: {type(exc).__name__}"
            ) from exc

        raw_content = response.content if isinstance(response.content, str) else json.dumps(response.content)
        candidate = _extract_json_object(raw_content)
        try:
            return schema.model_validate_json(candidate)
        except (ValidationError, ValueError) as exc:
            raise MalformedLLMOutputError(
                f"Model output failed {schema.__name__} validation: {str(exc)[:300]}"
            ) from exc


def get_llm_provider(settings: Settings) -> LLMProvider:
    """Centralized LLM provider factory."""
    provider = settings.llm_provider.strip().lower()
    if provider != "ollama":
        raise LLMUnavailableError(f"Unsupported LLM_PROVIDER={settings.llm_provider!r} in Phase 5")
    return OllamaLLMProvider(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        temperature=settings.llm_temperature,
        connect_timeout_seconds=settings.llm_connect_timeout_seconds,
        request_timeout_seconds=settings.llm_request_timeout_seconds,
        max_tokens=settings.llm_max_tokens,
        num_ctx=settings.llm_num_ctx,
    )
