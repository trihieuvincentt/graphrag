# Local Chat UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a responsive dark-mode local chat UI in `D:\helloword5`, served by FastAPI and launched with `uv`.

**Architecture:** A small FastAPI app serves `static/index.html`, `static/styles.css`, and `static/app.js`, plus a JSON `/api/chat` endpoint. The browser owns transient conversation rendering; the backend returns a deterministic local demo response and leaves the RAG integration point isolated for later.

**Tech Stack:** Python 3.12+, FastAPI, Uvicorn, vanilla HTML/CSS/JavaScript, pytest/httpx for API tests, `uv` for dependency and launch management.

**Spec:** `docs/superpowers/specs/2026-11-29-chat-ui-design.md`

## Global Constraints

- Run locally with `uv` using `uv run uvicorn app:app --reload`.
- Keep the dark reference-inspired layout: sidebar, navigation/history, centered welcome state, and rounded composer.
- Do not modify existing RAG scripts, `.env`, or data files.
- Do not add authentication, persistence, streaming, file upload, voice recognition, or external network calls.
- Use inline SVG icons and no frontend build dependency.
- Keep the response deterministic and clearly mark the future RAG integration point.

## Review Focus

- Empty or whitespace-only messages must be rejected with HTTP 422 and must not render a chat turn; test in the API task.
- Non-ASCII Vietnamese text must round-trip through the API unchanged; test in the API task.
- Static assets must resolve from the root route and CSS/JS references must be present; test in the app task.
- Narrow viewport layout must hide/collapse the sidebar without horizontal overflow; test with a browser-independent CSS assertion in the frontend task.
- New-chat/reset interaction must clear rendered turns and restore the welcome state; test with a lightweight JavaScript behavior test or source-level assertion in the frontend task.

---

### Task 1: FastAPI Application Scaffold

**Files:**
- Create: `D:\helloword5\app.py`
- Create: `D:\helloword5\pyproject.toml`
- Create: `D:\helloword5\tests\test_app.py`

**Interfaces:**
- Produces `app: FastAPI` for Uvicorn.
- Produces `POST /api/chat` accepting JSON `{ "message": string }` and returning `{ "reply": string }`.
- Produces `GET /health` returning `{ "status": "ok" }`.
- Produces `GET /` serving `static/index.html`.

- [ ] **Step 1: Write failing API tests**

Create tests using `fastapi.testclient.TestClient` for health, root HTML, valid Vietnamese message round-trip, and blank-message rejection with HTTP 422.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_app.py -v`
Expected: FAIL because `app.py` and project dependencies do not exist yet.

- [ ] **Step 3: Implement the FastAPI app**

Define a Pydantic request model with a trimmed non-empty `message`, mount `/static`, serve `static/index.html` at `/`, return the exact health payload, and return a deterministic Vietnamese demo response from `/api/chat`. Keep the response generation in a small function so the future RAG call can replace it without changing the route contract.

- [ ] **Step 4: Add `pyproject.toml` dependencies**

Declare Python `>=3.12`, runtime dependencies `fastapi` and `uvicorn[standard]`, and test dependency `pytest` plus `httpx` so `TestClient` works under `uv`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_app.py -v`
Expected: PASS for all API and static-root tests.

---

### Task 2: Reference-Inspired Static Interface

**Files:**
- Create: `D:\helloword5\static\index.html`
- Create: `D:\helloword5\static\styles.css`
- Create: `D:\helloword5\static\app.js`
- Create: `D:\helloword5\tests\test_frontend_assets.py`

**Interfaces:**
- Consumes `/api/chat` with `{ message }` JSON.
- Uses DOM IDs/classes `app-shell`, `sidebar`, `welcome-screen`, `conversation`, `composer-form`, `message-input`, `new-chat`, and `sidebar-toggle`.
- Produces a working initial welcome state, message list, responsive shell, and reset/toggle interactions.

- [ ] **Step 1: Write failing asset tests**

Test that `index.html` contains the required landmarks and references both CSS and JavaScript; test that CSS contains a mobile media query, `overflow-x: hidden`, and sidebar responsive rules; test that JS contains `/api/chat`, reset behavior, and sidebar toggle handlers.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_frontend_assets.py -v`
Expected: FAIL because the static assets do not exist.

- [ ] **Step 3: Implement semantic HTML shell**

Create the dark app shell with a 296px desktop sidebar, brand/header controls, navigation items, pinned/recent conversation labels, account footer, top-right utility controls, centered Vietnamese welcome copy, and a rounded composer with attachment, textarea, reasoning toggle, microphone, and submit buttons. Use inline SVG icons and accessible labels.

- [ ] **Step 4: Implement CSS styling and responsive layout**

Use CSS variables for the black/charcoal/white/blue palette, style focus/hover states, keep the composer centered and capped in width, define message bubbles for active conversation turns, and at widths below 760px collapse the sidebar and prevent horizontal overflow.

- [ ] **Step 5: Implement browser behavior**

In `app.js`, submit on button or Enter (Shift+Enter inserts a newline), append user messages, call `/api/chat`, append the reply, show a disabled/loading state while waiting, handle errors visibly, support `new-chat` restoring the welcome screen, and support `sidebar-toggle` on small screens.

- [ ] **Step 6: Run asset tests to verify they pass**

Run: `uv run pytest tests/test_frontend_assets.py -v`
Expected: PASS for all static asset contract checks.

---

### Task 3: Local Launch and Verification Documentation

**Files:**
- Modify: `D:\helloword5\README.md` (create if absent)

**Interfaces:**
- Documents the exact `uv` commands for install, test, and launch.
- Documents local URL `http://127.0.0.1:8000` and the current demo-only API behavior.

- [ ] **Step 1: Write the run instructions**

Document `uv sync`, `uv run pytest`, and `uv run uvicorn app:app --reload`, plus a short note that `/api/chat` is a deterministic placeholder until the RAG retriever is connected.

- [ ] **Step 2: Run the full test suite**

Run: `uv run pytest -v`
Expected: PASS with no changes to existing RAG tests or data.

- [ ] **Step 3: Start the local server smoke test**

Run: `uv run uvicorn app:app --host 127.0.0.1 --port 8000` and verify `/health` returns `{"status":"ok"}` and `/` returns the UI HTML. Stop the server after verification.

- [ ] **Step 4: Review the working tree**

Run: `git status --short`
Expected: only the new app, static assets, tests, docs, and dependency metadata are changed; existing `.env`, RAG scripts, and data files remain untouched.
