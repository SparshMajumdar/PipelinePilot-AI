import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.routes.classifications import router as classifications_router
from app.api.routes.pipelines import router as pipelines_router
from app.api.routes.webhooks import router as webhooks_router

app = FastAPI(title="PipelinePilot AI API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")],
    allow_methods=["GET", "POST"],
    allow_headers=["Accept", "Content-Type"],
)
app.include_router(webhooks_router, prefix="/api")
app.include_router(pipelines_router, prefix="/api")
app.include_router(classifications_router, prefix="/api")
Instrumentator(excluded_handlers=["/metrics", "/health"]).instrument(app).expose(
    app, include_in_schema=False
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "pipelinepilot-api", "version": "0.1.0"}
