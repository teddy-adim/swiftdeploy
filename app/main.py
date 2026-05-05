from flask import Flask, jsonify, request
import os
import time
import random

app = Flask(__name__)

START_TIME = time.time()

# Env variables (very important for later)
MODE = os.getenv("MODE", "stable")
VERSION = os.getenv("APP_VERSION", "1.0.0")
PORT = int(os.getenv("APP_PORT", 3000))

# Chaos state
chaos_mode = None
chaos_rate = 0
chaos_duration = 0


@app.route("/")
def home():
    response = {
        "message": "Welcome to SwiftDeploy API",
        "mode": MODE,
        "version": VERSION,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    res = jsonify(response)

    # Canary mode header
    if MODE == "canary":
        res.headers["X-Mode"] = "canary"

    return res


@app.route("/healthz")
def health():
    uptime = int(time.time() - START_TIME)

    return jsonify({
        "status": "ok",
        "uptime": uptime
    })


@app.route("/chaos", methods=["POST"])
def chaos():
    global chaos_mode, chaos_rate, chaos_duration

    if MODE != "canary":
        return jsonify({"error": "Chaos only allowed in canary mode"}), 403

    data = request.json

    if data["mode"] == "slow":
        chaos_mode = "slow"
        chaos_duration = data.get("duration", 1)

    elif data["mode"] == "error":
        chaos_mode = "error"
        chaos_rate = data.get("rate", 0.5)

    elif data["mode"] == "recover":
        chaos_mode = None
        chaos_rate = 0
        chaos_duration = 0

    return jsonify({"status": "chaos updated"})


@app.before_request
def apply_chaos():
    global chaos_mode

    if MODE != "canary":
        return

    if chaos_mode == "slow":
        time.sleep(chaos_duration)

    elif chaos_mode == "error":
        if random.random() < chaos_rate:
            return jsonify({"error": "Simulated failure"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT)
