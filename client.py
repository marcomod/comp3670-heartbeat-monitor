"""Send a UDP heartbeat at a configurable interval."""

import argparse
import socket
import time
import uuid
from itertools import count

from heartbeat import DEFAULT_PORT, DEVICE_ID, Heartbeat, positive_seconds, udp_port


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, help="unique device name")
    parser.add_argument("--host", default="127.0.0.1", help="monitor hostname or IPv4 address")
    parser.add_argument("--port", type=udp_port, default=DEFAULT_PORT)
    parser.add_argument(
        "--interval", type=positive_seconds, default=1.0, help="seconds between heartbeats"
    )
    args = parser.parse_args()
    if DEVICE_ID.fullmatch(args.id) is None:
        parser.error(
            "--id must start with a letter or number and be at most 64 characters. "
            "Use letters, numbers, dots, underscores or hyphens."
        )

    session = uuid.uuid4().hex
    try:
        destination = (socket.gethostbyname(args.host), args.port)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            print(f"Sending heartbeats for {args.id} to {args.host}:{args.port}", flush=True)
            for sequence in count():
                sender.sendto(Heartbeat(args.id, session, sequence).encode(), destination)
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print(f"Stopped sending for {args.id}")
    except OSError as error:
        parser.exit(1, f"Heartbeat client error: {error}\n")


if __name__ == "__main__":
    main()
