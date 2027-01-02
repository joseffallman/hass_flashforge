"""Tests for the commands that the actions, buttons and light send."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.flashforge.const import DOMAIN

from . import init_integration
from .const_response import STATUS_READY

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("enable_custom_integrations"),
]


async def _setup_ready(hass: HomeAssistant, network: MagicMock) -> None:
    """Set up a printer that is ready to print."""
    entry = await init_integration(hass)
    network.sendStatusRequest.side_effect = None
    network.sendStatusRequest.return_value = STATUS_READY
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()


def _entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"SNADVA1234567_{key}"
    )
    assert entity_id
    return entity_id


@pytest.mark.parametrize("error", [TimeoutError, ConnectionResetError])
@pytest.mark.parametrize(
    ("action", "request_name", "data"),
    [
        ("pause", "sendPauseRequest", {}),
        ("continue_print", "sendContinueRequest", {}),
        ("abort", "sendAbortRequest", {}),
        ("get_file_names", "sendGetFileNames", {}),
        ("print_file", "sendPrintRequest", {"file_name": "test.gcode"}),
    ],
)
async def test_action_without_answer(  # noqa: PLR0913
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    action: str,
    request_name: str,
    data: dict[str, str],
    error: type[Exception],
) -> None:
    """An action says that the printer didn't answer."""
    await _setup_ready(hass, mock_printer_network)
    getattr(mock_printer_network, request_name).side_effect = error

    with pytest.raises(HomeAssistantError, match=r"^No answer from the printer$"):
        await hass.services.async_call(
            DOMAIN,
            action,
            data,
            blocking=True,
            return_response=action == "get_file_names",
        )


@pytest.mark.parametrize("error", [TimeoutError, ConnectionResetError])
@pytest.mark.parametrize(
    ("platform", "key", "action", "request_name"),
    [
        ("button", "pause", "press", "sendPauseRequest"),
        ("button", "continue", "press", "sendContinueRequest"),
        ("button", "abort", "press", "sendAbortRequest"),
        ("light", "light", "turn_on", "sendSetLedState"),
        ("light", "light", "turn_off", "sendSetLedState"),
    ],
)
async def test_entity_without_answer(  # noqa: PLR0913
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    platform: str,
    key: str,
    action: str,
    request_name: str,
    error: type[Exception],
) -> None:
    """A button and the light say that the printer didn't answer."""
    await _setup_ready(hass, mock_printer_network)
    getattr(mock_printer_network, request_name).side_effect = error

    with pytest.raises(HomeAssistantError, match=r"^No answer from the printer$"):
        await hass.services.async_call(
            platform,
            action,
            {"entity_id": _entity_id(hass, platform, key)},
            blocking=True,
        )


async def test_action_gives_up_on_an_endless_answer(
    hass: HomeAssistant, mock_printer_network: MagicMock
) -> None:
    """An action doesn't wait forever for the printer."""
    await _setup_ready(hass, mock_printer_network)

    async def never_done(*_: object, **__: object) -> None:
        await asyncio.Event().wait()

    mock_printer_network.sendPauseRequest.side_effect = never_done
    with (
        patch("custom_components.flashforge.commands.UPDATE_TIMEOUT", 0.05),
        pytest.raises(HomeAssistantError, match=r"^No answer from the printer$"),
    ):
        await hass.services.async_call(DOMAIN, "pause", {}, blocking=True)


async def test_print_button_without_a_chosen_file(
    hass: HomeAssistant, mock_printer_network: MagicMock
) -> None:
    """The Print File button asks for a file instead of printing "unknown"."""
    await _setup_ready(hass, mock_printer_network)
    button = {"entity_id": _entity_id(hass, "button", "print_file")}

    with pytest.raises(HomeAssistantError, match="Choose a file"):
        await hass.services.async_call("button", "press", button, blocking=True)
    mock_printer_network.sendPrintRequest.assert_not_called()

    hass.states.async_set(_entity_id(hass, "select", "select"), "test.gcode")
    await hass.services.async_call("button", "press", button, blocking=True)
    mock_printer_network.sendPrintRequest.assert_awaited_once_with(file="test.gcode")

    mock_printer_network.sendPrintRequest.side_effect = TimeoutError
    with pytest.raises(HomeAssistantError, match=r"^No answer from the printer$"):
        await hass.services.async_call("button", "press", button, blocking=True)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"file_name": None},
        {"file_name": ""},
        {"file_name": "test.gcode\n"},
        {"file_name": "test.gcode\r\n~M104 S200"},
        {"file_name": "test\x00.gcode"},
        {"file_name": "test\x7f.gcode"},
    ],
)
async def test_print_file_refuses_a_bad_name(
    hass: HomeAssistant, mock_printer_network: MagicMock, data: dict[str, str | None]
) -> None:
    """A missing name or one that would end the command is not sent."""
    await _setup_ready(hass, mock_printer_network)

    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "print_file", data, blocking=True)
    mock_printer_network.sendPrintRequest.assert_not_called()


@pytest.mark.parametrize(
    "name", ["test.gcode", "Gear+Box (v3.0) ~final_PETG.gcode.3mf", "folder/Böx 1.gx"]
)
async def test_print_file_sends_the_name_unchanged(
    hass: HomeAssistant, mock_printer_network: MagicMock, name: str
) -> None:
    """Spaces, symbols and folders still work."""
    await _setup_ready(hass, mock_printer_network)

    await hass.services.async_call(
        DOMAIN, "print_file", {"file_name": name}, blocking=True
    )
    mock_printer_network.sendPrintRequest.assert_awaited_once_with(file=name)
