# UDP Heartbeat Monitor

How long should a network monitor wait before declaring a device offline? A short timeout catches failures quickly, but a delayed packet can make a healthy device look unreachable.

This Python monitor compares three fixed timeouts with one adaptive timeout on the same stream of UDP heartbeats. An interactive TypeScript demo shows how each detector responds to packet loss, variable delays, and device restarts.

## Interactive demo

**[Try the live demo](https://udp-heartbeat-monitor.vercel.app/)** · [Demo source and setup](demo/) · [Experiment data](results/final/)

Choose **Drop 3 packets** to see which detectors raise false alarms while the sender keeps running. Then choose **Stop device** to compare detection times. The simulation runs in your browser.

[![Three heartbeats are lost. Fixed 2×, Fixed 3×, and Adaptive report the running sender offline while Fixed 5× stays online.](demo/packet-loss.png)](https://udp-heartbeat-monitor.vercel.app/)

## What the experiments showed

The **90 simulated trials** covered three network conditions (clean delivery, jitter, and burst loss) and three heartbeat intervals (0.5, 1, and 2 seconds). Each combination ran ten times with four senders.

The clearest trade-off appeared with **0.5-second heartbeats and up to 2 seconds of random delay**.

| Detector | False alerts per device-minute | Median detection delay | Stops included in median |
| --- | ---: | ---: | ---: |
| Fixed 2× | 23.38 | 0.63 s | 27 of 40 |
| Fixed 3× | 7.11 | 1.78 s | 38 of 40 |
| Fixed 5× | 0.00 | 3.28 s | 40 of 40 |
| Adaptive | 1.13 | 3.46 s | 40 of 40 |

Fixed 2× had the shortest median delay, but it had already marked **13 of 40 senders offline** before they stopped. The median excludes those cases. In this setting, Fixed 5× avoided false alarms and recorded a slightly shorter median delay than Adaptive.

[False alerts](results/final/false-offline-alerts.png) · [Detection delay](results/final/detection-delay.png) · [Heartbeat traffic](results/final/heartbeat-traffic.png) · [Detector metrics](results/final/detector_metrics.csv)

## How it works

1. **Send.** The [client](client.py) sends a JSON datagram containing a device ID, a session ID, and an increasing sequence number.
2. **Validate.** The [monitor](monitor.py) timestamps arrivals with its own monotonic clock. It ignores duplicates, out-of-order packets, and packets from retired sessions. A restarted client gets a new session and can start counting from zero.
3. **Compare.** Each accepted heartbeat resets four independent [timers](detectors.py). The fixed rules wait 2, 3, or 5 heartbeat intervals. Each rule reports status changes independently.

The adaptive timer starts at three intervals. After five observed gaps, it uses the mean gap plus four population standard deviations over the most recent 20 gaps, bounded between two and six intervals. A new session or a gap longer than six intervals resets the estimate.

## Run locally

Use Python 3.10 or newer. The monitor, client, and experiment runner use only the standard library.

Start the monitor in one terminal, then start a sender in another.

```sh
# Terminal 1
python3 monitor.py --compare
```

```sh
# Terminal 2
python3 client.py --id laptop-a
```

Watch for four `ONLINE` messages. Press Ctrl+C in the sender terminal to see each rule report `OFFLINE`. Restart the sender to bring the device back online.

<details>
<summary>Network and timeout options</summary>

- Both programs default to `127.0.0.1`, UDP port `9000`, and a one-second interval. Set matching `--port` and `--interval` values on both sides.
- On a LAN, start the monitor with `--bind 0.0.0.0`. Pass the monitor's IPv4 address to the client with `--host` and give each sender a unique `--id`.
- Omit `--compare` to run one fixed timer. It defaults to three intervals. Use `--timeout` to set a custom wait in seconds.

</details>

## Tests and reproducibility

Run the Python tests and reproduce the 90 trials with seeds 3670–3679.

```sh
python3 -m unittest
python3 experiment.py --seed 3670 --trials 10 --interval 0.5 --interval 1 --interval 2
```

The [experiment runner](experiment.py) simulates 60 seconds of sending per device. After six clean intervals, the jitter profile delays individual packets by up to two seconds. The burst-loss profile drops packets for two to four seconds at a time. Packets in flight can still arrive after a sender stops.

Each run writes a [packet trace](results/final/packets.csv), [event log](results/final/events.csv), and [per-device summary](results/final/summary.csv) to a new directory under `results/`. With Matplotlib installed, pass that directory to `python3 plot_results.py` to generate the charts and aggregate tables.

The [browser demo tests](demo/tests/) replay the recorded packets and compare the TypeScript detectors against all 1,440 Python summaries.
