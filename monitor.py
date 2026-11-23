"""Listen for UDP heartbeats and log changes in device status."""

import argparse
import math
import socket
import time

from detectors import DetectorMonitor, StatusChange
from heartbeat import DEFAULT_PORT, Heartbeat, positive_seconds, udp_port


def format_change(change: StatusChange, compare: bool) -> str:
    device = f"{change.device} [{change.detector}]" if compare else change.device
    message = f"ONLINE  {device}" if change.online else f"OFFLINE {device}"
    details = []
    if not change.online:
        details.append(f"last seen {change.silence:.2f}s ago")
    if compare:
        details.append(f"timeout {change.timeout:.2f}s")
    if details:
        message += f" ({', '.join(details)})"
    return message


def monitor(listener: socket.socket, detectors: DetectorMonitor) -> None:
    listener.settimeout(min(0.1, min(detectors.fixed_timeouts.values())))
    while True:
        try:
            packet, _ = listener.recvfrom(65535)
        except socket.timeout:
            packet = b""

        now = time.monotonic()
        heartbeat = Heartbeat.decode(packet) if packet else None
        for change in detectors.process(now, heartbeat):
            print(format_change(change, detectors.compare), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1", help="IPv4 address to listen on")
    parser.add_argument("--port", type=udp_port, default=DEFAULT_PORT)
    parser.add_argument(
        "--interval", type=positive_seconds, default=1.0,
        help="expected client heartbeat interval in seconds (default: 1)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--compare", action="store_true", help="run all four detectors side by side")
    mode.add_argument(
        "--timeout", type=positive_seconds,
        help="single-detector timeout in seconds (default: three heartbeat intervals)",
    )
    args = parser.parse_args()
    if not math.isfinite(6 * args.interval):
        parser.error("--interval is too large to calculate the detector timeouts")

    detectors = DetectorMonitor(args.timeout, compare=args.compare, interval=args.interval)
    description = (
        f"comparing detectors at {args.interval:g}s heartbeat interval"
        if args.compare
        else f"timeout {detectors.fixed_timeouts['fixed']:g}s"
    )

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
            listener.bind((args.bind, args.port))
            print(f"Listening on {args.bind}:{args.port} ({description})", flush=True)
            monitor(listener, detectors)
    except KeyboardInterrupt:
        print("Monitor stopped")
    except OSError as error:
        parser.exit(1, f"Heartbeat monitor error: {error}\n")


if __name__ == "__main__":
    main()
