"""End-to-end Playwright Chromium verification for University Chatbot."""
import os
import secrets
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    artifacts_dir = Path(os.environ.get("SCREENSHOT_DIR", str(ROOT / "docs" / "screenshots")))
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="uc_browser_smoke_") as tmpdir:
        db_path = os.path.join(tmpdir, "smoke.db")
        os.environ["UNIVERSITY_DB_PATH"] = db_path
        os.environ.pop("DATABASE_URL", None)
        os.environ.pop("GROQ_API_KEY", None)

        test_admin_pw = "smoke-admin-" + secrets.token_hex(8)
        test_jwt = secrets.token_urlsafe(40)

        import app as app_mod
        import database as db_mod
        import nlp_model as nlp_mod

        # Clear GROQ_API_KEY after app import (load_dotenv) to verify honest retrieval mode
        os.environ.pop("GROQ_API_KEY", None)
        app_mod.ADMIN_PASSWORD = test_admin_pw
        app_mod.JWT_SECRET = test_jwt
        nlp_mod.invalidate_cache()
        db_mod.init_db()

        server = make_server("127.0.0.1", 0, app_mod.app)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{port}"

        errors = []
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                context = browser.new_context(viewport={"width": 1280, "height": 840})
                page = context.new_page()
                page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
                page.on(
                    "console",
                    lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                    if msg.type == "error" and "401" not in msg.text
                    else None,
                )

                # 1. Desktop Student Chat + /health verification
                page.goto(f"{base_url}/", wait_until="networkidle")
                page.wait_for_function(
                    "document.getElementById('healthLabel').textContent.includes('Service Connected')"
                )

                # Click Fees quick chip
                page.locator('[data-query*="semester fee"]').click()
                page.wait_for_selector("text=75,000")
                assert page.locator(".mode-badge", has_text="Verified Knowledge Base").count() >= 1

                # Click Helpful feedback
                page.locator("button.action-pill", has_text="Helpful").first.click()
                page.wait_for_selector("text=Feedback saved")

                # Ask mixed greeting + multi-intent question
                page.fill("#userInput", "Hello, what are the hostel facilities and library timings?")
                page.click("#sendBtn")
                page.wait_for_selector("text=24x7")

                page.screenshot(path=str(artifacts_dir / "student_chat_desktop.png"))

                # 2. Mobile responsive check
                mobile_page = browser.new_page(viewport={"width": 390, "height": 844})
                mobile_page.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
                mobile_page.goto(f"{base_url}/", wait_until="networkidle")
                mobile_page.wait_for_function(
                    "document.getElementById('healthLabel').textContent.includes('Service Connected')"
                )
                overflow = mobile_page.evaluate(
                    "document.documentElement.scrollWidth > document.documentElement.clientWidth"
                )
                assert not overflow, "Mobile horizontal overflow detected on student view"
                mobile_page.click("#openSidebarBtn")
                mobile_page.wait_for_selector("#sidebarPanel.open")
                mobile_page.screenshot(path=str(artifacts_dir / "student_chat_mobile.png"))
                mobile_page.close()

                # 3. Admin Login (invalid then valid), Stats, Search & Custom Topic Creation
                page.goto(f"{base_url}/admin.html", wait_until="networkidle")
                page.wait_for_selector("#loginForm")

                # Invalid password -> inline error
                page.fill("#adminPassword", "wrong-password")
                page.click("#loginSubmitBtn")
                page.wait_for_selector("#loginError:not([hidden])")

                # Valid password
                page.fill("#adminPassword", test_admin_pw)
                page.click("#loginSubmitBtn")
                page.wait_for_selector("#dashboardView:not([hidden])")
                page.wait_for_selector("#statsGrid .stat-box")

                # Add custom topic
                page.fill("#newIntentKey", "convocation")
                page.fill("#newTrainingPhrases", "convocation ceremony, graduation date")
                page.fill("#newIntentResponse", "Annual convocation dates are posted via CUIMS announcements.")
                page.click("#addIntentBtn")
                page.wait_for_selector(".intent-tag", state="attached")
                page.wait_for_function("document.getElementById('cardsGrid').textContent.includes('[convocation]')")

                # Filter cards (custom 'convocation' topic is unique; then restore full list)
                page.fill("#searchFilter", "convocation")
                assert page.locator(".intent-card").count() == 1
                page.fill("#searchFilter", "")

                page.screenshot(path=str(artifacts_dir / "admin_console_desktop.png"))

                browser.close()
        finally:
            server.shutdown()
            time.sleep(0.1)

        if errors:
            raise AssertionError(f"Browser errors encountered: {errors}")

    print("University Chatbot Playwright browser smoke PASSED cleanly.")


if __name__ == "__main__":
    main()
