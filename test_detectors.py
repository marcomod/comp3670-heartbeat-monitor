import unittest

from detectors import AdaptiveTimeout, DetectorMonitor
from heartbeat import Heartbeat


class DetectorMonitorTests(unittest.TestCase):
    def test_detectors_expire_independently_on_one_stream(self):
        monitor = DetectorMonitor(compare=True, interval=0.5)
        heartbeat = Heartbeat("laptop", "a" * 32, 0)

        self.assertEqual(
            [(change.detector, change.timeout) for change in monitor.process(0, heartbeat)],
            [("fixed-2", 1.0), ("fixed-3", 1.5), ("fixed-5", 2.5), ("adaptive", 1.5)],
        )
        self.assertEqual(monitor.process(0.99), [])
        self.assertEqual([change.detector for change in monitor.process(1.0)], ["fixed-2"])
        self.assertEqual(
            [change.detector for change in monitor.process(1.5)], ["fixed-3", "adaptive"]
        )
        self.assertEqual([change.detector for change in monitor.process(2.5)], ["fixed-5"])
        self.assertEqual(monitor.process(3), [])

        changes = monitor.process(3.1, Heartbeat("laptop", "a" * 32, 1))
        self.assertEqual(len(changes), 4)
        self.assertTrue(all(change.online and change.at == 3.1 for change in changes))

    def test_adaptive_history_is_per_device_and_resets_on_restart(self):
        monitor = DetectorMonitor(compare=True)
        jittery_arrivals = {0, 1, 5, 6, 10, 11}
        for now in range(12):
            monitor.process(now, Heartbeat("steady", "a" * 32, now))
            if now in jittery_arrivals:
                monitor.process(now, Heartbeat("jittery", "b" * 32, now))

        changes = monitor.process(13)
        self.assertEqual(
            [(change.device, change.timeout) for change in changes if change.detector == "adaptive"],
            [("steady", 2)],
        )
        changes = monitor.process(17)
        self.assertEqual(
            [(change.device, change.timeout) for change in changes if change.detector == "adaptive"],
            [("jittery", 6)],
        )
        changes = monitor.process(17, Heartbeat("jittery", "c" * 32, 0))
        adaptive = next(change for change in changes if change.detector == "adaptive")
        self.assertTrue(adaptive.online)
        self.assertEqual(adaptive.timeout, 3)

    def test_old_packets_do_not_refresh_any_detector(self):
        monitor = DetectorMonitor(compare=True)
        previous = "a" * 32
        current = "b" * 32
        monitor.process(0, Heartbeat("laptop", previous, 0))
        monitor.process(0.5, Heartbeat("laptop", current, 4))
        self.assertEqual(monitor.process(1, Heartbeat("laptop", current, 4)), [])
        self.assertEqual(monitor.process(1.5, Heartbeat("laptop", current, 3)), [])
        self.assertEqual(monitor.process(2, Heartbeat("laptop", previous, 9)), [])
        changes = monitor.process(5.5)
        self.assertEqual(len(changes), 4)
        self.assertTrue(all(not change.online and change.silence == 5 for change in changes))

    def test_custom_single_timeout(self):
        monitor = DetectorMonitor(timeout=1.25)
        monitor.process(0, Heartbeat("laptop", "a" * 32, 0))
        self.assertEqual(monitor.process(1.24), [])
        offline, = monitor.process(1.25)
        self.assertEqual((offline.detector, offline.online, offline.timeout), ("fixed", False, 1.25))


class AdaptiveTimeoutTests(unittest.TestCase):
    def test_window_ages_out_jitter_and_long_silence_restarts_warmup(self):
        timeout = AdaptiveTimeout(interval=1)
        for gap in (1, 4, 1, 4):
            timeout.observe(gap)
            self.assertEqual(timeout.seconds, 3)
        timeout.observe(1)
        self.assertEqual(timeout.seconds, 6)

        for _ in range(20):
            timeout.observe(1)
        self.assertEqual(timeout.seconds, 2)

        timeout.observe(7)
        self.assertEqual(timeout.seconds, 3)
        timeout.observe(1)
        self.assertEqual(timeout.seconds, 3)


if __name__ == "__main__":
    unittest.main()
