"""Explicit loopback port check, not a telemetry protocol client."""
import socket


def probe(connector=None):
    connector=connector or socket.create_connection
    try:
        with connector(('127.0.0.1',2942),timeout=0.5):
            return 'Loopback TCP port 2942 accepts connections. Service identity, protocol, permissions and telemetry fields are unverified; no telemetry requested.'
    except OSError:
        return 'Loopback TCP port 2942 unavailable. No live structured telemetry observed. Game.log monitoring remains independent.'
