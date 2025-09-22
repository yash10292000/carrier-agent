# app.py - Minimal carrier agent API for POC
from flask import Flask, request, jsonify, send_file
import json, os, datetime

app = Flask(__name__)
FMCSA_WEBKEY = os.environ.get("FMCSA_WEBKEY", "TEST_WEBKEY")
API_KEY = os.environ.get("API_KEY", "localdevkey")
METRICS_FILE = "metrics.log"

# load sample loads
with open("loads.json") as f:
    LOADS = json.load(f)

def save_metric(obj):
    obj["_received_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    with open(METRICS_FILE, "a") as fh:
        fh.write(json.dumps(obj) + "\n")

@app.before_request
def check_api_key():
    # require Authorization: Bearer <API_KEY>
    if request.path == "/health":
        return None
    key = request.headers.get("Authorization", "")
    if not key.startswith("Bearer ") or key.split(" ",1)[1] != API_KEY:
        return jsonify({"error":"unauthorized"}), 401

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status":"ok"})

@app.route("/verify_mc", methods=["POST"])
def verify_mc():
    data = request.get_json() or {}
    mc = data.get("mc_number")
    eligible = False
    reason = ""
    if not mc:
        reason = "missing mc_number"
    else:
        # simulated rule: MCs starting with '9' are not eligible
        if str(mc).startswith("9"):
            eligible = False
            reason = "mc not allowed"
        else:
            eligible = True
            reason = "ok"
    resp = {"mc_number": mc, "eligible": eligible, "reason": reason}
    save_metric({"event":"verify_mc", "payload": resp})
    return jsonify(resp)

@app.route("/search_loads", methods=["POST"])
def search_loads():
    data = request.get_json() or {}
    eq = (data.get("equipment_type") or "").lower()
    origin = (data.get("origin") or "").lower()
    matches = []
    for l in LOADS:
        if eq and eq not in l["equipment_type"].lower():
            continue
        if origin and origin not in l["origin"].lower():
            continue
        matches.append(l)
    resp = {"matches": matches[:3]}
    save_metric({"event":"search_loads", "query": data, "result_count": len(resp["matches"])})
    return jsonify(resp)

@app.route("/negotiate", methods=["POST"])
def negotiate():
    data = request.get_json() or {}
    list_rate = float(data.get("list_rate", 0))
    offered = float(data.get("offered_price", 0))
    rounds = int(data.get("rounds", 0))
    if offered >= list_rate:
        result = {"agreed": True, "agreed_price": offered, "rounds": rounds}
    else:
        if offered > 0:
            counter = round((list_rate + offered) / 2.0, 2)
        else:
            counter = round(list_rate * 0.9, 2)
        rounds += 1
        if rounds >= 3 and offered < list_rate * 0.9:
            result = {"agreed": False, "counter_offer": counter, "rounds": rounds, "final": True}
        else:
            result = {"agreed": False, "counter_offer": counter, "rounds": rounds, "final": False}
    save_metric({"event":"negotiate", "input": data, "result": result})
    return jsonify(result)

@app.route("/save_metrics", methods=["POST"])
def save_metrics():
    data = request.get_json() or {}
    save_metric({"event":"save_metrics", "payload": data})
    return jsonify({"ok": True})

# simple dashboard endpoints
@app.route("/metrics", methods=["GET"])
def metrics_view():
    try:
        return send_file(METRICS_FILE)
    except Exception:
        return ("", 204)

@app.route("/", methods=["GET"])
def dashboard():
    return send_file("dashboard.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
