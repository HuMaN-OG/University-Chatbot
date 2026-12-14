# Architecture & Engineering Decisions

## ADR-01: Unify PostgreSQL and SQLite SQL Execution (`2026-12-15`)
- **Context:** `app.py` (`/api/responses`) and `scraper.py` executed raw SQLite `?` queries and `sqlite3.connect('university.db')` directly, which breaks when `DATABASE_URL` points to PostgreSQL on Render.
- **Decision:** Route every database read/write across `app.py` and `scraper.py` through `database.get_db()` and `database.execute_query()`, and allow `UNIVERSITY_DB_PATH` env configuration so tests remain isolated.

## ADR-02: Preserve Mixed Greeting Queries & Transparent Answer Mode (`2026-12-15`)
- **Context:** Checking `"hello"` or `"thank you"` anywhere in a message dropped real student questions (`"hello, what are the fees?"`). Meanwhile, missing `GROQ_API_KEY` returned a developer setup instruction and truncated context to 150 chars.
- **Decision:** Treat greetings/farewells as pure small-talk **only** when the message contains no domain intents. When `GROQ_API_KEY` is absent or unavailable, return the clean retrieved university knowledge base response and include `"mode": "retrieval"` (or `"llm-rag"` / `"rule-based"`) in JSON so the UI accurately informs the user.

## ADR-03: Eliminate DOM XSS & Replace `window.prompt()` Auth (`2026-12-15`)
- **Context:** Storing rendered HTML strings in `localStorage` and interpolating template strings into `innerHTML` / `onclick` attributes created XSS vectors. `window.prompt()` in `admin.html` exposed plaintext passwords and failed headless/accessibility checks.
- **Decision:** Store plain message objects in `localStorage`, render nodes via safe `textContent` DOM APIs, and implement an accessible masked password sign-in form in `admin.html`.
