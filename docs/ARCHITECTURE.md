# System Architecture — University Chatbot

## Overview
University Chatbot is an accessible student-support web application built with Flask, SQLite/PostgreSQL, scikit-learn (TF-IDF cosine similarity), and optional Groq LLaMA 3.1 RAG synthesis.

```mermaid
flowchart TD
    Student[Student Browser UI] -->|GET /health| Flask[Flask API Server]
    Student -->|POST /chat| Limiter[Flask-Limiter 30/min]
    Limiter --> IntentEngine[Hybrid Intent Detector\nTF-IDF Cosine + Keyword Boost]
    IntentEngine --> DB[(SQLite or PostgreSQL\nvia execute_query)]
    DB -->|Retrieved Context| ModeCheck{GROQ_API_KEY configured?}
    ModeCheck -->|Yes| Groq[Groq llama-3.1-8b-instant\nwith retrieved grounding]
    ModeCheck -->|No or API failure| Fallback[Verified Knowledge-Base Response\nmode = retrieval]
    Groq --> Response[Structured JSON Response\nintents + mode + answer]
    Fallback --> Response
    Response --> Logs[(Conversation & Feedback Tables)]
```

## Components
- **`database.py`**: Database abstraction supporting SQLite (`UNIVERSITY_DB_PATH` / `university.db`) and PostgreSQL (`DATABASE_URL`), parameterized via `execute_query()` so `?` translates cleanly to `%s`.
- **`nlp_model.py`**: Local TF-IDF + cosine similarity retriever with domain keyword boosting; optional Pinecone + HuggingFace embeddings when `PINECONE_API_KEY` and `HF_API_KEY` are configured (bounded network timeouts).
- **`app.py`**: Public routes (`/`, `/admin.html`, `/health`, `/chat`, `/api/feedback`) and JWT-authenticated Admin APIs (`/api/admin/login`, `/api/responses`, `/api/admin/retrain`, `/api/admin/scrape`, `/api/admin/stats`).
- **`scraper.py`**: Crawls curated official Chandigarh University pages using BeautifulSoup and updates the active database via `get_db()` and `execute_query()`.
- **`index.html` & `admin.html`**: Accessible, XSS-safe academic helpdesk interface and administrative content workspace.
