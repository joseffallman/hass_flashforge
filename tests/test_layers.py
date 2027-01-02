"""Tests for the current layer."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from custom_components.flashforge.const import DOMAIN
from custom_components.flashforge.layers import LayerFilter

from . import init_integration
from .const_response import PROGRESS_PRINTING, STATUS_PRINTING

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

PRINTING = "BUILDING_FROM_SD"
COMPLETED = "BUILDING_COMPLETED"

# Current layer recorded by Home Assistant on an Adventurer 5M (firmware
# 5.2.0). Home Assistant only records changes, so repeated readings are missing.
# fmt: off
PRINT_105_LAYERS = [
    0, 26, 3, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20,
    21, 24, 21, 23, 24, 25, 26, 28, 29, 30, 31, 33, 34, 35, 36, 37, 38, 39,
    40, 41, 42, 44, 45, 46, 47, 49, 50, 51, 52, 54, 55, 56, 57, 59, 60, 61,
    62, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80,
    81, 82, 83, 84, 86, 87, 88, 89, 91, 92, 93, 94, 96, 99, 103, 105,
]
PRINT_108_LAYERS = [
    0, 3, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 18, 16, 17, 18, 19, 20,
    21, 23, 24, 25, 26, 28, 29, 30, 31, 33, 34, 35, 36, 37, 38, 39, 40, 41,
    42, 44, 45, 46, 49, 50, 49, 50, 51, 52, 54, 55, 56, 57, 61, 60, 61, 64,
    62, 64, 65, 66, 67, 68, 69, 70, 73, 74, 72, 73, 74, 75, 76, 79, 77, 78,
    79, 80, 81, 82, 83, 84, 86, 87, 88, 89, 93, 91, 92, 93, 94, 96, 97, 98,
    99, 102, 104, 107, 108,
]
# fmt: on


def feed(*readings: tuple[str, int | None], interval: int = 60) -> list[int | None]:
    """Feed (status, layer) readings, return the layer shown after each one."""
    layer_filter = LayerFilter()
    shown = []
    for i, (status, layer) in enumerate(readings):
        layer_filter.update(status, layer, now=i * interval)
        shown.append(layer_filter.value)
    return shown


def printing(*layers: int | None) -> list[tuple[str, int | None]]:
    """Return readings while printing."""
    return [(PRINTING, layer) for layer in layers]


@pytest.mark.parametrize("layers", [PRINT_105_LAYERS, PRINT_108_LAYERS])
def test_recorded_prints(layers: list[int]) -> None:
    """Test the layer never goes back and is at most one layer too high."""
    shown = feed(*printing(*layers))

    assert shown == sorted(shown)
    for i, value in enumerate(shown):
        assert value <= min(layers[i:]) + 1


@pytest.mark.parametrize(
    ("layers", "expected"),
    [
        # One reading too high.
        ([17, 18, 21, 19, 20], [17, 17, 18, 19, 19]),
        # Too high before the first layer.
        ([0, 26, 3, 2, 3], [0, 0, 3, 3, 3]),
        # Too high in the first reading that is seen.
        ([26, 3, 2, 3, 4], [26, 3, 3, 3, 3]),
        ([21, 19, 20, 21, 22], [21, 19, 19, 20, 21]),
        # Too high twice in a row: corrected by two readings that are lower.
        ([0, 26, 26, 2, 2, 3], [0, 0, 26, 26, 2, 2]),
        # Two layers lower is followed, one layer isn't.
        ([10, 12, 12, 10, 10], [10, 10, 12, 12, 10]),
        ([10, 12, 12, 11, 11], [10, 10, 12, 12, 12]),
        # A single reading of 0, or none at all.
        ([50, 51, 0, 52, 53], [50, 50, 50, 50, 52]),
        ([None, 5, None, 6, 7], [None, 5, 5, 6, 6]),
        # The next print is noticed even if nothing was read in between.
        ([106, 107, 0, 3, 4], [106, 106, 106, 0, 3]),
    ],
)
def test_layer_while_printing(
    layers: list[int | None], expected: list[int | None]
) -> None:
    """Test the layer that is shown while printing."""
    assert feed(*printing(*layers)) == expected


@pytest.mark.parametrize("status", ["READY", "PAUSED", COMPLETED, "OTHER", None])
def test_not_smoothed_outside_a_print(status: str | None) -> None:
    """Test the layer is shown as reported when the printer isn't printing."""
    readings = [(status, layer) for layer in (3, 30, 4, 108, 0, None)]

    assert feed(*printing(0, 40, 41), *readings)[3:] == [3, 30, 4, 108, 0, None]


@pytest.mark.parametrize("status", ["READY", "PAUSED", COMPLETED])
def test_starts_over(status: str) -> None:
    """Test nothing is left from before when printing starts or goes on."""
    shown = feed(*printing(106, 107), (status, 108), *printing(3, 4, 5))

    assert shown == [106, 106, 108, 3, 3, 4]


def test_starts_over_at_layer_0() -> None:
    """Test the last print isn't seen when only its first layers were printed."""
    shown = feed(*printing(4, 5), ("READY", 5), *printing(0, 4))

    assert shown == [4, 4, 5, 0, 0]


@pytest.mark.parametrize(
    ("interval", "expected"),
    [(100, [17, 17, 18, 19]), (110, [17, 18, 21, 19])],
)
def test_not_smoothed_with_a_long_interval(interval: int, expected: list[int]) -> None:
    """Test the layer is shown as reported when it's rarely updated."""
    assert feed(*printing(17, 18, 21, 19), interval=interval) == expected


def test_starts_over_after_an_outage() -> None:
    """Test a reading from before an outage isn't used anymore."""
    layer_filter = LayerFilter()
    shown = []
    for now, layer in ((0, 49), (60, 50), (600, 90), (660, 93), (720, 91)):
        layer_filter.update(PRINTING, layer, now)
        shown.append(layer_filter.value)

    assert shown == [49, 49, 90, 90, 91]


@pytest.mark.asyncio
@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("max_age", "expected"),
    [(105, ["0", "0", "18", "19"]), (0, ["0", "18", "21", "19"])],
)
async def test_sensor(
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    max_age: int,
    expected: list[str],
) -> None:
    """Test a jump doesn't reach the sensor, unless the last reading is too old."""
    monkeypatch.setattr("custom_components.flashforge.layers.MAX_READING_AGE", max_age)
    entry = await init_integration(hass)
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    mock_printer_network.sendStatusRequest.side_effect = None
    mock_printer_network.sendStatusRequest.return_value = STATUS_PRINTING
    mock_printer_network.sendProgressRequest.side_effect = None

    shown = []
    # The first two make sure the layer from the setup is gone.
    for layer in (0, 0, 18, 21, 19):
        mock_printer_network.sendProgressRequest.return_value = (
            PROGRESS_PRINTING.replace("44/419", f"{layer}/419")
        )
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        shown.append(hass.states.get("sensor.adventurer4_print_layer").state)

    assert shown[1:] == expected
