import time
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from database import DEFAULT_RESPONSES, upsert_many_responses

ALLOWED_SCRAPE_HOSTS = {"www.cuchd.in", "cuchd.in", "culib.cuchd.in"}

PAGES = {
    "admission": "https://www.cuchd.in/admissions/",
    "scholarship": "https://www.cuchd.in/scholarship/",
    "hostel": "https://www.cuchd.in/student-services/hostel-facility.php",
    "placement": "https://www.cuchd.in/placements/",
    "courses": "https://www.cuchd.in/academics/institutes.php",
    "fees": "https://www.cuchd.in/admissions/",
    "exam": "https://www.cuchd.in/examination/",
    "library": "https://culib.cuchd.in/",
    "transport": "https://www.cuchd.in/student-services/transport-facility.php",
}


def _create_session():
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0 (compatible; UniversityChatbotUpdater/1.0)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.cuchd.in/",
        }
    )
    return session


def _is_allowed_url(url):
    parsed = urlparse(url)
    return parsed.scheme == "https" and (parsed.hostname or "").lower() in ALLOWED_SCRAPE_HOSTS


def scrape_page(url, session=None):
    if not _is_allowed_url(url):
        raise ValueError(f"Refused disallowed scrape URL: {url}")

    client = session or _create_session()
    try:
        response = client.get(url, timeout=10)
        if response.status_code == 403:
            return []
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
            tag.decompose()

        seen = set()
        unique = []
        for tag in soup.find_all("p"):
            text = tag.get_text(separator=" ", strip=True)
            if len(text) > 40 and "." in text and text not in seen:
                seen.add(text)
                unique.append(text)
                if len(unique) >= 5:
                    break
        return unique
    except Exception as exc:
        print(f"Scrape warning for {url}: {type(exc).__name__}")
        return []


def build_response(texts, fallback):
    if not texts:
        return fallback, False
    return " | ".join(texts[:4]), True


def run_scraper():
    session = _create_session()
    try:
        session.get("https://www.cuchd.in/", timeout=8)
    except Exception:
        pass

    data = {}
    live_pages = []
    fallback_pages = []

    for intent, url in PAGES.items():
        texts = scrape_page(url, session=session)
        fallback = DEFAULT_RESPONSES.get(intent, "")
        response_text, from_live = build_response(texts, fallback)
        data[intent] = response_text
        if from_live:
            live_pages.append(intent)
        else:
            fallback_pages.append(intent)
        time.sleep(0.3)

    # Persist through database abstraction so both SQLite and PostgreSQL work consistently
    upsert_many_responses(data)

    return {
        "updated": len(data),
        "live_pages": live_pages,
        "fallback_pages": fallback_pages,
    }


if __name__ == "__main__":
    summary = run_scraper()
    print(f"Sync completed: {summary}")
