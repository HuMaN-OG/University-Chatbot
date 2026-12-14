# Collaboration Guide (`AGENTS.md`)

Shared engineering rules and coordination state for **University Chatbot** (`https://github.com/HuMaN-OG/University-Chatbot`).

## Core Rules
- **Source of Truth:** Always fetch and inspect GitHub (`origin/main` and active feature branches) before starting edits. Never overwrite another agent's uncommitted or in-flight branch work.
- **Branch Isolation:** Work on separate, descriptive feature branches (never directly force-push `main`). Merge only after tests and verification succeed.
- **No Secret Leakage:** Never commit `.env`, `ADMIN_PASSWORD`, `JWT_SECRET`, `GROQ_API_KEY`, `DATABASE_URL`, or local SQLite database files (`university.db`).
- **No Fake Behavior:**
  - Never mask backend offline states as `"Online"`.
  - Never truncate or fabricate answers when `GROQ_API_KEY` is absent; return clean retrieval answers with explicit mode provenance (`retrieval` vs `groq-rag` vs `rule-based`).
  - Always distinguish implemented local behavior, automated tests, and verified live Render deployment checks.
- **Postgres & SQLite Parity:** All queries in `app.py`, `database.py`, and `scraper.py` must route through `database.execute_query()` so PostgreSQL (`DATABASE_URL`) and SQLite behave consistently.
- **Security Minimums:** Timing-safe admin password checks (`secrets.compare_digest`), configurable `CORS_ORIGINS`, XSS-safe DOM updates (no raw HTML injection from `localStorage` or database strings), strict input validation, and fail-closed HTTP 503 when admin secrets are unset.
- **Collaboration Ledger:** Update `docs/TASK_BOARD.md`, `docs/PROJECT_STATUS.md`, and `docs/HANDOFF.md` at session boundaries.
