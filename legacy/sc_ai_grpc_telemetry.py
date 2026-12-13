#!/usr/bin/env python3
"""
Star Citizen AI — gRPC Telemetry Client
Connects to the local Star Citizen telemetry API (127.0.0.1:2942) when available.
Falls back gracefully if the API is not enabled or grpc is not installed.

Setup on your machine:
1. Enable the API (see notes below)
2. pip install grpcio grpcio-tools
3. Download sc_telemetry_v1.proto from the community repo and generate stubs:
   python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. sc_telemetry_v1.proto
"""

import os
from typing import Dict, Any, Optional

TELEMETRY_ADDRESS = "127.0.0.1:2942"

def is_grpc_available() -> bool:
    try:
        import grpc
        return True
    except ImportError:
        return False

def check_telemetry_server() -> str:
    """Quick check if the local telemetry port is open."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", 2942), timeout=1):
            return "Telemetry server appears to be running on 127.0.0.1:2942"
    except Exception:
        return "Telemetry server not detected. Enable it in the game (see setup notes)."

def get_live_telemetry() -> Optional[Dict[str, Any]]:
    """
    Attempt to pull one frame of live telemetry.
    Returns a simplified dict or None if unavailable.
    """
    if not is_grpc_available():
        return None
    try:
        import grpc
        # These imports only exist after the user generates them from the proto
        import sc_telemetry_v1_pb2 as pb
        import sc_telemetry_v1_pb2_grpc as pb_grpc
    except ImportError:
        return None

    try:
        with grpc.insecure_channel(TELEMETRY_ADDRESS) as channel:
            stub = pb_grpc.GameTelemetryServiceStub(channel)
            # Take the first frame from the stream
            for response in stub.TelemetryStream(pb.TelemetryStreamRequest()):
                return simplify_frame(response)
    except Exception:
        return None
    return None

def simplify_frame(response) -> Dict[str, Any]:
    """Turn a raw telemetry frame into a simple dict the co-pilot can use."""
    data = {"source": "grpc"}
    try:
        if response.HasField("vehicle"):
            v = response.vehicle
            data["ship"] = getattr(v, "name", None)
            data["lights"] = getattr(v, "lights_enabled", None)
            # Fuel, shields, etc. vary by schema version
            if hasattr(v, "quantum_fuel"):
                data["quantum_fuel"] = v.quantum_fuel
            if hasattr(v, "hydrogen_fuel"):
                data["hydrogen_fuel"] = v.hydrogen_fuel
        if response.HasField("actor"):
            a = response.actor
            data["health"] = getattr(a, "health", None)
            data["oxygen"] = getattr(a, "oxygen", None)
    except Exception:
        pass
    return data

def enable_instructions_5_0() -> str:
    return """
**Enable Telemetry API for Star Citizen 5.0**

1. Go to your game folder:
   Roberts Space Industries\\StarCitizen\\LIVE\\
   (or PTU)

2. Create or edit `USER.cfg` and add:
   server.game.telemetry.enabled = 1
   grpc.client.server.enabled = 1
   grpc.client.server.port = 2942

3. Fully quit the RSI Launcher (including the system tray icon) and restart it.

4. Launch the game.

5. Install Python deps:
   pip install grpcio grpcio-tools

6. Download sc_telemetry_v1.proto and generate stubs:
   python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. sc_telemetry_v1.proto

Then say "grpc" or "live telemetry" in the co-pilot.
"""

def telemetry_status() -> str:
    lines = ["**gRPC Telemetry Status (5.0 ready)**"]
    lines.append(f"grpcio installed: {is_grpc_available()}")
    lines.append(check_telemetry_server())
    frame = get_live_telemetry()
    if frame:
        lines.append(f"Live frame: {frame}")
    else:
        lines.append("No live frame yet.")
        lines.append(enable_instructions_5_0())
    return "\n".join(lines)

def main():
    print(telemetry_status())

if __name__ == "__main__":
    main()
