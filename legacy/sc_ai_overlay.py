#!/usr/bin/env python3
"""
Star Citizen AI — Real-Time Overlay with WebSocket Streaming
Clients connect via WebSocket and receive live telemetry pushes.
"""

from legacy_paths import legacy_path

import json
import os
from flask import Flask, render_template_string, request
from flask_sock import Sock
from sc_ai_advanced_telemetry import parse_advanced_telemetry, format_advanced_report

app = Flask(__name__)
sock = Sock(app)

STATE_FILE = legacy_path('overlay_state.json')
clients = set()

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {"report": "No telemetry yet.", "raw": {}}

def broadcast(data: dict):
    dead = set()
    for ws in clients:
        try:
            ws.send(json.dumps(data))
        except Exception:
            dead.add(ws)
    clients.difference_update(dead)

HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>SC AI Overlay</title>
  <style>
    body {
      margin: 0; padding: 12px;
      background: rgba(0, 0, 0, 0.88);
      color: #00ffcc;
      font-family: 'Courier New', monospace;
      font-size: 14px;
      border: 1px solid #00ffcc;
    }
    h2 { margin: 0 0 8px 0; color: #00d4ff; font-size: 16px; }
    pre { white-space: pre-wrap; margin: 0; }
    .status { color: #888; font-size: 11px; }
  </style>
</head>
<body>
  <h2>SC AI — Live Overlay (WebSocket)</h2>
  <div class="status" id="status">Connecting...</div>
  <pre id="out">Waiting for telemetry...</pre>
  <script>
    const out = document.getElementById('out');
    const status = document.getElementById('status');
    const ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
    ws.onopen = () => status.textContent = 'Connected — streaming';
    ws.onclose = () => status.textContent = 'Disconnected';
    ws.onmessage = (e) => {
      const data = JSON.parse(e.data);
      out.textContent = data.report || JSON.stringify(data, null, 2);
    };
  </script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML)

@sock.route("/ws")
def websocket(ws):
    clients.add(ws)
    # Send current state on connect
    ws.send(json.dumps(load_state()))
    try:
        while True:
            # Keep connection alive; updates are pushed via broadcast
            msg = ws.receive(timeout=30)
            if msg is None:
                break
    finally:
        clients.discard(ws)

@app.route("/update", methods=["POST"])
def update():
    log = (request.get_json() or {}).get("log", "")
    state = parse_advanced_telemetry(log)
    report = format_advanced_report(state)
    data = {"log": log, "report": report, "raw": state}
    with open(STATE_FILE, "w") as f:
        json.dump(data, f)
    broadcast(data)
    return {"ok": True, "clients": len(clients)}

if __name__ == "__main__":
    print("Overlay + WebSocket streaming on http://127.0.0.1:5001")
    print("Clients connect to ws://host:5001/ws")
    app.run(host="127.0.0.1", port=5001, debug=False)
