"""Listen for UDP heartbeats and log changes in device status."""

import argparse
import socket
import time
from dataclasses import dataclass, field

from heartbeat import DEFAULT_PORT, Heartbeat, positive_seconds, udp_port


@dataclass
class Device:
    session: str
    sequence: int
    last_seen: float
    online: bool = True
    retired_sessions: set[str] = field(default_factory=set)

    def update(self, heartbeat: Heartbeat, received_at: float) -> bool:
        """Record a fresh heartbeat and return whether the device came back online."""
        if heartbeat.session == self.session:
            if heartbeat.sequence <= self.sequence:
                return False
        else:
            if heartbeat.session in self.retired_sessions:
                return False
            self.retired_sessions.add(self.session)
            self.session = heartbeat.session

        came_online = not self.online
        self.sequence = heartbeat.sequence
        self.last_seen = received_at
        self.online = True
        return came_online


def monitor(listener: socket.socket, timeout: float) -> None:
    devices: dict[str, Device] = {}
    listener.settimeout(min(0.1, timeout))
    while True:
        try:
            packet, _ = listener.recvfrom(65535)
        except socket.timeout:
            packet = b""

        now = time.monotonic()
        for device_id, device in devices.items():
            elapsed = now - device.last_seen
            if device.online and elapsed >= timeout:
                device.online = False
                print(f"OFFLINE {device_id} (last seen {elapsed:.2f}s ago)", flush=True)

        if not packet:
            continue
        heartbeat = Heartbeat.decode(packet)
        if heartbeat is None:
            continue
        device = devices.get(heartbeat.device)
        if device is None:
            devices[heartbeat.device] = Device(heartbeat.session, heartbeat.sequence, now)
            print(f"ONLINE  {heartbeat.device}", flush=True)
        elif device.update(heartbeat, now):
            print(f"ONLINE  {heartbeat.device}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1", help="IPv4 address to listen on")
    parser.add_argument("--port", type=udp_port, default=DEFAULT_PORT)
    parser.add_argument(
        "--timeout", type=positive_seconds, default=3.0,
        help="seconds of silence before marking offline",
    )
    args = parser.parse_args()

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
            listener.bind((args.bind, args.port))
            print(f"Listening on {args.bind}:{args.port} (timeout {args.timeout:g}s)", flush=True)
            monitor(listener, args.timeout)
    except KeyboardInterrupt:
        print("Monitor stopped")
    except OSError as error:
        parser.exit(1, f"Heartbeat monitor error: {error}\n")


if __name__ == "__main__":
    main()
