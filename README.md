# COMP 3670 Heartbeat Monitor

A local network monitor that uses UDP heartbeats to detect when a device stops responding. It can run a single fixed timeout or compare three fixed timeouts with an adaptive timeout.

## Run on one machine

Use Python 3.10 or newer. The client, monitor, and experiment runner use the Python standard library.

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

Both programs default to `--interval 1`. In single-detector mode the monitor waits for three intervals by default. Set `--timeout` to use a different wait in seconds.

## Compare the detectors

Run the monitor in comparison mode and start the client as usual in a second terminal.

```sh
python3 monitor.py --compare
```

Set the same `--interval` on the client and monitor when changing the heartbeat rate. The monitor timestamps each accepted packet once and shares it with all four detectors. Each transition shows the detector name and the timeout it used.

| Detector | Time before marking offline |
| --- | --- |
| `fixed-2` | 2 heartbeat intervals |
| `fixed-3` | 3 heartbeat intervals |
| `fixed-5` | 5 heartbeat intervals |
| `adaptive` | 3 intervals at startup, then a value between 2 and 6 intervals |

The adaptive detector keeps up to 20 gaps between accepted heartbeats per device. After five gaps, it estimates the timeout as the mean gap plus four population standard deviations, then limits the result to the 2–6 interval range. A client restart or a gap longer than six intervals clears the history and restores the startup timeout.

Run the detector checks with `python3 -m unittest`.

## Run the experiments

Run a quick comparison at the default one-second heartbeat interval.

```sh
python3 experiment.py
```

Run ten trials per scenario and heartbeat interval for the final comparison.

```sh
python3 experiment.py --seed 3670 --trials 10 --interval 0.5 --interval 1 --interval 2
```

The runner feeds all four detectors the same packet arrivals on a simulated clock. Each seed fixes the send schedules, jitter, and loss windows for that trial. The default is four simulated devices sending for 60 seconds. All scenarios get six clean intervals for warmup. After that, `clean` continues with immediate delivery, `jitter` adds a random delay of up to two seconds per packet, and `burst-loss` drops every packet sent during windows lasting two to four seconds. Each device stops sending at the configured time. Packets already in flight can still arrive.

Use `--scenario clean`, `--scenario jitter`, or `--scenario burst-loss` to select profiles. The options can be repeated. See `python3 experiment.py --help` for device count, duration, and output options. Use the live UDP commands above for the demo.

Each run writes three files into a new folder under `results/`.

| File | What it records |
| --- | --- |
| `packets.csv` | One row per simulated send, with sequence number, send time, arrival time, and payload length. A blank arrival time marks simulated loss. |
| `events.csv` | Each planned client stop and detector transition, with the event time on the simulated clock. |
| `summary.csv` | One row per detector and device in each trial, with false alerts, detection delay, and offered traffic. |

The false-alert rate uses the time from a device's first accepted heartbeat to its planned stop. Detection delay is the time to the first offline transition at or after the stop. If a detector already marked the device offline before it stopped, the row has `already_offline_at_stop=1` and a blank delay. Count those cases separately when summarizing results. Traffic columns repeat across the four detector rows because the rules share the packet stream. When totaling traffic, count each device once per trial. The byte rate measures heartbeat payload offered before simulated loss.

## Final trial results

The final run used the command above with seeds 3670–3679, three scenarios, and three heartbeat intervals. Each of the **90 simulated trials** ran four senders for 60 seconds. The raw [packet trace](results/final/packets.csv), [event log](results/final/events.csv), and [per-device summary](results/final/summary.csv) are in `results/final/`.

| Chart | Calculation | Source table |
| --- | --- | --- |
| [False offline alerts](results/final/false-offline-alerts.png) | Total false alerts divided by total monitored device-minutes for each detector, scenario, and interval | [Detector metrics](results/final/detector_metrics.csv) |
| [Detection delay](results/final/detection-delay.png) | Median and 25th–75th percentiles for clients that were online just before stopping. The lower panels show the share already offline. | [Detector metrics](results/final/detector_metrics.csv) |
| [Heartbeat traffic](results/final/heartbeat-traffic.png) | Mean offered packets and JSON payload bytes per second across trials, summed across senders within each trial | [Traffic metrics](results/final/traffic_metrics.csv) |

With Matplotlib installed, regenerate the charts and aggregate tables from the committed CSVs.

```sh
python3 plot_results.py results/final
```

Verification from a fresh clone at `46b9ca9` passed all eight tests, reproduced the three raw CSVs byte for byte, and regenerated the three charts.

## Week 12 presentation

Download the [PowerPoint with timed speaker notes](presentation/comp3670-udp-heartbeat-monitor.pptx).

The slides and speaker notes are ready for rehearsal. Slides 1–8 target **7:40 total**, including the live demo from **4:45 to 6:55**. Slide 9 has the full detection-delay chart for questions. Confirm the presentation slot in Brightspace and choose one presenter. Other team members can drive the demo and answer questions.

Rehearse the sender start, stop, and restart on two laptops before class. The demo notes use UDP port 9000 for the LAN monitor and port 9001 for the loopback fallback, so both monitors can be ready. Switch to the fallback if the LAN sender produces no `ONLINE` lines within five seconds.

## Report outline

The team-written report is due **Dec 9**. Aim for 14–15 pages within the required 10–25 pages, one column, single-spaced, in 14-point font.

| Section | Owner | Target pages | What to include |
| --- | --- | ---: | --- |
| Title and abstract | Marco | 1 | Registered team names, problem, approach, and main finding. Write the abstract after the results. |
| Introduction | Marco | 1 | Why a UDP heartbeat monitor infers failure from silence. State the trade-off between false alerts, detection delay, and traffic. |
| System design | Marco | 2 | Sender and monitor diagram, packet fields, and how the four rules use the same arrivals. |
| Implementation | Marco | 2 | Packet acceptance, timeout expiry, and restart behavior. Explain fixed `2T`, `3T`, and `5T` and the adaptive calculation, with a one-second example. |
| Experimental method | Matteo | 2 | The 90-trial matrix, six-interval warm-up, impairment profiles, scheduled stop, and metric definitions. |
| Results | Marco | 3 | Use the [false-alert](results/final/false-offline-alerts.png), [detection-delay](results/final/detection-delay.png), and [heartbeat traffic](results/final/heartbeat-traffic.png) charts. Compare the same half-second variable-delay case across the first two figures. |
| Discussion and conclusion | Marco | 1–2 | Compare the rules under one-second burst loss. Explain what the simulator covers and how the six-interval warm-up gives different cadences different amounts of time under impairment. |
| Verification and reproduction | Matteo | 2 | Test results, live demo observations, commit, Python version, commands, seeds, and links to the data and plotting script. |

Use the [verified detector metrics](results/final/detector_metrics.csv) and [traffic metrics](results/final/traffic_metrics.csv) when checking the draft. At 0.5-second intervals under variable delay, fixed 2× had a 0.63 s median across 27 of 40 stops. The other 13 clients were already flagged offline when they stopped. The traffic chart counts packets and JSON payload bytes offered before simulated loss.

## Remaining milestones

Marco owns about **70%** of the remaining work, including the technical sections, results, final assembly, and submission. Matteo owns about **30%**, including methods, reproduction, and demo rehearsal. Confirm the Brightspace team roster and record each member's actual contributions.

| When | Marco | Matteo |
| --- | --- | --- |
| Nov 27 | Set up the report and check Brightspace registration and submission instructions. | Confirm the Week 12 slot and prepare the LAN and loopback demo paths. |
| Before the Week 12 presentation | Rehearse the talk with the chosen presenter and practice explaining the delay sample counts. | Test both demo paths and rehearse the sender handoff. |
| Nov 28–Dec 2 | Draft the introduction, design, implementation, and results. Draw the system diagram. | Draft methods and reproduction. Follow this README from a fresh clone and record the live check. |
| Dec 3–5 | Write the discussion, conclusion, and abstract. Assemble the first draft. | Cross-check chart values and captions and review the method and metric definitions. |
| Dec 6–8 | Revise and format the report. Verify that the source is accessible through the required submission method. | Check that the final files open and the reproduction commands run. |
| Dec 9 | Submit the report and source as directed in Brightspace and keep the receipt. | Verify that the uploaded files are the final versions. |
