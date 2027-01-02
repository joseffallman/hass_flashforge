"""Tests that the camera and the buttons follow the printer's availability."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er

from custom_components.flashforge.const import DOMAIN

from . import init_integration

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

MAX_MISSED_UPDATES = 5


@pytest.mark.asyncio
@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("stream_url", ["http://127.0.0.1:8080/?action=stream", None])
async def test_camera_and_buttons_follow_the_printer(
    hass: HomeAssistant, mock_printer_network: MagicMock, stream_url: str | None
) -> None:
    """They change together with the sensors, right after an update."""
    mock_printer_network.getCameraStream.return_value = stream_url
    entry = await init_integration(hass)
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        entity.entity_id
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if entity.domain in ("button", "camera")
    ]
    assert len(entities) == 5  # noqa: PLR2004

    def unavailable() -> list[str]:
        return [
            entity_id
            for entity_id in entities
            if hass.states.get(entity_id).state == STATE_UNAVAILABLE
        ]

    assert unavailable() == []

    answers = mock_printer_network.sendStatusRequest.side_effect
    mock_printer_network.sendStatusRequest.side_effect = TimeoutError
    for _ in range(MAX_MISSED_UPDATES):
        await coordinator.async_refresh()
        if not coordinator.last_update_success:
            break
        assert unavailable() == []
    assert not coordinator.last_update_success
    assert unavailable() == entities

    mock_printer_network.sendStatusRequest.side_effect = answers
    await coordinator.async_refresh()
    assert unavailable() == []
