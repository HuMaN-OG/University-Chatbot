# Project Status

**Last Verified:** 2026-12-15  
**Repository:** `https://github.com/HuMaN-OG/University-Chatbot`  
**Active Feature Branch:** `feat/academic-platform-upgrade`  
**Live Deployment URL (`main`):** `https://university-chatbot-k8fx.onrender.com/` (currently still running pre-upgrade `main` until PR merge)

## Verified Local Results (`feat/academic-platform-upgrade`)
- **Automated Test Suite:** `pytest -v` passed **14 / 14** tests in an isolated temp database (`tests/test_api.py` + `tests/test_nlp.py`).
- **Browser End-to-End Verification (`tools/browser_smoke.py` in headless Chromium):** Verified live `/health` badge, quick-topic query, feedback logging, mixed greeting+topic query, mobile menu drawer (`390x844`, zero horizontal overflow), accessible admin sign-in (401 rejection + valid JWT login), custom intent addition/filtering, zero console/JS errors, and captured updated screenshots.

## Deployment Note
- Render deployment still serves `main` (`225d546`), where `/health` returns 404 until `feat/academic-platform-upgrade` is merged into `main`.
- Render free-tier local SQLite storage resets across container restarts unless `DATABASE_URL` points to managed PostgreSQL.
