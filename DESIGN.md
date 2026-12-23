# PipelinePilot AI design context

## North Star
An observability console that makes delivery state legible and keeps the engineer in control. It should feel like a calm, precise operations instrument rather than an autonomous AI showcase.

## Product register
Product dashboard for engineers diagnosing CI failures. English is the initial interface language. Desktop-first for run triage, with responsive access on smaller screens.

## Palette
- Deep slate `#172637` — persistent navigation surface
- Ink `#1A2735` — primary text
- Canvas `#F6F8FA` — application background
- White `#FFFFFF` — content surfaces
- Steel blue `#3779B9` — interaction and navigation accent
- Evergreen `#23866C` — connected/success state
- Muted red `#D36865` — failure state
- Violet `#8074BD` — investigation category
- Amber `#BB8A3D` — pending/review state

## Typography
- Manrope for display and compact section headings
- DM Sans for body copy and controls
- DM Mono for labels and system metadata

## Layout and shape
Persistent dark workspace rail, a quiet utility header, and a light content canvas. Keep panels compact and align metric cards to a shared grid. Use 6–9px radii, hairline borders, and minimal shadow. The signature is a restrained orbit/trace motif that suggests pipeline flow without implying activity that has not happened.

## Motion and accessibility
Use motion only for transient connection feedback; respect reduced-motion preferences. Keep visible focus, semantic landmarks, text labels for status, and responsive navigation. Preserve readable contrast and forced-color behavior.

## Token mapping
CSS custom properties in `apps/frontend/src/app/globals.css` are the runtime source for this initial UI. Keep color and font changes synchronized with this file.
