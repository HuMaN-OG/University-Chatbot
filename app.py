import datetime
import os
import re
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from groq import Groq
import jwt

from database import (
    check_db_health,
    delete_response,
    get_conversation_history,
    get_feedback_stats,
    get_response,
    init_db,
    list_responses,
    log_conversation,
    log_feedback,
    upsert_response,
)
from nlp_model import get_nlp_status, predict_intents, train_and_save
from scraper import run_scraper

load_dotenv()
app = Flask(__name__)

# Configurable CORS origins; defaults to permissive in dev, restricted when CORS_ORIGINS is set
cors_env = os.environ.get("CORS_ORIGINS", "").strip()
if cors_env and cors_env != "*":
    allowed_origins = [o.strip() for o in cors_env.split(",") if o.strip()]
    CORS(app, origins=allowed_origins)
else:
    CORS(app)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["120 per minute"],
    storage_uri="memory://",
)

init_db()

GREETINGS = ["hi", "hello", "hey", "good morning", "good evening", "good afternoon", "howdy"]
FAREWELLS = ["bye", "goodbye", "thanks", "thank you", "ok bye", "see you", "great thanks"]
BUILTIN_PROTECTED_INTENTS = {"general", "fallback"}
INTENT_NAME_RE = re.compile(r"^[a-z0-9_-]{2,50}$")

# ---- AUTHENTICATION CONFIG ---- #
# Require explicit secrets: never enable admin access with public defaults.
JWT_SECRET = os.environ.get("JWT_SECRET", "").strip()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()


def _has_admin_config():
    return bool(JWT_SECRET and ADMIN_PASSWORD)


def is_auth(req):
    if not _has_admin_config():
        return False
    auth = (req.headers.get("Authorization") or "").strip()
    parts = auth.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    token = parts[1]
    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return data.get("user") == "admin"
    except Exception:
        return False


@app.after_request
def apply_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


# ---- FRONTEND & HEALTH ROUTES ---- #


@app.route("/")
def home():
    return send_file("index.html")


@app.route("/admin.html")
def admin_page():
    return send_file("admin.html")


@app.route("/health", methods=["GET"])
def health():
    db_ok, db_info = check_db_health()
    nlp_info = get_nlp_status()
    groq_configured = bool((os.environ.get("GROQ_API_KEY") or "").strip())
    payload = {
        "status": "ok" if db_ok else "degraded",
        "database": db_info,
        "nlp": nlp_info,
        "features": {
            "llm_rag_configured": groq_configured,
            "admin_configured": _has_admin_config(),
        },
    }
    return jsonify(payload), (200 if db_ok else 503)


# ---- ADMIN LOGIN & SECURE ENDPOINTS ---- #


@app.route("/api/admin/login", methods=["POST"])
@limiter.limit("10 per minute")
def admin_login():
    if not _has_admin_config():
        return jsonify({"error": "Admin access is not configured"}), 503
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400
    password = data.get("password")
    if not isinstance(password, str) or not password:
        return jsonify({"error": "Password is required"}), 400
    if secrets.compare_digest(password, ADMIN_PASSWORD):
        now = datetime.datetime.now(datetime.timezone.utc)
        token = jwt.encode(
            {"user": "admin", "iat": now, "exp": now + datetime.timedelta(hours=24)},
            JWT_SECRET,
            algorithm="HS256",
        )
        return jsonify({"token": token})
    return jsonify({"error": "Unauthorized: Invalid credentials"}), 401


@app.route("/api/responses", methods=["GET"])
def get_all_responses():
    if not is_auth(request):
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify(list_responses())


@app.route("/api/responses", methods=["POST"])
def update_response():
    if not is_auth(request):
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    raw_intent = (data.get("intent") or "").strip().lower()
    resp = (data.get("response") or "").strip()
    phrases = data.get("training_phrases")

    if not raw_intent or not INTENT_NAME_RE.match(raw_intent):
        return (
            jsonify(
                {
                    "error": "Intent must be 2-50 lowercase alphanumeric characters, hyphens, or underscores."
                }
            ),
            400,
        )
    if not resp or len(resp) > 4000:
        return jsonify({"error": "Response text is required (max 4000 chars)."}), 400
    if phrases is not None and (
        not isinstance(phrases, list) or not all(isinstance(p, str) for p in phrases)
    ):
        return jsonify({"error": "training_phrases must be a list of strings."}), 400

    upsert_response(raw_intent, resp, training_phrases=phrases)
    train_and_save()
    return jsonify({"status": "success", "intent": raw_intent})


@app.route("/api/responses/<intent_name>", methods=["DELETE"])
def remove_response(intent_name):
    if not is_auth(request):
        return jsonify({"error": "Unauthorized"}), 401
    clean_intent = (intent_name or "").strip().lower()
    if clean_intent in BUILTIN_PROTECTED_INTENTS:
        return jsonify({"error": f"Cannot delete built-in intent '{clean_intent}'."}), 400
    deleted = delete_response(clean_intent)
    if not deleted:
        return jsonify({"error": f"Intent '{clean_intent}' not found."}), 404
    train_and_save()
    return jsonify({"status": "deleted", "intent": clean_intent})


@app.route("/api/admin/retrain", methods=["POST"])
def handle_retrain():
    if not is_auth(request):
        return jsonify({"error": "Unauthorized"}), 401
    try:
        train_and_save()
        nlp_info = get_nlp_status()
        return jsonify(
            {
                "status": "TF-IDF semantic vectors rebuilt successfully.",
                "nlp": nlp_info,
            }
        )
    except Exception:
        return jsonify({"error": "Failed to rebuild semantic vectors."}), 500


@app.route("/api/admin/scrape", methods=["POST"])
def handle_scrape():
    if not is_auth(request):
        return jsonify({"error": "Unauthorized"}), 401
    try:
        summary = run_scraper()
        train_and_save()
        return jsonify(
            {
                "status": (
                    f"Sync completed: {summary['updated']} intents updated "
                    f"({len(summary['live_pages'])} from live site, "
                    f"{len(summary['fallback_pages'])} retained default)."
                ),
                "summary": summary,
            }
        )
    except Exception:
        return jsonify({"error": "Website sync failed."}), 500


@app.route("/api/admin/stats", methods=["GET"])
def admin_stats():
    if not is_auth(request):
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify(get_feedback_stats())


@app.route("/api/feedback", methods=["POST"])
@limiter.limit("60 per minute")
def handle_feedback():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400
    intent = (data.get("intent") or "").strip()
    is_helpful = data.get("is_helpful", 1)
    query = str(data.get("query") or "")[:500]
    if not intent or len(intent) > 64:
        return jsonify({"error": "Valid intent is required."}), 400
    if is_helpful not in (0, 1, True, False):
        return jsonify({"error": "is_helpful must be 0 or 1."}), 400
    log_feedback(intent, is_helpful, query)
    return jsonify({"status": "success"})


def format_retrieval_response(intent_contexts):
    if not intent_contexts:
        return "Sorry, no relevant university information was found."
    if len(intent_contexts) == 1:
        return intent_contexts[0][1]
    sections = [f"[{name.title()}] {text}" for name, text in intent_contexts]
    return "\n\n".join(sections)


def generate_rag_response(query, context, history, intent_contexts=None):
    pairs = intent_contexts if intent_contexts is not None else [("knowledge", context)]
    retrieval_answer = format_retrieval_response(pairs)
    api_key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not api_key:
        return retrieval_answer, "retrieval"
    try:
        client = Groq(api_key=api_key, timeout=15.0)
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a concise Chandigarh University academic and campus information assistant. "
                    "Answer strictly using the provided Context Information and conversation history. "
                    "Do not invent facts, fees, or policies beyond the context. Context: " + context
                ),
            }
        ]
        for h in history:
            if h["role"] == "user" and h["message"] == query:
                continue
            messages.append({"role": h["role"], "content": h["message"]})
        messages.append({"role": "user", "content": query})

        completion = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=messages,
        )
        content = (completion.choices[0].message.content or "").strip()
        if not content:
            return retrieval_answer, "retrieval-fallback"
        return content, "llm-rag"
    except Exception:
        return retrieval_answer, "retrieval-fallback"


# ---- PUBLIC BOT API ---- #


def _matches_phrase_list(text, phrases):
    lowered = text.lower()
    return any(re.search(r"\b" + re.escape(word) + r"\b", lowered) for word in phrases)


@app.route("/chat", methods=["POST"])
@limiter.limit("30 per minute")
def chat():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    raw_msg = data.get("message", "")
    if not isinstance(raw_msg, str):
        return jsonify({"error": "Message must be text"}), 400
    user_msg = raw_msg.strip()
    if not user_msg:
        return jsonify({"error": "Empty message"}), 400
    if len(user_msg) > 1000:
        return jsonify({"error": "Message exceeds maximum length of 1000 characters"}), 400

    raw_session = data.get("session_id", "default-session")
    session_id = str(raw_session or "default-session").strip()[:80] or "default-session"

    log_conversation(session_id, "user", user_msg)

    detected_intents = predict_intents(user_msg)
    specific_intents = [i for i in detected_intents if i not in ("general", "fallback")]

    # Treat as pure greeting/farewell ONLY when no concrete university topic was asked
    if not specific_intents:
        if _matches_phrase_list(user_msg, GREETINGS):
            resp = (
                "Hello! I can answer questions about Chandigarh University fees, exams, "
                "admissions, hostels, library timings, placements, courses, scholarships, "
                "transport, sports, and campus facilities."
            )
            log_conversation(session_id, "assistant", resp)
            return jsonify({"responses": [resp], "intents": ["greeting"], "mode": "rule-based", "sources": []})
        if _matches_phrase_list(user_msg, FAREWELLS):
            resp = "Goodbye! Feel free to return anytime you have campus or academic questions."
            log_conversation(session_id, "assistant", resp)
            return jsonify({"responses": [resp], "intents": ["farewell"], "mode": "rule-based", "sources": []})

    target_intents = specific_intents if specific_intents else detected_intents
    if target_intents == ["fallback"]:
        fallback_resp = (
            get_response("fallback")
            or "Sorry, I didn't find a matching topic. Ask about fees, exams, admission, hostel, library, placement, results, courses, scholarships, transport, sports, canteen, wifi, or clubs."
        )
        log_conversation(session_id, "assistant", fallback_resp)
        return jsonify(
            {
                "responses": [fallback_resp],
                "intents": ["fallback"],
                "mode": "fallback",
                "sources": [],
            }
        )

    matched_contexts = []
    fallback_sentinel = "Sorry, I couldn't understand that. Can you please rephrase?"
    for intent_name in target_intents:
        resp_text = get_response(intent_name)
        if resp_text and resp_text != fallback_sentinel:
            matched_contexts.append((intent_name, resp_text))

    if not matched_contexts:
        fallback_resp = get_response("fallback") or fallback_sentinel
        log_conversation(session_id, "assistant", fallback_resp)
        return jsonify(
            {
                "responses": [fallback_resp],
                "intents": list(target_intents),
                "mode": "fallback",
                "sources": [],
            }
        )

    full_context = " | ".join(text for _, text in matched_contexts)
    history = get_conversation_history(session_id, limit=6)
    final_answer, answer_mode = generate_rag_response(
        user_msg,
        full_context,
        history,
        intent_contexts=matched_contexts,
    )

    log_conversation(session_id, "assistant", final_answer)

    return jsonify(
        {
            "responses": [final_answer],
            "intents": [name for name, _ in matched_contexts],
            "mode": answer_mode,
            "sources": [{"intent": name, "excerpt": text} for name, text in matched_contexts],
        }
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true"))
