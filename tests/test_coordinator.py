"""Tests for the Flashforge data update coordinator."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from custom_components.flashforge.const import DOMAIN

from . import init_integration
from .const_response import STATUS_PRINTING, STATUS_READY

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.update_coordinator import DataUpdateCoordinator


@pytest.mark.asyncio
async def test_one_connection_per_update(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test that everything is read in one connection, closed afterwards."""
    mock_printer_network.sendStatusRequest.side_effect = None
    mock_printer_network.sendStatusRequest.return_value = STATUS_READY
    mock_printer_network.sendGetFileNames.return_value = ["/data/box.gx"]
    entry = await init_integration(hass)
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    mock_printer_network.reset_mock()

    # Idle: status, temperatures, progress and files, then it's closed.
    await coordinator.async_refresh()
    for request in (
        mock_printer_network.sendStatusRequest,
        mock_printer_network.sendTempRequest,
        mock_printer_network.sendProgressRequest,
        mock_printer_network.sendGetFileNames,
    ):
        request.assert_called_once_with(disconnect=False)
    mock_printer_network.disconnect.assert_called_once()
    assert coordinator.data["files"] == ["box.gx"]

    # Printing: no file list, files can't be added. The list is kept.
    mock_printer_network.reset_mock()
    mock_printer_network.sendStatusRequest.return_value = STATUS_PRINTING
    await coordinator.async_refresh()
    mock_printer_network.sendGetFileNames.assert_not_called()
    mock_printer_network.disconnect.assert_called_once()
    assert coordinator.data["files"] == ["box.gx"]
