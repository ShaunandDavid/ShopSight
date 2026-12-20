"""Read only the three lamp bands in each calibrated rectangle."""
from collections import deque
import math
import statistics

import numpy as np

RUNNING = {"running", "warning"}
STALE = 3.0


def classify(rgb, box):
    """box is normalized left, top, right, bottom of the translucent stack."""
    h, w = rgb.shape[:2]
    x, y, right, bottom = [round(v * n) for v, n in zip(box, (w, h, w, h))]
    if right - x < 3 or bottom - y < 9:
        return "unknown"
    parts = np.array_split(rgb[y:bottom, x:right], 3)
    lit = []
    for i, band in enumerate(parts):
        r, g, b = band.astype(np.int16).transpose(2, 0, 1)
        # Ignore white cores, gray housings and dim background. Use the colored
        # edges too. Amber LEDs often clip to yellow on automatic exposure.
        if i == 0:
            mask = (r >= 135) & (r - g >= 45) & (r - b >= 35)
        elif i == 1:
            mask = (r >= 145) & (g >= 65) & (g - b >= 32) & (r + 12 >= g) & (g * 4 >= r)
        else:
            mask = (g >= 125) & (g - r >= 38) & (g - b >= 12)
        lit.append(np.count_nonzero(mask) >= max(3, math.ceil(mask.size * .05)))
    return {(False, False, True): "running", (True, False, True): "warning",
            (True, False, False): "red", (False, True, False): "done"}.get(
                tuple(lit), "unknown")


class Cycle:
    """A cycle ends only on stable orange. Clock values are monotonic seconds."""
    def __init__(self, target):
        self.target = target
        self.samples = deque(maxlen=15)
        self.finishes = 0
        self.disconnect()

    def disconnect(self):
        self.state = self.candidate = "offline"
        self.since = self.started = self.last = None

    def update(self, color, now):
        if self.last is not None and now - self.last >= STALE:
            self.disconnect()
        self.last = now
        if color != self.candidate:
            self.candidate = color
            self.pending = now
            return
        if color == self.state:
            return
        before = self.state
        self.state, self.since = color, self.pending
        if color in RUNNING:
            # A green feed at boot or after a gap is already in progress.
            if before in ("red", "done"):
                self.started = self.since
        else:
            if color == "done" and before in RUNNING:
                self.finishes += 1
                if self.started is not None:
                    length = self.since - self.started
                    if length >= 5:
                        self.samples.append(length)
            self.started = None

    def report(self, now):
        state = self.state
        if self.last is None or now - self.last >= STALE:
            state = "offline"
        estimate = statistics.median(self.samples) if len(self.samples) >= 3 else self.target
        elapsed = None
        if state in RUNNING and self.started is not None:
            elapsed = max(0, int(now - self.started))
        return dict(state=state, elapsed=elapsed, target=round(estimate),
                    age=None if state == "offline" else max(0, int(now - self.since)),
                    finishes=self.finishes, learned=len(self.samples) >= 3)
