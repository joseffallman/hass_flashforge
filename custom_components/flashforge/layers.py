"""Smooth the current layer reported by the printer."""

from __future__ import annotations

from .const import STATUS_PRINTING

# Seconds after which a reading is too old to compare the next one with. With a
# longer polling interval the layer is shown as reported. The interval is set in
# steps of 10 seconds, so this is in between.
MAX_READING_AGE = 105

# Follow the printer down when two readings in a row are more than this many
# layers below the shown layer.
DROP_MARGIN = 1


class LayerFilter:
    """
    Remove short upward jumps from the current layer while printing.

    An Adventurer 5M sometimes reports the layer a few layers too high for one
    update, and once reported layer 26 before the first layer. So while
    printing the lower of the last two readings is taken, and the layer doesn't
    go back by a single layer. If a wrong reading gets through and two readings
    in a row are clearly lower, the layer follows the printer down again.
    Outside a print the layer is passed through as reported.

    The price is that the layer is one update behind while printing.
    """

    def __init__(self) -> None:
        """Initialize."""
        self.value: int | None = None
        self._last: int | None = None
        self._last_time = 0.0
        self._lowest = 0

    def update(self, status: str | None, layer: int | None, now: float) -> None:
        """Update with the latest reading from the printer."""
        if status != STATUS_PRINTING:
            # The next print starts over.
            self._last = None
            self.value = layer
            return
        if layer is None:
            return
        if self._last is None or now - self._last_time > MAX_READING_AGE:
            # Nothing to compare with yet, the next reading may be lower.
            self._lowest = 0
            self.value = layer
        else:
            lower, higher = sorted((self._last, layer))
            if higher < self._lowest - DROP_MARGIN:
                self._lowest = 0
            self._lowest = self.value = max(self._lowest, lower)
        self._last = layer
        self._last_time = now
