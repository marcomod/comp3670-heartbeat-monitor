"""Compare failure detectors using the same accepted UDP heartbeats."""

from collections import deque
from dataclasses import dataclass, field
from statistics import fmean, pstdev
from typing import Iterator

from heartbeat import Heartbeat


FIXED_INTERVALS = (2, 3, 5)


class AdaptiveTimeout:
    """Estimate a bounded timeout from a device's recent arrival gaps."""

    def __init__(self, interval: float) -> None:
        self.startup = 3 * interval
        self.minimum = 2 * interval
        self.maximum = 6 * interval
        self.gaps: deque[float] = deque(maxlen=20)
        self.seconds = self.startup

    def reset(self) -> None:
        self.gaps.clear()
        self.seconds = self.startup

    def observe(self, gap: float) -> None:
        if gap > self.maximum:
            self.reset()
            return

        self.gaps.append(gap)
        if len(self.gaps) >= 5:
            estimate = fmean(self.gaps) + 4 * pstdev(self.gaps)
            self.seconds = min(self.maximum, max(self.minimum, estimate))


@dataclass
class Device:
    session: str
    sequence: int
    last_seen: float
    adaptive: AdaptiveTimeout | None = None
    retired_sessions: set[str] = field(default_factory=set)
    online_detectors: set[str] = field(default_factory=set)

    def accept(self, heartbeat: Heartbeat, received_at: float) -> bool:
        if heartbeat.session == self.session:
            if heartbeat.sequence <= self.sequence:
                return False
            if self.adaptive is not None:
                self.adaptive.observe(received_at - self.last_seen)
        else:
            if heartbeat.session in self.retired_sessions:
                return False
            self.retired_sessions.add(self.session)
            self.session = heartbeat.session
            if self.adaptive is not None:
                self.adaptive.reset()

        self.sequence = heartbeat.sequence
        self.last_seen = received_at
        return True


@dataclass(frozen=True)
class StatusChange:
    device: str
    detector: str
    online: bool
    at: float
    timeout: float
    silence: float = 0.0


class DetectorMonitor:
    """Update each detector with one receiver clock and one packet stream."""

    def __init__(
        self, timeout: float | None = None, *, compare: bool = False, interval: float = 1.0
    ) -> None:
        self.interval = interval
        self.compare = compare
        self.devices: dict[str, Device] = {}
        if compare:
            self.fixed_timeouts = {f"fixed-{count}": count * interval for count in FIXED_INTERVALS}
        else:
            self.fixed_timeouts = {"fixed": 3 * interval if timeout is None else timeout}

    def _timeouts(self, device: Device) -> Iterator[tuple[str, float]]:
        yield from self.fixed_timeouts.items()
        if device.adaptive is not None:
            yield "adaptive", device.adaptive.seconds

    def next_deadline(self) -> float | None:
        """Return the next online detector's expiry on the receiver clock."""
        return min(
            (
                device.last_seen + timeout
                for device in self.devices.values()
                for detector, timeout in self._timeouts(device)
                if detector in device.online_detectors
            ),
            default=None,
        )

    def process(self, now: float, heartbeat: Heartbeat | None = None) -> list[StatusChange]:
        """Check expired deadlines before processing an optional arrival at now."""
        changes = []
        for device_id, device in self.devices.items():
            silence = now - device.last_seen
            for detector, timeout in self._timeouts(device):
                if detector in device.online_detectors and now >= device.last_seen + timeout:
                    device.online_detectors.remove(detector)
                    changes.append(StatusChange(device_id, detector, False, now, timeout, silence))

        if heartbeat is None:
            return changes

        device = self.devices.get(heartbeat.device)
        if device is None:
            adaptive = AdaptiveTimeout(self.interval) if self.compare else None
            device = Device(heartbeat.session, heartbeat.sequence, now, adaptive)
            self.devices[heartbeat.device] = device
        elif not device.accept(heartbeat, now):
            return changes

        for detector, timeout in self._timeouts(device):
            if detector not in device.online_detectors:
                device.online_detectors.add(detector)
                changes.append(StatusChange(heartbeat.device, detector, True, now, timeout))

        return changes
