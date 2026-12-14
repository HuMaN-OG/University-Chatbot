import os
import re
import threading
import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from database import execute_query, get_db

PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY")
PINECONE_INDEX_NAME = os.environ.get("PINECONE_INDEX", "university-chatbot")
HF_API_KEY = os.environ.get("HF_API_KEY")

_cache_lock = threading.RLock()
_vectorizer = None
_cached_tfidf_matrix = None
_cached_data = None
pinecone_index = None

if PINECONE_API_KEY:
    try:
        from pinecone import Pinecone
        pc = Pinecone(api_key=PINECONE_API_KEY)
        pinecone_index = pc.Index(PINECONE_INDEX_NAME)
    except Exception as exc:
        print(f"Pinecone initialization failed: {type(exc).__name__}")


def invalidate_cache():
    global _vectorizer, _cached_tfidf_matrix, _cached_data
    with _cache_lock:
        _vectorizer = None
        _cached_tfidf_matrix = None
        _cached_data = None


def get_remote_embedding(text, timeout=10):
    if not HF_API_KEY:
        return None
    url = "https://api-inference.huggingface.co/pipeline/feature-extraction/sentence-transformers/all-MiniLM-L6-v2"
    try:
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {HF_API_KEY}"},
            json={"inputs": [text]},
            timeout=timeout,
        )
        if resp.status_code == 200:
            payload = resp.json()
            if isinstance(payload, list) and payload and isinstance(payload[0], list):
                return payload[0]
    except Exception:
        pass
    return None


def compute_embeddings():
    global _vectorizer, _cached_tfidf_matrix, _cached_data

    conn = get_db()
    try:
        cur = execute_query(conn, "SELECT sentence, intent FROM training_sentences")
        rows = cur.fetchall()
    finally:
        conn.close()

    if not rows:
        with _cache_lock:
            _vectorizer = None
            _cached_tfidf_matrix = None
            _cached_data = []
        return None, []

    sentences = [r["sentence"] for r in rows]
    intents = [r["intent"] for r in rows]
    formatted_rows = [{"sentence": sentences[i], "intent": intents[i]} for i in range(len(sentences))]

    if pinecone_index and HF_API_KEY:
        vectors = []
        for i, row in enumerate(formatted_rows):
            emb = get_remote_embedding(row["sentence"])
            if emb:
                vectors.append(
                    {
                        "id": f"vec_{i}",
                        "values": emb,
                        "metadata": {"intent": row["intent"], "sentence": row["sentence"]},
                    }
                )
        if vectors:
            for i in range(0, len(vectors), 100):
                pinecone_index.upsert(vectors=vectors[i : i + 100])
        with _cache_lock:
            _cached_data = formatted_rows
        return True, formatted_rows

    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    custom_stop = ENGLISH_STOP_WORDS.union(
        {"what", "tell", "available", "facilities", "details", "information", "timing", "timings", "cu", "university"}
    )
    vectorizer = TfidfVectorizer(stop_words=list(custom_stop))
    tfidf_matrix = vectorizer.fit_transform(sentences)
    with _cache_lock:
        _vectorizer = vectorizer
        _cached_tfidf_matrix = tfidf_matrix
        _cached_data = formatted_rows
    return tfidf_matrix, formatted_rows


def train_and_save():
    compute_embeddings()


def keyword_boost(text):
    lowered = (text or "").lower()
    boosted = set()
    if any(w in lowered for w in ("fee", "fees", "tuition")):
        boosted.add("fees")
    if any(w in lowered for w in ("result", "results", "cgpa", "sgpa", "marks", "grade")):
        boosted.add("results")
    if any(w in lowered for w in ("exam", "exams", "mst", "schedule", "attendance")):
        boosted.add("exam")
    if any(w in lowered for w in ("admission", "admissions", "apply", "cucet", "eligibility", "lateral")):
        boosted.add("admission")
    if any(w in lowered for w in ("hostel", "hostels", "mess", "accommodation", "dorm")):
        boosted.add("hostel")
    if any(w in lowered for w in ("library", "libraries", "books", "book")):
        boosted.add("library")
    if any(w in lowered for w in ("placement", "placements", "package", "recruiter", "lpa")):
        boosted.add("placement")
    if any(
        w in lowered
        for w in (
            "course",
            "courses",
            "b tech",
            "btech",
            "b.tech",
            "mba",
            "mca",
            "bba",
            "degree",
            "program",
            "curriculum",
            "syllabus",
        )
    ):
        boosted.add("courses")
    if any(w in lowered for w in ("scholarship", "scholarships")):
        boosted.add("scholarship")
    if any(w in lowered for w in ("sport", "sports", "cricket", "basketball", "gym")):
        boosted.add("sports")
    if any(w in lowered for w in ("canteen", "cafeteria", "food")):
        boosted.add("canteen")
    if any(w in lowered for w in ("wifi", "wi-fi", "internet", "network")):
        boosted.add("wifi")
    if any(w in lowered for w in ("club", "clubs", "society", "societies")):
        boosted.add("clubs")
    if any(w in lowered for w in ("event", "events", "fest", "hackathon")):
        boosted.add("events")
    if any(w in lowered for w in ("transport", "bus", "buses", "shuttle")):
        boosted.add("transport")

    if any(re.search(r"\b" + re.escape(greet) + r"\b", lowered) for greet in ("hello", "hi", "hey")):
        boosted.add("general")
    return boosted


def predict_intents(text, threshold=0.35):
    ml_detected = set()
    clean_text = (text or "").strip()
    if not clean_text:
        return ["fallback"]

    if pinecone_index and HF_API_KEY:
        emb = get_remote_embedding(clean_text)
        if emb:
            res = pinecone_index.query(vector=emb, top_k=3, include_metadata=True)
            for match in res.get("matches", []):
                if match.get("score", 0) >= threshold:
                    intent_val = (match.get("metadata") or {}).get("intent")
                    if intent_val:
                        ml_detected.add(intent_val)
    else:
        with _cache_lock:
            vec = _vectorizer
            mat = _cached_tfidf_matrix
            data = _cached_data
        if mat is None or vec is None or data is None:
            mat, data = compute_embeddings()
            with _cache_lock:
                vec = _vectorizer

        if mat is not None and vec is not None and data:
            query_vec = vec.transform([clean_text])
            cos_scores = cosine_similarity(query_vec, mat)[0]
            for i, score in enumerate(cos_scores):
                if score >= threshold:
                    ml_detected.add(data[i]["intent"])

            # Direct intent-name match helps newly added admin intents trigger immediately
            tokens = set(re.findall(r"[a-z0-9_-]+", clean_text.lower()))
            known_intents = {row["intent"] for row in data}
            for intent_name in known_intents:
                if intent_name not in ("fallback", "general", "scholarship") and intent_name in tokens:
                    ml_detected.add(intent_name)

    boosted = keyword_boost(clean_text)
    final_intents = ml_detected.union(boosted)

    # Guard false positive on scholarship unless explicitly mentioned
    explicit_only = {"scholarship"}
    lowered = clean_text.lower()
    for intent_name in list(final_intents):
        if intent_name in explicit_only and intent_name not in lowered:
            final_intents.discard(intent_name)

    if not final_intents:
        return ["fallback"]

    return sorted(final_intents)


def get_nlp_status():
    with _cache_lock:
        count = len(_cached_data) if _cached_data is not None else 0
        ready = _cached_tfidf_matrix is not None or bool(pinecone_index and HF_API_KEY)
    return {
        "mode": "pinecone+hf" if (pinecone_index and HF_API_KEY) else "local-tfidf",
        "indexed_sentences": count,
        "ready": ready,
    }
