import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("TICKTALK_DB_PATH", "/data/ticktalk.db"))

app = Flask(__name__)

# Rule-based symptom -> disease weights, derived from CDC symptom descriptions
# for each condition (see source_url below). Not a diagnostic model.
SYMPTOM_WEIGHTS = {
    "bullseye_rash": {"lyme": 4},
    "spotted_rash": {"rmsf": 4},
    "fever": {"lyme": 1, "rmsf": 2, "ehrlichiosis": 2, "babesiosis": 2, "anaplasmosis": 2},
    "chills": {"ehrlichiosis": 2, "anaplasmosis": 2, "babesiosis": 1},
    "headache": {"rmsf": 2, "ehrlichiosis": 1, "anaplasmosis": 1, "lyme": 1},
    "muscle_aches": {"ehrlichiosis": 2, "anaplasmosis": 2, "rmsf": 1},
    "joint_pain": {"lyme": 3},
    "fatigue": {"babesiosis": 2, "ehrlichiosis": 1, "anaplasmosis": 1, "lyme": 1},
    "nausea": {"ehrlichiosis": 1, "rmsf": 1, "babesiosis": 1},
    "anemia_signs": {"babesiosis": 4},
    "facial_palsy": {"lyme": 3},
    "meat_reaction": {"alpha_gal": 6},
}

KNOWN_SYMPTOMS = set(SYMPTOM_WEIGHTS)

DISEASES = {
    "lyme": {"label": "Lyme disease", "source_url": "https://www.cdc.gov/lyme/index.html", "source_label": "CDC — Lyme Disease"},
    "rmsf": {"label": "Rocky Mountain Spotted Fever", "source_url": "https://www.cdc.gov/rocky-mountain-spotted-fever/about/index.html", "source_label": "CDC — RMSF"},
    "ehrlichiosis": {"label": "Ehrlichiosis", "source_url": "https://www.cdc.gov/ehrlichiosis/about/index.html", "source_label": "CDC — Ehrlichiosis"},
    "babesiosis": {"label": "Babesiosis", "source_url": "https://www.cdc.gov/babesiosis/about/index.html", "source_label": "CDC — Babesiosis"},
    "anaplasmosis": {"label": "Anaplasmosis", "source_url": "https://www.cdc.gov/anaplasmosis/about/index.html", "source_label": "CDC — Anaplasmosis"},
    "alpha_gal": {"label": "Alpha-gal syndrome", "source_url": "https://www.cdc.gov/alpha-gal-syndrome/index.html", "source_label": "CDC — Alpha-gal Syndrome"},
}

MAX_POSSIBLE = {
    disease: sum(weights.get(disease, 0) for weights in SYMPTOM_WEIGHTS.values())
    for disease in DISEASES
}

PUBLIC_FILES = {"index.html", "styles.css", "script.js"}


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quiz_responses (
                id TEXT PRIMARY KEY,
                created_at INTEGER NOT NULL,
                symptoms TEXT NOT NULL,
                top_match TEXT,
                top_score REAL
            )
            """
        )
        conn.commit()


def score_symptoms(symptoms):
    scores = {disease: 0 for disease in DISEASES}
    for symptom in symptoms:
        for disease, weight in SYMPTOM_WEIGHTS.get(symptom, {}).items():
            scores[disease] += weight

    results = []
    for disease, score in scores.items():
        if score <= 0:
            continue
        max_score = MAX_POSSIBLE[disease] or 1
        results.append(
            {
                "disease": disease,
                "label": DISEASES[disease]["label"],
                "source_url": DISEASES[disease]["source_url"],
                "source_label": DISEASES[disease]["source_label"],
                "score": score,
                "match_percent": round(min(score / max_score, 1) * 100),
            }
        )
    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:3]


@app.route("/api/quiz/submit", methods=["POST"])
def submit_quiz():
    payload = request.get_json(silent=True) or {}
    symptoms = payload.get("symptoms", [])
    if not isinstance(symptoms, list):
        return jsonify({"error": "symptoms must be a list"}), 400

    clean_symptoms = sorted({s for s in symptoms if isinstance(s, str) and s in KNOWN_SYMPTOMS})
    if not clean_symptoms:
        return jsonify({"error": "select at least one symptom"}), 400

    matches = score_symptoms(clean_symptoms)
    response_id = str(uuid.uuid4())
    top_match = matches[0]["disease"] if matches else None
    top_score = matches[0]["score"] if matches else 0

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO quiz_responses (id, created_at, symptoms, top_match, top_score) VALUES (?, ?, ?, ?, ?)",
            (response_id, int(time.time()), json.dumps(clean_symptoms), top_match, top_score),
        )
        conn.commit()

    return jsonify({"id": response_id, "matches": matches})


@app.route("/api/quiz/stats", methods=["GET"])
def quiz_stats():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        total = conn.execute("SELECT COUNT(*) AS c FROM quiz_responses").fetchone()["c"]
        by_match = conn.execute(
            "SELECT top_match, COUNT(*) AS c FROM quiz_responses "
            "WHERE top_match IS NOT NULL GROUP BY top_match ORDER BY c DESC"
        ).fetchall()
        rows = conn.execute("SELECT symptoms FROM quiz_responses").fetchall()

    symptom_counts = {}
    for row in rows:
        for symptom in json.loads(row["symptoms"]):
            symptom_counts[symptom] = symptom_counts.get(symptom, 0) + 1

    return jsonify(
        {
            "total_responses": total,
            "top_match_breakdown": [
                {
                    "disease": r["top_match"],
                    "label": DISEASES.get(r["top_match"], {}).get("label", r["top_match"]),
                    "count": r["c"],
                }
                for r in by_match
            ],
            "symptom_frequency": symptom_counts,
        }
    )


@app.route("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/images/<path:filename>")
def images(filename):
    return send_from_directory(BASE_DIR / "images", filename)


@app.route("/<path:filename>")
def public_file(filename):
    if filename in PUBLIC_FILES:
        return send_from_directory(BASE_DIR, filename)
    return jsonify({"error": "not found"}), 404


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
