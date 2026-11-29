# Local Chat UI Design

## Intent
Build a local Vietnamese dark-mode chat interface for `D:\helloword5`, visually inspired by the supplied reference image. The immediate goal is a usable frontend shell that can later connect to the existing RAG pipeline without changing its current scripts or data.

## Goals
- Run locally with `uv` through a small FastAPI application.
- Reproduce the reference layout: dark sidebar, navigation/history sections, centered welcome state, and rounded composer.
- Provide responsive behavior for narrower screens.
- Support local UI interactions: send a message, show it in the conversation, and receive a deterministic demo response from the API.
- Keep frontend assets readable and dependency-light.

## Non-goals
- No real authentication, persistence, streaming, file upload, voice recognition, or external network calls.
- No changes to Qdrant/Gemini/RAG modules in this first pass.
- No attempt to clone ChatGPT branding or protected assets; use original neutral branding and inline icons.

## Constraints
- Existing project is Python-only with RAG/data scripts and no web scaffold.
- `.env` and current data files remain untouched.
- FastAPI serves both the API and static frontend.
- `uv` manages dependencies and launches the app.

## Approaches
1. **FastAPI + vanilla HTML/CSS/JS — selected.** Gives precise layout control, minimal dependencies, and a clean path to connect `graph_retrieve.py` later.
2. **Streamlit.** Faster initial scaffolding, but its component/layout constraints make close visual matching and custom responsive behavior harder.
3. **Separate SPA frontend.** More flexible at scale, but introduces a build toolchain and dependencies not justified for this local shell.

## Design
- `app.py`: FastAPI app, static file mounting, health endpoint, and `/api/chat` demo endpoint.
- `static/index.html`: semantic app shell with sidebar, top bar, empty conversation state, and composer.
- `static/styles.css`: CSS variables, dark palette, spacing, responsive sidebar/composer rules, and focus states.
- `static/app.js`: navigation toggles, composer submission, demo response rendering, and reset/new-chat behavior.
- `pyproject.toml`: minimal dependencies and `uv` script metadata.

## Open builder decisions
- Use inline SVG icons to avoid a frontend icon dependency.
- Use a deterministic response explaining that the local assistant shell is ready; leave a clearly marked integration point for the RAG retriever.
- Use port `8000` and document the command `uv run uvicorn app:app --reload`.
