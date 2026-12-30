"""Tests for the Flashforge services."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.flashforge.const import DOMAIN

from . import init_integration
from .const_response import STATUS_PRINTING, STATUS_READY

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "message"),
    [
        ("BUILDING_FROM_SD", "its last status was BUILDING_FROM_SD"),
        ("PAUSED", "its last status was PAUSED"),
        ("", "its last status was unknown"),
        (
            "BUILDING_COMPLETED",
            "its last status was BUILDING_COMPLETED. Clear the bed, confirm the "
            "finished print on the printer and wait for the next update",
        ),
    ],
)
async def test_print_file_needs_ready(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    status: str,
    message: str,
) -> None:
    """Test a print isn't started unless the printer is READY, and why."""
    mock_printer_network.sendStatusRequest.side_effect = None
    mock_printer_network.sendStatusRequest.return_value = STATUS_PRINTING.replace(
        "BUILDING_FROM_SD", status
    )
    await init_integration(hass)

    with pytest.raises(HomeAssistantError, match=f"{message}$"):
        await hass.services.async_call(
            DOMAIN, "print_file", {"file_name": "test.gx"}, blocking=True
        )
    mock_printer_network.sendPrintRequest.assert_not_called()


@pytest.mark.asyncio
async def test_print_file_when_ready(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test a print is started when the printer is READY."""
    mock_printer_network.sendStatusRequest.side_effect = None
    mock_printer_network.sendStatusRequest.return_value = STATUS_READY
    await init_integration(hass)

    await hass.services.async_call(
        DOMAIN, "print_file", {"file_name": "test.gx"}, blocking=True
    )
    mock_printer_network.sendPrintRequest.assert_awaited_once_with(file="test.gx")
