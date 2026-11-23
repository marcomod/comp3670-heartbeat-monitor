"""Packet format and command-line options shared by the client and monitor."""

import argparse
import json
import math
import re
from dataclasses import dataclass


DEFAULT_PORT = 9000
MAX_PACKET_BYTES = 512
DEVICE_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}")
SESSION_ID = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True)
class Heartbeat:
    device: str
    session: str
    sequence: int

    def encode(self) -> bytes:
        fields = {"device": self.device, "session": self.session, "seq": self.sequence}
        return json.dumps(fields, separators=(",", ":")).encode("utf-8")

    @classmethod
    def decode(cls, packet: bytes) -> "Heartbeat | None":
        if len(packet) > MAX_PACKET_BYTES:
            return None
        try:
            fields = json.loads(packet.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(fields, dict):
            return None

        device = fields.get("device")
        session = fields.get("session")
        sequence = fields.get("seq")
        if (
            not isinstance(device, str)
            or DEVICE_ID.fullmatch(device) is None
            or not isinstance(session, str)
            or SESSION_ID.fullmatch(session) is None
            or type(sequence) is not int
            or sequence < 0
        ):
            return None
        return cls(device, session, sequence)


def positive_seconds(value: str) -> float:
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("enter a finite number greater than zero")
    return seconds


def udp_port(value: str) -> int:
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("enter a port from 1 to 65535")
    return port
