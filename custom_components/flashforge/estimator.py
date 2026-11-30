"""Estimate the remaining print time, the printers don't report it."""

from __future__ import annotations

from collections import deque

from .const import STATUS_PRINTING, STATUS_READY

# Progress (percentage points) that must be observed before estimating, the
# first layers are slow and would make the estimate far too long.
MIN_PROGRESS_FOR_ESTIMATE = 10
# The rate is measured over the last percentage points of progress. The
# progress isn't linear in time (slow first layers, often faster towards the
# end), the recent rate predicts the rest much better than the average.
RATE_WINDOW = 5
# A smaller drop of the progress is noise, a bigger one is a new print.
PROGRESS_NOISE = 1.0
# Samples in a row with status READY that end a print, a single one is noise.
READY_SAMPLES_TO_RESET = 2

STATE_NOT_PRINTING = "not_printing"
STATE_WAITING_FOR_PROGRESS = "waiting_for_progress"
STATE_COLLECTING = "collecting"
STATE_ESTIMATING = "estimating"

RESET_READY = "ready"
RESET_NEW_PRINT = "new_print"
RESET_NO_PROGRESS = "no_progress"


class PrintTimeEstimator:
    """
    Estimate the remaining print time from the print progress.

    The progress rate is measured over the last RATE_WINDOW percentage points
    of progress steps. Time not spent printing (heating up before the first
    step, paused) doesn't count. No estimate is made until the progress
    advanced at least MIN_PROGRESS_FOR_ESTIMATE percentage points.

    A print ends when the progress drops (new print) or the printer is READY
    for READY_SAMPLES_TO_RESET samples in a row.
    """

    def __init__(self) -> None:
        """Initialize."""
        self._ready_samples = 0
        self.resets = 0
        self.last_reset: str | None = None
        self._reset()

    @property
    def state(self) -> str:
        """Why there is or isn't an estimate, for diagnostics."""
        if not self._last_printing:
            return STATE_NOT_PRINTING
        if self._first_step is None:
            return STATE_WAITING_FOR_PROGRESS
        if self.remaining is None:
            return STATE_COLLECTING
        return STATE_ESTIMATING

    @property
    def observed_progress(self) -> float:
        """Progress (percentage points) the estimate is based on."""
        if self._first_step is None:
            return 0.0
        return round(self._steps[-1][0] - self._first_step[0], 1)

    def _reset(self, reason: str | None = None) -> None:
        if reason is not None:
            self.resets += 1
            self.last_reset = reason
        self._printing_time = 0.0
        self._last_time: float | None = None
        self._last_progress: float | None = None
        self._last_printing = False
        # (progress, printing time) when the progress changed: the first one
        # and the ones of the rate window.
        self._first_step: tuple[float, float] | None = None
        self._steps: deque[tuple[float, float]] = deque()
        self.remaining: float | None = None

    def update(self, *, status: str | None, progress: float | None, now: float) -> None:
        """Add a sample, now is a monotonic time in seconds."""
        status = status.strip().upper() if status else status
        self._ready_samples = self._ready_samples + 1 if status == STATUS_READY else 0

        if progress is None:
            if self._last_progress is not None:
                self._reset(RESET_NO_PROGRESS)
        elif self._ready_samples == READY_SAMPLES_TO_RESET:
            self._reset(RESET_READY)
        elif self._last_progress is not None:
            if progress < self._last_progress - PROGRESS_NOISE:
                self._reset(RESET_NEW_PRINT)
            elif progress < self._last_progress:
                # Noise, keep the highest progress.
                progress = self._last_progress

        if self._last_printing and self._last_time is not None:
            # It was printing at the last sample, count the time since then.
            self._printing_time += now - self._last_time

        printing = status == STATUS_PRINTING and progress is not None

        if (
            printing
            and self._last_progress is not None
            and progress > self._last_progress
        ):
            step = (progress, self._printing_time)
            if self._first_step is None:
                self._first_step = step
            self._steps.append(step)
            # Keep the latest step at least RATE_WINDOW before this one.
            while len(self._steps) > 1 and self._steps[1][0] <= progress - RATE_WINDOW:
                self._steps.popleft()

        self._last_time = now
        self._last_progress = progress
        self._last_printing = printing
        self.remaining = self._estimate() if printing else None

    def _estimate(self) -> float | None:
        if self._first_step is None:
            return None
        (start_progress, start_time), (progress, time) = self._steps[0], self._steps[-1]
        if (
            progress - self._first_step[0] < MIN_PROGRESS_FOR_ESTIMATE
            or time <= start_time
        ):
            return None
        rate = (progress - start_progress) / (time - start_time)
        since_step = self._printing_time - time
        return max(0.0, (100 - progress) / rate - since_step)
