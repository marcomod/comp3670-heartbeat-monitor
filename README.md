# COMP 3670 Heartbeat Monitor

A local network monitor that uses UDP heartbeats to detect when a device stops responding. The starter implements the fixed-timeout baseline.

## Run on one machine

Use Python 3.10 or newer. The project uses the Python standard library.

Start the monitor in one terminal.

```sh
python3 monitor.py
```

Start a client in a second terminal.

```sh
python3 client.py --id laptop-a
```

The monitor prints `ONLINE laptop-a` when it receives the first heartbeat. Stop the client with Ctrl+C and wait about three seconds for `OFFLINE`. Restart the client with the same ID to see it come back online. To run several clients, give each one a different ID.

## Run on your LAN

On the monitor machine, run `python3 monitor.py --bind 0.0.0.0`. On each other machine, run `python3 client.py --host MONITOR_IP --id laptop-b`, replacing `MONITOR_IP` with the monitor's LAN IPv4 address and picking a unique ID. Both scripts accept `--port` and default to UDP port 9000.

## Packet format and timeout

Each UDP datagram carries one JSON object with a device ID (`device`), a random ID for the current client run (`session`), and an increasing sequence number (`seq`). The monitor uses its own clock to track elapsed time and ignores duplicate and out-of-order packets within a session. Starting a new session lets a restarted client begin its sequence at zero.

The client defaults to `--interval 1` and the monitor to `--timeout 3`. To test the three-interval baseline at a faster heartbeat rate, use `--interval 0.5` on the client and `--timeout 1.5` on the monitor.

## Experiment to build next

Add an adaptive timeout and feed both rules the same heartbeat stream. Use a test script to simulate variable delay and bursts of loss. Record false offline alerts, time from a planned client stop to an offline alert, and heartbeat packets sent per second.
