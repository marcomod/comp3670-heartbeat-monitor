"""Create the detector and traffic figures from an experiment run."""

import argparse
import csv
from collections import defaultdict
from dataclasses import astuple, dataclass, fields
from math import ceil
from pathlib import Path
from statistics import fmean, quantiles

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter


SCENARIOS = {"clean": "Clean", "jitter": "Variable delay", "burst-loss": "Burst loss"}
DETECTORS = {
    "fixed-2": ("Fixed 2×", "#245B84", "o"),
    "fixed-3": ("Fixed 3×", "#6D5290", "s"),
    "fixed-5": ("Fixed 5×", "#B45C18", "D"),
    "adaptive": ("Adaptive", "#0F7663", "^"),
}
INK = "#172A3A"
MUTED = "#475D70"
GRID = "#DDE5EC"


@dataclass(frozen=True)
class DetectorMetrics:
    scenario: str
    interval_s: float
    detector: str
    client_stops: int
    monitored_device_minutes: float
    false_offline_alerts: int
    false_alerts_per_device_minute: float
    already_offline_at_stop: int
    measured_delays: int
    delay_p25_s: float | None
    delay_median_s: float | None
    delay_p75_s: float | None


@dataclass(frozen=True)
class TrafficMetrics:
    interval_s: float
    trials: int
    mean_offered_packets_per_s: float
    mean_offered_payload_bytes_per_s: float


def detector_metrics(summary: Path) -> list[DetectorMetrics]:
    groups = defaultdict(list)
    with summary.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            groups[row["scenario"], float(row["interval_s"]), row["detector"]].append(row)

    metrics = []
    scenario_order = list(SCENARIOS)
    detector_order = list(DETECTORS)
    keys = sorted(
        groups, key=lambda key: (scenario_order.index(key[0]), key[1], detector_order.index(key[2]))
    )
    for scenario, interval, detector in keys:
        rows = groups[scenario, interval, detector]
        active_minutes = sum(float(row["monitored_active_s"]) for row in rows) / 60
        false_alerts = sum(int(row["false_offline_alerts"]) for row in rows)
        already_offline = sum(int(row["already_offline_at_stop"]) for row in rows)
        delays = [float(row["detection_delay_s"]) for row in rows if row["detection_delay_s"]]
        if len(delays) > 1:
            p25, median, p75 = quantiles(delays, n=4, method="inclusive")
        elif delays:
            p25 = median = p75 = delays[0]
        else:
            p25 = median = p75 = None
        metrics.append(DetectorMetrics(
            scenario, interval, detector, len(rows), active_minutes, false_alerts,
            false_alerts / active_minutes, already_offline, len(delays), p25, median, p75,
        ))
    return metrics


def traffic_metrics(packets: Path) -> list[TrafficMetrics]:
    trial_totals = defaultdict(lambda: [0, 0])
    with packets.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            trial = (float(row["interval_s"]), row["scenario"], row["seed"], float(row["stop_at_s"]))
            counts = trial_totals[trial]
            counts[0] += 1
            counts[1] += int(row["payload_bytes"])

    rates_by_interval = defaultdict(list)
    for (interval, _, _, stop_at), (packet_count, payload_bytes) in trial_totals.items():
        rates_by_interval[interval].append((packet_count / stop_at, payload_bytes / stop_at))

    metrics = []
    for interval, rates in sorted(rates_by_interval.items()):
        packets_per_s, payload_bytes_per_s = zip(*rates)
        metrics.append(TrafficMetrics(
            interval, len(rates), fmean(packets_per_s), fmean(payload_bytes_per_s)
        ))
    return metrics


def write_metrics(path: Path, rows: list[DetectorMetrics] | list[TrafficMetrics]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(field.name for field in fields(rows[0]))
        writer.writerows(astuple(row) for row in rows)


def heading(figure, title: str, subtitle: str, left: float) -> None:
    figure.text(left, 0.95, title, fontsize=23, fontweight="bold", va="top")
    figure.text(left, 0.875, subtitle, fontsize=11.5, color=MUTED, va="top")


def style_axis(axis) -> None:
    axis.set_axisbelow(True)
    axis.grid(axis="y", color=GRID, linewidth=0.8)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(length=0, pad=7)


def save_chart(figure, path: Path) -> None:
    figure.savefig(path, dpi=180, facecolor="white")
    plt.close(figure)


def false_alerts_chart(metrics, scenarios, intervals, path: Path) -> None:
    figure, axes = plt.subplots(1, len(scenarios), figsize=(12.8, 4.6), squeeze=False)
    figure.subplots_adjust(left=0.12, right=0.90, top=0.72, bottom=0.21, wspace=0.20)
    heading(
        figure, "False offline alerts",
        "Simulated offline alerts per monitored device-minute while the sender was still active",
        left=0.12,
    )
    maximum = max(row.false_alerts_per_device_minute for row in metrics.values()) or 1
    palette = LinearSegmentedColormap.from_list(
        "false_alert_rate", ["#F6F9FC", "#BBD8EC", "#5B93BD", "#1E517A"]
    )
    for index, (scenario, axis) in enumerate(zip(scenarios, axes[0])):
        values = [
            [metrics[scenario, interval, detector].false_alerts_per_device_minute
             for interval in intervals]
            for detector in DETECTORS
        ]
        image = axis.imshow(values, cmap=palette, vmin=0, vmax=maximum, aspect="auto")
        axis.set_title(SCENARIOS[scenario], loc="left", fontweight="bold", pad=9)
        axis.set_xticks(range(len(intervals)), [f"{interval:g}" for interval in intervals])
        labels = [label for label, _, _ in DETECTORS.values()] if index == 0 else []
        axis.set_yticks(range(len(DETECTORS)))
        axis.tick_params(axis="y", labelleft=index == 0)
        if labels:
            axis.set_yticklabels(labels)
        axis.tick_params(which="both", length=0, pad=7)
        for spine in axis.spines.values():
            spine.set_visible(False)
        axis.set_xticks([cell + 0.5 for cell in range(len(intervals) - 1)], minor=True)
        axis.set_yticks([cell + 0.5 for cell in range(len(DETECTORS) - 1)], minor=True)
        axis.grid(which="minor", color="white", linewidth=1.5)
        for row, rates in enumerate(values):
            for column, rate in enumerate(rates):
                axis.text(column, row, f"{rate:.2f}", ha="center", va="center", fontsize=12,
                          color="white" if rate > maximum * 0.58 else INK)

    bar = figure.colorbar(image, cax=figure.add_axes((0.92, 0.21, 0.012, 0.51)))
    bar.outline.set_visible(False)
    bar.ax.yaxis.set_major_locator(MaxNLocator(5))
    bar.ax.tick_params(length=0, pad=6)
    figure.supxlabel("Heartbeat interval (seconds)", x=0.51, y=0.065, fontsize=12)
    save_chart(figure, path)


def detection_delay_chart(metrics, scenarios, intervals, path: Path) -> None:
    figure, axes = plt.subplots(
        2, len(scenarios), figsize=(13.0, 7.4), squeeze=False,
        sharex="col", sharey="row", gridspec_kw={"height_ratios": (2, 1)},
    )
    figure.subplots_adjust(left=0.10, right=0.97, top=0.73, bottom=0.17, wspace=0.15, hspace=0.32)
    heading(figure, "Delay to detect a client stop",
            "Median simulated delay with the middle 50% of observations shown as whiskers", left=0.10)
    legend = [
        Line2D([], [], marker=marker, color=color, linestyle="none", markersize=7, label=label)
        for label, color, marker in DETECTORS.values()
    ]
    figure.legend(handles=legend, loc="upper left", bbox_to_anchor=(0.089, 0.838),
                  ncol=len(DETECTORS), frameon=False, fontsize=10.5)

    for column, scenario in enumerate(scenarios):
        upper, lower = axes[:, column]
        upper.set_title(SCENARIOS[scenario], loc="left", fontweight="bold", pad=8)
        for axis in (upper, lower):
            style_axis(axis)
            axis.set_xlim(-0.5, len(intervals) - 0.5)
            axis.yaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 2.5, 5, 10]))
        lower.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        lower.set_xticks(range(len(intervals)), [f"{interval:g}" for interval in intervals])
        for offset, (detector, (_, color, marker)) in zip(
            (-0.27, -0.09, 0.09, 0.27), DETECTORS.items()
        ):
            for index, interval in enumerate(intervals):
                row = metrics[scenario, interval, detector]
                x = index + offset
                if row.delay_median_s is not None:
                    upper.errorbar(
                        x, row.delay_median_s, marker=marker, color=color, markersize=5.5,
                        yerr=[[row.delay_median_s - row.delay_p25_s],
                              [row.delay_p75_s - row.delay_median_s]],
                        linewidth=1.4, capsize=3,
                    )
                lower.bar(x, row.already_offline_at_stop / row.client_stops, width=0.145, color=color)

    axes[0, 0].set_ylabel("Detection delay (seconds)", labelpad=10)
    axes[1, 0].set_ylabel("Already offline\nat stop (%)", labelpad=10)
    longest_delay = max((row.delay_p75_s or 0) for row in metrics.values())
    axes[0, 0].set_ylim(0, max(1, longest_delay * 1.10))
    worst_share = max(row.already_offline_at_stop / row.client_stops for row in metrics.values())
    share_limit = min(1, max(1, ceil(worst_share * 11)) / 10)
    axes[1, 0].set_ylim(0, share_limit)
    figure.supxlabel("Heartbeat interval (seconds)", x=0.535, y=0.085, fontsize=12)
    figure.text(0.10, 0.034, "Delay statistics include devices that were online immediately before the stop.",
                fontsize=10, color=MUTED)
    save_chart(figure, path)


def traffic_chart(rows: list[TrafficMetrics], path: Path) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(10.0, 4.8))
    figure.subplots_adjust(left=0.10, right=0.95, top=0.74, bottom=0.23, wspace=0.32)
    heading(figure, "Heartbeat traffic", "Mean offered traffic per simulated trial across all senders",
            left=0.10)
    series = [
        ("Packets per second", [row.mean_offered_packets_per_s for row in rows], "%g"),
        ("JSON payload bytes per second", [row.mean_offered_payload_bytes_per_s for row in rows], "%.2f"),
    ]
    for axis, (title, values, label_format) in zip(axes, series):
        style_axis(axis)
        axis.set_title(title, loc="left", fontweight="bold", pad=10)
        bars = axis.bar(range(len(rows)), values, width=0.54, color="#245B84")
        axis.bar_label(bars, fmt=label_format, padding=4, color=INK, fontsize=10.5)
        axis.set_xticks(range(len(rows)), [f"{row.interval_s:g}" for row in rows])
        axis.set_ylim(0, max(values) * 1.21)
        axis.yaxis.set_major_locator(MaxNLocator(5))
    figure.supxlabel("Heartbeat interval (seconds)", x=0.525, y=0.095, fontsize=12)
    figure.text(0.10, 0.035, "Traffic is counted before simulated loss. Payload is the encoded heartbeat JSON.",
                fontsize=10, color=MUTED)
    save_chart(figure, path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path("results/final"))
    directory = parser.parse_args().directory

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
    })
    detectors = detector_metrics(directory / "summary.csv")
    traffic = traffic_metrics(directory / "packets.csv")
    write_metrics(directory / "detector_metrics.csv", detectors)
    write_metrics(directory / "traffic_metrics.csv", traffic)

    metrics = {(row.scenario, row.interval_s, row.detector): row for row in detectors}
    scenarios = [scenario for scenario in SCENARIOS if any(row.scenario == scenario for row in detectors)]
    intervals = sorted({row.interval_s for row in detectors})
    false_alerts_chart(metrics, scenarios, intervals, directory / "false-offline-alerts.png")
    detection_delay_chart(metrics, scenarios, intervals, directory / "detection-delay.png")
    traffic_chart(traffic, directory / "heartbeat-traffic.png")


if __name__ == "__main__":
    main()
