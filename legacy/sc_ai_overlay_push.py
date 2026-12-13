#!/usr/bin/env python3
"""Push a telemetry update to the overlay."""
import requests
import sys

log = " ".join(sys.argv[1:]) or "Shields critical 8% - missile lock CS - heat IR 520 - fuel 15% bingo"
try:
    r = requests.post("http://127.0.0.1:5001/update", json={"log": log}, timeout=3)
    print(r.json().get("report", r.text))
except Exception as e:
    print("Overlay not running. Start with: python3 sc_ai_overlay.py")
    print(e)
