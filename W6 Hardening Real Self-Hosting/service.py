# D:\gtm-lab\W6 Hardening Real Self-Hosting\service.py
import sys, os, csv, json, hmac
from datetime import datetime

from flask import Flask, request, jsonify
from icp_score import score_company
from validated import get_validated

app = Flask(__name__)

WEBHOOK_TOKEN = os.environ.get("WEBHOOK_TOKEN", "")

def check_token(req):
    token = req.headers.get("X-Webhook-Token", "")
    if not WEBHOOK_TOKEN:
        return False
    return hmac.compare_digest(token.encode(), WEBHOOK_TOKEN.encode())

DATA_DIR = os.environ.get("DATA_DIR", os.path.dirname(__file__))
os.makedirs(DATA_DIR, exist_ok=True)
LOG_PATH = os.path.join(DATA_DIR, "pipeline_runs.log")
CSV_PATH = os.path.join(DATA_DIR, "pipeline_output.csv")

def log_run(company, industry, score, tier, stage, status):
    entry = {
        "ts": datetime.utcnow().isoformat(),
        "company": company,
        "industry": industry,
        "icp_score": score,
        "tier": tier,
        "stage": stage,
        "status": status,
    }
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

@app.post("/process")
def process():
    if not check_token(request):
        return jsonify({"error": "Unauthorised"}), 401
    lead = request.get_json(force=True)

    # n8n may wrap the real lead under "body" — unwrap if so
    if "body" in lead and "company" not in lead:
        lead = lead["body"]

    required = ["company", "industry", "country", "employees"]
    if not isinstance(lead, dict):
        return {"error": "body must be a JSON object"}, 400
    missing = [f for f in required if lead.get(f) in (None, "")]
    if missing:
        log_run(lead.get("company", "unknown"), lead.get("industry", ""), 0, "", "rejected", "invalid_input")
        return {"error": "missing fields: " + ", ".join(missing)}, 400

    score = score_company(lead)
    lead["icp_score"] = score.get("icp_score")
    lead["tier"] = score.get("tier")

    ai = get_validated(lead.get("company"), lead.get("industry"))
    lead["outreach_line"] = ai.get("outreach_line")
    lead["pain_point"] = ai.get("pain_point")
    lead["summary"] = ai.get("summary")

    lead["stage"] = "enriched"

    log_run(
        lead.get("company", ""),
        lead.get("industry", ""),
        lead.get("icp_score", 0),
        lead.get("tier", ""),
        lead.get("stage", ""),
        "ok"
    )

    print("DEBUG /process out:", lead)
    return jsonify(lead), 200

@app.post("/commit")
def commit():
    lead = request.get_json(force=True)
    path = CSV_PATH

    # Idempotency check — skip if company already exists in CSV
    company = lead.get("company", "").strip().lower()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("company", "").strip().lower() == company:
                    log_run(
                        lead.get("company", ""),
                        lead.get("industry", ""),
                        lead.get("icp_score", 0),
                        lead.get("tier", ""),
                        lead.get("stage", ""),
                        "duplicate"
                    )
                    return jsonify({"written": False, "reason": "duplicate"}), 200

    exists = os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lead.keys()))
        if not exists:
            w.writeheader()
        w.writerow(lead)

    log_run(
        lead.get("company", ""),
        lead.get("industry", ""),
        lead.get("icp_score", 0),
        lead.get("tier", ""),
        lead.get("stage", ""),
        "committed"
    )
    return jsonify({"written": True}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)