import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from experiment import Packet, Trial, make_packets, replay, summary_rows
from heartbeat import Heartbeat


class ExperimentTests(unittest.TestCase):
    def test_seed_controls_impairments_with_paired_send_schedules(self):
        clean = make_packets(Trial("clean", 3670, 1, 30, 2))
        jitter_trial = Trial("jitter", 3670, 1, 30, 2)
        jitter = make_packets(jitter_trial)
        loss = make_packets(Trial("burst-loss", 3670, 1, 30, 2))

        self.assertEqual(jitter, make_packets(jitter_trial))
        self.assertNotEqual(jitter, make_packets(Trial("jitter", 3671, 1, 30, 2)))
        self.assertEqual([packet.sent_at for packet in clean], [packet.sent_at for packet in jitter])
        self.assertEqual([packet.sent_at for packet in clean], [packet.sent_at for packet in loss])
        self.assertTrue(all(packet.arrival_at == packet.sent_at for packet in clean))
        self.assertTrue(any(packet.arrival_at > packet.sent_at for packet in jitter))
        self.assertTrue(all(
            packet.arrival_at == packet.sent_at
            for packet in jitter + loss
            if packet.sent_at < 6
        ))
        dropped = {packet.heartbeat.sequence for packet in loss
                   if packet.heartbeat.device == "device-1" and packet.arrival_at is None}
        self.assertTrue(any(sequence + 1 in dropped for sequence in dropped))

    def test_summary_distinguishes_false_alarm_from_detection_after_delayed_arrival(self):
        trial = Trial("jitter", 3670, 1, 6.25, 1)
        packets = [
            Packet(Heartbeat("device-1", "a" * 32, index), float(index), arrival, 70)
            for index, arrival in enumerate((0.0, 1.0, 2.0, 3.0, 4.0, 6.5))
        ]
        changes = replay(trial, packets)
        rows = {row[1]: row for row in summary_rows(trial, packets, changes)}

        self.assertEqual(rows["fixed-2"][3:7], (1, 60 / 6.25, 1, None))
        self.assertEqual(rows["fixed-3"][3:7], (0, 0, 0, 3.25))
        self.assertEqual(rows["fixed-5"][3:7], (0, 0, 0, 5.25))

    def test_cli_repeats_csv_output_and_clean_scenario_has_no_false_alerts(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            command = [
                sys.executable, str(Path(__file__).with_name("experiment.py")),
                "--trials", "2", "--interval", "0.5", "--interval", "1",
                "--duration", "20", "--devices", "2", "--output-dir", directory,
            ]
            for _ in range(2):
                subprocess.run(command, check=True, capture_output=True, timeout=20)
            first, second = sorted(base.iterdir())

            for filename in ("packets.csv", "events.csv", "summary.csv"):
                self.assertEqual((first / filename).read_bytes(), (second / filename).read_bytes())

            with (first / "summary.csv").open(encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 3 * 2 * 2 * 2 * 4)
            clean = [row for row in rows if row["scenario"] == "clean"]
            self.assertTrue(all(row["false_offline_alerts"] == "0" for row in clean))
            self.assertTrue(all(float(row["detection_delay_s"]) > 0 for row in clean))
            self.assertEqual(
                {float(row["offered_packets_per_s"]) for row in clean if row["interval_s"] == "0.5"},
                {2.0},
            )

            with (first / "events.csv").open(encoding="utf-8", newline="") as file:
                stops = [row for row in csv.DictReader(file) if row["event"] == "client_stop"]
            self.assertEqual(len(stops), 3 * 2 * 2 * 2)
            self.assertTrue(all(float(row["time_s"]) == 20 for row in stops))


if __name__ == "__main__":
    unittest.main()
