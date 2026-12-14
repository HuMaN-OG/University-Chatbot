# Multi-Intent University Chatbot — Architecture & Features

An end-to-end academic and campus query assistant built with Python, Flask, scikit-learn (TF-IDF cosine similarity + keyword boost), SQLite / PostgreSQL, and vanilla HTML/CSS/JavaScript.

## Key Capabilities

### Student Interface (`index.html`)
- **Accessible Academic Helpdesk Design:** High-contrast light editorial workspace with keyboard skip-links, ARIA landmarks, mobile navigation drawer, and reduced-motion support.
- **Live `/health` Telemetry:** Polls `GET /health` to reflect genuine backend connectivity, active database engine (`SQLITE` / `POSTGRESQL`), indexed topic count, and answer engine mode (`retrieval` vs `llm-rag`).
- **Transparent Provenance:** Every response displays its answer mode (`Verified Knowledge Base`, `Groq LLaMA + Knowledge Base`, or `Direct Reply`), matched topic tags, and expandable source excerpts.
- **Mixed-Query Intent Handling:** Asking `"Hello, what are the hostel facilities and library timings?"` preserves the concrete campus questions rather than short-circuiting to a plain greeting.
- **XSS-Safe Rendering & Local Persistence:** Conversations store structured objects in browser `localStorage` and render via safe `textContent` DOM nodes.
- **Feedback, Audio & Transcript Export:** Built-in 👍/👎 feedback logging (`POST /api/feedback`), Web Speech API read-aloud / dictation when supported by the browser, and plain-text `.txt` export.

### Backend & NLP Architecture (`app.py`, `database.py`, `nlp_model.py`, `scraper.py`)
- **Hybrid Retrieval & Optional RAG:** Combines TF-IDF cosine similarity and keyword boosting with optional Groq LLaMA 3.1 synthesis. When `GROQ_API_KEY` is absent or unavailable, the API returns verified full-length knowledge-base entries with `"mode": "retrieval"`.
- **SQLite & PostgreSQL Parity:** All routes and website scraping persistence route through `database.execute_query()` so parameterized `?` queries convert cleanly to `%s` under PostgreSQL (`DATABASE_URL`).
- **Admin Console (`admin.html`):** Accessible password sign-in form protected by `ADMIN_PASSWORD` and `JWT_SECRET` (returning HTTP 503 if unconfigured), constant-time comparison via `secrets.compare_digest`, search filtering, custom intent creation/deletion, feedback analytics, TF-IDF cache rebuilds, and allowlisted `cuchd.in` website syncing.
- **Security Controls:** Configurable `CORS_ORIGINS`, rate limiting via `Flask-Limiter`, HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and input validation.

## Local Startup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Configure environment variables in `.env` (never commit `.env`):
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   JWT_SECRET=replace_with_a_long_random_secret
   ADMIN_PASSWORD=replace_with_a_unique_strong_password
   ```
3. Run the server:
   ```bash
   python app.py
   ```
4. Open `http://127.0.0.1:5000` for Student Chat or `http://127.0.0.1:5000/admin.html` for the Admin Console.
