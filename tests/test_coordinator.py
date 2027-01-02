"""Tests for the Flashforge data update coordinator."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_SCAN_INTERVAL, STATE_UNAVAILABLE
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.flashforge.const import DOMAIN, MAX_FAILED_UPDATES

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


@pytest.mark.asyncio
@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("error", "message"),
    [
        # Like ffpp raises it when connecting takes too long.
        (TimeoutError(TimeoutError()), "No answer from the printer"),
        (ConnectionError("Connection closed by printer"), "Connection closed"),
    ],
)
async def test_failed_update_has_a_message(
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    error: Exception,
    message: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test the log says why an update failed, also for errors without text."""
    entry = await init_integration(hass)
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    mock_printer_network.sendStatusRequest.side_effect = error
    # The first missed update is ignored.
    await coordinator.async_refresh()
    await coordinator.async_refresh()

    assert not coordinator.last_update_success
    assert message in str(coordinator.last_exception)
    assert f"data: {message}" in caplog.text


@pytest.mark.asyncio
async def test_failed_setup_has_a_message(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test the integration page says why the setup is retried."""
    mock_printer_network.connect.side_effect = TimeoutError(TimeoutError())

    entry = await init_integration(hass)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason == "No answer from the printer"


@pytest.mark.asyncio
async def test_failed_first_update_has_a_message(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test the reason is also shown when the printer stops after connecting."""
    error = TimeoutError(TimeoutError())
    mock_printer_network.sendStatusRequest.side_effect = [STATUS_READY, error]

    entry = await init_integration(hass)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason == "No answer from the printer"


@pytest.mark.asyncio
@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("error", "attempts"),
    [
        # A lost connection is worth another try, waiting again isn't.
        (ConnectionError("Connection closed by printer"), MAX_FAILED_UPDATES),
        (TimeoutError("No response from printer"), 1),
    ],
)
async def test_missed_updates(
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    error: Exception,
    attempts: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test one missed update is ignored, the sensors are unavailable after two."""
    entry = await init_integration(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_SCAN_INTERVAL: 600})
    await hass.async_block_till_done()
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    request = mock_printer_network.sendStatusRequest

    # Twice, the printer may miss an update again once it has answered.
    for _ in range(2):
        request.side_effect = None
        request.return_value = STATUS_PRINTING
        await coordinator.async_refresh()
        assert coordinator.update_interval == timedelta(seconds=600)

        caplog.clear()
        request.reset_mock()
        request.side_effect = error
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert request.call_count == attempts
        assert hass.states.get("sensor.adventurer4_status").state == "BUILDING_FROM_SD"
        assert "ERROR" not in caplog.text
        assert coordinator.update_interval == timedelta(seconds=30)

        # Missed again, now it's an error and back to the normal interval.
        for _ in range(2):
            await coordinator.async_refresh()
            await hass.async_block_till_done()
            state = hass.states.get("sensor.adventurer4_status").state
            assert state == STATE_UNAVAILABLE
            assert coordinator.update_interval == timedelta(seconds=600)
        assert request.call_count == 3 * attempts


@pytest.mark.asyncio
async def test_asked_again_soon(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test the printer really is asked again 30 seconds after a missed update."""
    entry = await init_integration(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_SCAN_INTERVAL: 600})
    await hass.async_block_till_done()
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    request = mock_printer_network.sendStatusRequest
    request.side_effect = TimeoutError()
    await coordinator.async_refresh()
    request.reset_mock()
    request.side_effect = None
    request.return_value = STATUS_PRINTING

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=25))
    await hass.async_block_till_done()
    request.assert_not_called()

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=32))
    await hass.async_block_till_done()
    request.assert_called_once()
    assert coordinator.last_update_success
    assert coordinator.update_interval == timedelta(seconds=600)


@pytest.mark.asyncio
async def test_lost_connection_is_not_a_missed_update(
    enable_custom_integrations: None,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
) -> None:
    """Test a lost connection is repaired within the same update."""
    entry = await init_integration(hass)
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    mock_printer_network.sendStatusRequest.side_effect = [
        ConnectionError("Connection closed by printer"),
        STATUS_READY,
    ]

    await coordinator.async_refresh()

    assert coordinator.data["status"] == "READY"
    assert coordinator.update_interval == timedelta(seconds=60)
