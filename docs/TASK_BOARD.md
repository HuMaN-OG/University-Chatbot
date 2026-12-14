# Task Board

| Task ID | Title | Responsible Agent | Branch | Status | Affected Modules | Acceptance Criteria |
| --- | --- | --- | --- | --- | --- | --- |
| `UC-01` | Merge security PR #1 (`require ADMIN_PASSWORD` + `JWT_SECRET`) | Codex / Owner | `fix/secure-admin-config-2026-11-19` | Completed | `app.py`, `tests/test_api.py`, `README.md` | HTTP 503 when unset, pytest green |
| `UC-02` | Timing-safe login, configurable `CORS_ORIGINS`, initial docs previews | Antigravity | `review/security-and-cors-hardening` | Incorporated | `app.py`, `README.md`, `tests/test_api.py` | Preserved on `feat/academic-platform-upgrade` |
| `UC-03` | Fix Postgres placeholder bugs, scraper SQLite hardcoding, greeting short-circuit, `/health` endpoint, isolated DB test path, timeouts & honest RAG fallback | Antigravity | `feat/academic-platform-upgrade` | Completed | `app.py`, `database.py`, `nlp_model.py`, `scraper.py`, `conftest.py`, `tests/test_api.py` | `/health` returns 200 JSON; Postgres SQL uses `execute_query()`; greeting+query preserved; 14/14 pytest green |
| `UC-04` | Redesign `index.html` and `admin.html` as accessible academic helpdesk UI with zero XSS, real `/health` status, accessible login card, intent management & updated docs | Antigravity | `feat/academic-platform-upgrade` | Completed | `index.html`, `admin.html`, `PROJECT_FEATURES.md`, `README.md`, `docs/` | Playwright Chromium desktop & mobile smoke pass, zero JS/console errors |
| `UC-05` | Merge `feat/academic-platform-upgrade` into `main` & verify live Render `/health` + UI | Owner / Antigravity | `main` | Pending PR Merge | Render service | Live `/health` returns 200; live Q&A + auth checks verified |
