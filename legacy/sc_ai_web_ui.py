#!/usr/bin/env python3
"""
Star Citizen AI — Simple Web UI + Expanded Hardpoints + Real-time Awareness
"""

from legacy_paths import legacy_path

import json
import os
import re
from flask import Flask, request, jsonify, render_template_string
from typing import Dict, Any, List, Optional

app = Flask(__name__)
KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict[str, Any]:
    with open(KB_PATH) as f:
        return json.load(f)

KB = load_kb()

# ---------------------------------------------------------------------------
# Expanded Hardpoint Matching
# ---------------------------------------------------------------------------

def get_ship_hardpoints(ship_name: str) -> Dict:
    matches = [s for s in KB.get("ships", []) if ship_name.lower() in s.get("name", "").lower()]
    if not matches:
        return {"error": f"No ship matching '{ship_name}'"}
    ship = matches[0]
    ports = ship.get("ports") or []
    hardpoints = []
    for p in ports:
        hardpoints.append({
            "name": p.get("name"),
            "type": p.get("type"),
            "size_max": (p.get("sizes") or {}).get("max"),
            "equipped": (p.get("equipped_item") or {}).get("name")
        })
    return {
        "ship": ship.get("name"),
        "role": ship.get("role"),
        "cargo": ship.get("cargo_capacity"),
        "shield_hp": (ship.get("shield") or {}).get("hp"),
        "power_segments": (ship.get("power") or {}).get("generation_segments"),
        "hardpoints": hardpoints[:20]  # limit for display
    }

# ---------------------------------------------------------------------------
# Real-time Awareness (Game.log parser stub + live context)
# ---------------------------------------------------------------------------

def parse_game_log_snippet(log_text: str) -> Dict:
    """Expanded Game.log parser with more real-time patterns."""
    context = {"ship": None, "location": None, "events": [], "raw_hints": []}
    text = log_text.lower()

    # Ship detection
    ship_match = re.search(r"(?:vehicle|ship):\s*([a-z0-9_\- ]+)", text)
    if ship_match:
        context["ship"] = ship_match.group(1).strip().title()

    # Location detection (expanded)
    locations = ["port tressler", "area18", "area 18", "lorville", "orison", "new babbage",
                 "everus harbor", "baijini point", "seraphim", "grim hex", "levski",
                 "ruin station", "orbital station", "rest stop"]
    for loc in locations:
        if loc in text:
            context["location"] = loc.title()
            break

    # Combat / system events
    if any(k in text for k in ["missile lock", "lock tone", "missile incoming"]):
        context["events"].append("missile_lock_detected")
    if any(k in text for k in ["shields low", "shield down", "shield face", "shields offline"]):
        context["events"].append("shields_low")
    if any(k in text for k in ["quantum", "qt spool", "jump"]):
        context["events"].append("quantum_travel")
    if any(k in text for k in ["cargo", "loading", "unloading", "scu"]):
        context["events"].append("cargo_activity")
    if any(k in text for k in ["weapon", "firing", "overheat"]):
        context["events"].append("weapons_active")
    if "power" in text and any(k in text for k in ["low", "critical", "offline"]):
        context["events"].append("power_issue")

    return context

def realtime_advice(context: Dict) -> str:
    lines = ["**Real-time Awareness**"]
    if context.get("ship"):
        lines.append(f"Detected ship: {context['ship']}")
        hp = get_ship_hardpoints(context["ship"])
        if "error" not in hp:
            lines.append(f"Shield HP: {hp.get('shield_hp')} | Power segments: {hp.get('power_segments')} | Role: {hp.get('role')}")
    if context.get("location"):
        lines.append(f"Location: {context['location']}")
    for ev in context.get("events", []):
        if ev == "missile_lock_detected":
            lines.append("→ Missile lock: Dump flares / chaff, break line-of-sight, consider going cold.")
        elif ev == "shields_low":
            lines.append("→ Shields low: Reallocate power pips to shields immediately for regen.")
        elif ev == "quantum_travel":
            lines.append("→ Quantum activity: Ensure NAV mode and sufficient fuel.")
        elif ev == "cargo_activity":
            lines.append("→ Cargo ops: Watch mass and consider defensive power allocation.")
        elif ev == "weapons_active":
            lines.append("→ Weapons hot: Monitor heat and power draw.")
        elif ev == "power_issue":
            lines.append("→ Power issue: Check component draw vs generation segments.")
    if not context.get("ship") and not context.get("events"):
        lines.append("No strong live signals. Paste more log lines or describe your situation.")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# Simple Web UI
# ---------------------------------------------------------------------------

HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>Star Citizen AI Co-Pilot</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0a0a0f; color: #e0e0e0; margin: 40px; }
    h1 { color: #00d4ff; }
    input, textarea, button { background: #1a1a2e; color: #fff; border: 1px solid #333; padding: 10px; margin: 5px; }
    button { background: #00d4ff; color: #000; cursor: pointer; font-weight: bold; }
    .result { background: #111; padding: 15px; margin-top: 20px; white-space: pre-wrap; border-left: 4px solid #00d4ff; }
  </style>
</head>
<body>
  <h1>Star Citizen AI Co-Pilot</h1>
  <p>Absolute knowledge base + live awareness</p>

  <h3>Ship / Hardpoints</h3>
  <input id="ship" placeholder="Ship name (e.g. Sabre, Gladius)" size="40">
  <button onclick="getHardpoints()">Get Hardpoints & Stats</button>

  <h3>Real-time Awareness</h3>
  <textarea id="log" rows="6" cols="80" placeholder="Paste Game.log snippet or describe situation..."></textarea><br>
  <button onclick="getRealtime()">Analyze Live Context</button>

  <h3>Hauling</h3>
  <button onclick="getHauling()">Live UEX Routes Snapshot</button>

  <h3>Item Finder</h3>
  <input id="findq" placeholder="highest damage weapon, stealth armor, cooler..." size="50">
  <button onclick="getFind()">Find</button>

  <h3>Ship Actions</h3>
  <input id="actioncmd" placeholder="lower landing gear, lock missile, power to shields..." size="50">
  <button onclick="doAction()">Execute</button>

  <h3>Voice Input</h3>
  <button onclick="startVoice()">🎤 Speak</button>
  <span id="voiceStatus"></span>
  <br><small>Uses your browser's speech recognition (Chrome/Edge recommended)</small>

  <h3>Voice Speed</h3>
  <label>Playback speed: <span id="speedVal">1.0</span>x</label><br>
  <input type="range" id="speed" min="0.5" max="2.0" step="0.1" value="1.0" oninput="updateSpeed(this.value)">
  <br><small>Adjusts playback of any generated voice clips</small>

  <div id="output" class="result">Results appear here...</div>

  <script>
    // Simple persistence with localStorage
    window.onload = () => {
      document.getElementById('ship').value = localStorage.getItem('lastShip') || '';
      document.getElementById('log').value = localStorage.getItem('lastLog') || '';
    };
    function saveState() {
      localStorage.setItem('lastShip', document.getElementById('ship').value);
      localStorage.setItem('lastLog', document.getElementById('log').value);
    }
    async function getHardpoints() {
      saveState();
      const ship = document.getElementById('ship').value;
      const r = await fetch('/hardpoints?ship=' + encodeURIComponent(ship));
      const data = await r.json();
      document.getElementById('output').textContent = JSON.stringify(data, null, 2);
    }
    async function getRealtime() {
      saveState();
      const log = document.getElementById('log').value;
      const r = await fetch('/realtime', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({log})});
      const data = await r.json();
      document.getElementById('output').textContent = data.advice;
    }
    async function getFind() {
      const q = document.getElementById('findq').value;
      const r = await fetch('/find?q=' + encodeURIComponent(q));
      const data = await r.json();
      document.getElementById('output').textContent = data.result;
    }
    async function getHauling() {
      const r = await fetch('/hauling');
      const data = await r.json();
      document.getElementById('output').textContent = data.text;
    }
    async function doAction() {
      const cmd = document.getElementById('actioncmd').value;
      const r = await fetch('/action?cmd=' + encodeURIComponent(cmd));
      const data = await r.json();
      document.getElementById('output').textContent = data.result;
    }
    function startVoice() {
      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRecognition) {
        document.getElementById('voiceStatus').textContent = 'Speech recognition not supported in this browser.';
        return;
      }
      const rec = new SpeechRecognition();
      rec.lang = 'en-US';
      rec.onstart = () => document.getElementById('voiceStatus').textContent = 'Listening...';
      rec.onresult = (e) => {
        const text = e.results[0][0].transcript;
        document.getElementById('voiceStatus').textContent = 'Heard: ' + text;
        if (document.getElementById('ship')) document.getElementById('ship').value = text;
        if (document.getElementById('findq')) document.getElementById('findq').value = text;
        if (document.getElementById('log')) document.getElementById('log').value += '\\n' + text;
      };
      rec.onerror = () => document.getElementById('voiceStatus').textContent = 'Voice input error.';
      rec.start();
    }
    function updateSpeed(val) {
      document.getElementById('speedVal').textContent = val;
      const audios = document.querySelectorAll('audio');
      audios.forEach(a => a.playbackRate = parseFloat(val));
    }
  </script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/hardpoints")
def hardpoints():
    ship = request.args.get("ship", "")
    return jsonify(get_ship_hardpoints(ship))

@app.route("/realtime", methods=["POST"])
def realtime():
    data = request.get_json() or {}
    ctx = parse_game_log_snippet(data.get("log", ""))
    return jsonify({"advice": realtime_advice(ctx), "context": ctx})

@app.route("/action")
def action():
    cmd = request.args.get("cmd", "")
    from sc_ai_actions import execute_action
    return jsonify({"result": execute_action(cmd)})

@app.route("/find")
def find():
    q = request.args.get("q", "").lower()
    from sc_ai_item_finder import find_highest_alpha_weapon, find_stealth_armor, find_best_regen_shield
    if "damage" in q or "alpha" in q:
        return jsonify({"result": find_highest_alpha_weapon(KB)})
    if "stealth" in q or "armor" in q:
        return jsonify({"result": find_stealth_armor(KB)})
    if "regen" in q or "shield" in q:
        return jsonify({"result": find_best_regen_shield(KB)})
    if "cooler" in q:
        coolers = KB.get("items_Cooler", [])[:5]
        text = "**Coolers**\n" + "\n".join(f"- {c.get('name')} (S{c.get('size')})" for c in coolers)
        return jsonify({"result": text})
    if "clothing" in q:
        clothes = KB.get("items_Char_Clothing_Torso_1", [])[:5]
        text = "**Clothing**\n" + "\n".join(f"- {c.get('name')}" for c in clothes)
        return jsonify({"result": text})
    if "price" in q or "deal" in q:
        from sc_ai_price_finder import best_deal_commodity
        return jsonify({"result": best_deal_commodity(q)})
    return jsonify({"result": "Try: highest damage, stealth armor, best regen, cooler, clothing, best deal on gold"})
    # Re-use logic from full features
    try:
        r = requests.get("https://api.uexcorp.uk/2.0/data_extract", params={"data": "commodities_routes"}, timeout=15)
        text = r.text[:1500]
    except Exception as e:
        text = str(e)
    return jsonify({"text": text})

if __name__ == "__main__":
    print("Starting Star Citizen AI Web UI on http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
