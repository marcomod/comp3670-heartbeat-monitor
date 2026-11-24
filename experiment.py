"""Replay seeded heartbeat traffic and compare detector performance."""

import argparse
import csv
import random
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import astuple, dataclass
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TextIO

from detectors import DetectorMonitor, StatusChange
from heartbeat import Heartbeat, positive_seconds


SCENARIOS = ("clean", "jitter", "burst-loss")
MAX_JITTER_S = 2.0
WARMUP_INTERVALS = 6
TRIAL_FIELDS = ("scenario", "seed", "interval_s", "stop_at_s", "device_count")


@dataclass(frozen=True)
class Trial:
    scenario: str
    seed: int
    interval_s: float
    stop_at_s: float
    device_count: int


@dataclass(frozen=True)
class Packet:
    heartbeat: Heartbeat
    sent_at: float
    arrival_at: float | None
    payload_bytes: int


def loss_windows(
    rng: random.Random, warmup: float, stop_at: float
) -> Iterator[tuple[float, float]]:
    start = warmup + rng.uniform(1, 3)
    while start < stop_at:
        end = start + rng.uniform(2, 4)
        yield start, end
        start = end + rng.uniform(4, 10)


def make_packets(trial: Trial) -> list[Packet]:
    packets = []
    warmup = WARMUP_INTERVALS * trial.interval_s
    for index in range(1, trial.device_count + 1):
        rng = random.Random(f"{trial.seed}:{index}")
        phase = rng.random() * trial.interval_s
        windows = (
            list(loss_windows(rng, warmup, trial.stop_at_s))
            if trial.scenario == "burst-loss"
            else []
        )
        device_id = f"device-{index}"
        session = f"{index:032x}"
        sequence = 0
        sent_at = phase
        while sent_at < trial.stop_at_s:
            if any(start <= sent_at < end for start, end in windows):
                arrival_at = None
            elif trial.scenario == "jitter" and sent_at >= warmup:
                arrival_at = sent_at + rng.uniform(0, MAX_JITTER_S)
            else:
                arrival_at = sent_at
            heartbeat = Heartbeat(device_id, session, sequence)
            packets.append(Packet(heartbeat, sent_at, arrival_at, len(heartbeat.encode())))
            sequence += 1
            sent_at = phase + sequence * trial.interval_s
    return packets


def expire_through(monitor: DetectorMonitor, until: float) -> Iterator[StatusChange]:
    deadline = monitor.next_deadline()
    while deadline is not None and deadline <= until:
        yield from monitor.process(deadline)
        deadline = monitor.next_deadline()


def replay(trial: Trial, packets: list[Packet]) -> list[StatusChange]:
    monitor = DetectorMonitor(compare=True, interval=trial.interval_s)
    arrivals = sorted(
        (packet.arrival_at, index)
        for index, packet in enumerate(packets)
        if packet.arrival_at is not None
    )
    changes = []
    for arrival, index in arrivals:
        changes.extend(expire_through(monitor, arrival))
        changes.extend(monitor.process(arrival, packets[index].heartbeat))

    # In-flight arrivals can reach the receiver after the simulated sender stops.
    changes.extend(expire_through(monitor, float("inf")))
    return changes


def status_rows(trial: Trial, changes: Iterable[StatusChange]) -> list[tuple]:
    rows = [
        (trial.stop_at_s, f"device-{index}", "client_stop", None, None, None)
        for index in range(1, trial.device_count + 1)
    ]
    rows.extend(
        (
            change.at, change.device, "online" if change.online else "offline",
            change.detector, change.timeout, change.silence,
        )
        for change in changes
    )
    return sorted(rows, key=lambda row: row[0])


def summary_rows(
    trial: Trial, packets: list[Packet], changes: list[StatusChange]
) -> Iterator[tuple]:
    packets_by_device = defaultdict(list)
    changes_by_detector = defaultdict(list)
    for packet in packets:
        packets_by_device[packet.heartbeat.device].append(packet)
    for change in changes:
        changes_by_detector[change.device, change.detector].append(change)

    for (device, detector), history in changes_by_detector.items():
        device_packets = packets_by_device[device]
        offered = len(device_packets)
        dropped = sum(packet.arrival_at is None for packet in device_packets)
        payload_bytes = sum(packet.payload_bytes for packet in device_packets)

        before_stop = [change for change in history if change.at < trial.stop_at_s]
        monitored_s = trial.stop_at_s - before_stop[0].at
        false_alerts = sum(not change.online for change in before_stop)
        already_offline = not before_stop[-1].online
        delay = None
        if not already_offline:
            delay = next(
                (change.at - trial.stop_at_s for change in history[len(before_stop):] if not change.online),
                None,
            )
        yield (
            device, detector, monitored_s, false_alerts, false_alerts * 60 / monitored_s,
            int(already_offline), delay, offered, dropped, payload_bytes,
            offered / trial.stop_at_s, payload_bytes / trial.stop_at_s,
        )


def csv_writer(handle: TextIO, fields: tuple[str, ...]):
    writer = csv.writer(handle)
    writer.writerow(TRIAL_FIELDS + fields)
    return writer


def write_results(directory: Path, trials: Iterable[Trial]) -> None:
    with (
        (directory / "packets.csv").open("w", encoding="utf-8", newline="") as packet_file,
        (directory / "events.csv").open("w", encoding="utf-8", newline="") as event_file,
        (directory / "summary.csv").open("w", encoding="utf-8", newline="") as summary_file,
    ):
        packet_writer = csv_writer(
            packet_file, ("device", "seq", "sent_at_s", "arrival_at_s", "payload_bytes")
        )
        event_writer = csv_writer(
            event_file, ("time_s", "device", "event", "detector", "timeout_s", "silence_s")
        )
        summary_writer = csv_writer(
            summary_file,
            (
                "device", "detector", "monitored_active_s", "false_offline_alerts",
                "false_alerts_per_device_minute", "already_offline_at_stop", "detection_delay_s",
                "packets_offered", "packets_dropped", "payload_bytes_offered",
                "offered_packets_per_s", "offered_payload_bytes_per_s",
            ),
        )

        for trial in trials:
            packets = make_packets(trial)
            changes = replay(trial, packets)
            settings = astuple(trial)
            packet_writer.writerows(
                settings + (
                    packet.heartbeat.device, packet.heartbeat.sequence, packet.sent_at,
                    packet.arrival_at, packet.payload_bytes,
                )
                for packet in packets
            )
            event_writer.writerows(settings + row for row in status_rows(trial, changes))
            summary_writer.writerows(settings + row for row in summary_rows(trial, packets, changes))


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("enter a positive integer")
    return number


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", action="append", choices=SCENARIOS,
                        help="scenario to run, repeat to select several (default: all)")
    parser.add_argument("--seed", type=int, default=3670, help="first trial seed (default: 3670)")
    parser.add_argument("--trials", type=positive_int, default=5,
                        help="number of consecutive seeds per scenario and interval (default: 5)")
    parser.add_argument("--interval", action="append", type=positive_seconds,
                        help="heartbeat interval in seconds, repeat for several rates (default: 1)")
    parser.add_argument("--devices", type=positive_int, default=4,
                        help="senders per trial (default: 4)")
    parser.add_argument("--duration", type=positive_seconds, default=60.0,
                        help="simulated seconds of sender activity (default: 60)")
    parser.add_argument("--output-dir", type=Path, default=Path("results"),
                        help="parent directory for a new run folder (default: results)")
    args = parser.parse_args()

    scenarios = list(dict.fromkeys(args.scenario or SCENARIOS))
    intervals = list(dict.fromkeys(args.interval or [1.0]))
    if args.duration <= WARMUP_INTERVALS * max(intervals):
        parser.error("--duration must exceed six intervals to leave time after warmup")

    seeds = range(args.seed, args.seed + args.trials)
    trials = (
        Trial(scenario, seed, interval, args.duration, args.devices)
        for scenario, interval, seed in product(scenarios, intervals, seeds)
    )
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".run-", dir=args.output_dir) as scratch:
            draft = Path(scratch)
            write_results(draft, trials)
            published = draft.with_name(draft.name[1:])
            draft.rename(published)
    except OSError as error:
        parser.exit(1, f"Experiment output error: {error}\n")
    print(f"Finished {len(scenarios) * len(intervals) * args.trials} trials. CSVs are in {published}")


if __name__ == "__main__":
    main()
