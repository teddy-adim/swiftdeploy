from flask import Flask, jsonify, request, Response, g
import os
import time
import random
from collections import defaultdict

app = Flask(__name__)

START_TIME = time.time()

MODE = os.getenv("MODE", "stable")
VERSION = os.getenv("APP_VERSION", "1.0.0")
PORT = int(os.getenv("APP_PORT", 3000))

chaos_mode = None
chaos_rate = 0.0
chaos_duration = 0.0

request_counts = defaultdict(int)
request_durations = []

BUCKETS = [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]


@app.before_request
def before_request():
    g.start_time = time.time()

    if MODE == "canary" and request.path not in ("/metrics", "/chaos"):
        if chaos_mode == "slow":
            time.sleep(chaos_duration)
        elif chaos_mode == "error":
            if random.random() < chaos_rate:
                return jsonify({"error": "Simulated failure"}), 500


@app.after_request
def after_request(response):
    duration = time.time() - g.start_time
    request_counts[(request.method, request.path, response.status_code)] += 1
    request_durations.append(duration)

    if MODE == "canary":
        response.headers["X-Mode"] = "canary"

    return response


@app.route("/")
def home():
    return jsonify({
        "message": "Welcome to SwiftDeploy API",
        "mode": MODE,
        "version": VERSION,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    })


@app.route("/healthz")
def health():
    return jsonify({
        "status": "ok",
        "uptime": int(time.time() - START_TIME),
    })


@app.route("/chaos", methods=["POST"])
def chaos():
    global chaos_mode, chaos_rate, chaos_duration

    if MODE != "canary":
        return jsonify({"error": "Chaos only allowed in canary mode"}), 403

    data = request.get_json(silent=True) or {}
    mode = data.get("mode")

    if mode == "slow":
        chaos_mode = "slow"
        chaos_duration = float(data.get("duration", 1))
    elif mode == "error":
        chaos_mode = "error"
        chaos_rate = float(data.get("rate", 0.5))
    elif mode == "recover":
        chaos_mode = None
        chaos_rate = 0.0
        chaos_duration = 0.0
    else:
        return jsonify({"error": "Invalid chaos mode. Use: slow, error, recover"}), 400

    return jsonify({"status": "chaos updated", "chaos_mode": chaos_mode})


@app.route("/metrics")
def metrics():
    lines = []

    lines.append("# HELP http_requests_total Total HTTP requests")
    lines.append("# TYPE http_requests_total counter")
    for (method, path, status_code), count in request_counts.items():
        lines.append(
            f'http_requests_total{{method="{method}",path="{path}",status_code="{status_code}"}} {count}'
        )

    lines.append("# HELP http_request_duration_seconds HTTP request latency histogram")
    lines.append("# TYPE http_request_duration_seconds histogram")
    for bucket in BUCKETS:
        bucket_count = sum(1 for d in request_durations if d <= bucket)
        lines.append(f'http_request_duration_seconds_bucket{{le="{bucket}"}} {bucket_count}')
    lines.append(f'http_request_duration_seconds_bucket{{le="+Inf"}} {len(request_durations)}')
    lines.append(f"http_request_duration_seconds_sum {sum(request_durations)}")
    lines.append(f"http_request_duration_seconds_count {len(request_durations)}")

    lines.append("# HELP app_uptime_seconds Seconds since application start")
    lines.append("# TYPE app_uptime_seconds gauge")
    lines.append(f"app_uptime_seconds {int(time.time() - START_TIME)}")

    lines.append("# HELP app_mode Current deployment mode (0=stable, 1=canary)")
    lines.append("# TYPE app_mode gauge")
    lines.append(f"app_mode {1 if MODE == 'canary' else 0}")

    lines.append("# HELP chaos_active Active chaos state (0=none, 1=slow, 2=error)")
    lines.append("# TYPE chaos_active gauge")
    chaos_value = {"slow": 1, "error": 2}.get(chaos_mode, 0)
    lines.append(f"chaos_active {chaos_value}")

    return Response("\n".join(lines) + "\n", mimetype="text/plain; version=0.0.4")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT)
