"""Tests for the Flashforge diagnostics."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
from homeassistant.helpers.json import ExtendedJSONEncoder

from custom_components.flashforge.const import DOMAIN
from custom_components.flashforge.diagnostics import (
    async_get_config_entry_diagnostics,
)

from . import init_integration
from .const_response import STATUS_READY

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant

# Serial number, name (also the title), IP address, MAC address and file names.
PRIVATE = (
    "SNADVA1234567",
    "Adventurer4",
    "127.0.0.1",
    "88:A9:A7",
    "RussianDoll",
    "secret_gift",
)


@pytest.mark.asyncio
async def test_diagnostics_while_printing(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test the diagnostics have the printer state but nothing private."""
    entry = await init_integration(hass)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    printer = diagnostics["printer"]
    assert printer["machine_type"] == "Flashforge Adventurer 4"
    assert printer["machine_status"] == "BUILDING_FROM_SD"
    assert printer["print_layer"] == "44"
    assert printer["printing_a_file"] is True
    assert [tool["name"] for tool in printer["extruders"]] == ["t0"]
    assert diagnostics["entry"] == {
        "state": "loaded",
        "port": 8899,
        "scan_interval": None,
    }
    assert diagnostics["coordinator"]["last_update_success"] is True
    assert diagnostics["coordinator"]["last_error"] is None
    dumped = json.dumps(diagnostics, cls=ExtendedJSONEncoder)
    for private in PRIVATE:
        assert private not in dumped


@pytest.mark.asyncio
async def test_diagnostics_count_files(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test files on the printer are counted, their names are left out."""
    mock_printer_network.sendStatusRequest.side_effect = None
    mock_printer_network.sendStatusRequest.return_value = STATUS_READY
    mock_printer_network.sendGetFileNames.return_value = ["/data/secret_gift.gx"]
    entry = await init_integration(hass)
    assert hass.data[DOMAIN][entry.entry_id].data["files"] == ["secret_gift.gx"]

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["coordinator"]["files_on_printer"] == 1
    dumped = json.dumps(diagnostics, cls=ExtendedJSONEncoder)
    for private in PRIVATE:
        assert private not in dumped


@pytest.mark.asyncio
async def test_diagnostics_after_a_failed_update(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test the type of the error is shown, without the address in its text."""
    entry = await init_integration(hass)
    mock_printer_network.sendStatusRequest.side_effect = ConnectionError(
        "Connect call failed ('127.0.0.1', 8899)"
    )
    for _ in range(2):
        await hass.data[DOMAIN][entry.entry_id].async_refresh()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["coordinator"]["last_update_success"] is False
    assert diagnostics["coordinator"]["last_error"] == "ConnectionError"
    dumped = json.dumps(diagnostics, cls=ExtendedJSONEncoder)
    for private in PRIVATE:
        assert private not in dumped

    # The printer answers again.
    mock_printer_network.sendStatusRequest.side_effect = None
    mock_printer_network.sendStatusRequest.return_value = STATUS_READY
    await hass.data[DOMAIN][entry.entry_id].async_refresh()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert diagnostics["coordinator"]["last_update_success"] is True
    assert diagnostics["coordinator"]["last_error"] is None


@pytest.mark.asyncio
async def test_diagnostics_when_not_set_up(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test there is something to download when the setup failed or was undone."""
    not_set_up = {"port": 8899, "scan_interval": None}
    mock_printer_network.connect.side_effect = TimeoutError()
    entry = await init_integration(hass)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics == {"entry": {"state": "setup_retry", **not_set_up}}

    mock_printer_network.connect.side_effect = None
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.config_entries.async_unload(entry.entry_id)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics == {"entry": {"state": "not_loaded", **not_set_up}}
