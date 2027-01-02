"""The Flashforge integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import voluptuous as vol
from ffpp.Printer import Printer
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .commands import printer_errors
from .const import DOMAIN
from .data_update_coordinator import FlashForgeDataUpdateCoordinator, scan_interval

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

PLATFORMS = [
    Platform.SENSOR,
    Platform.CAMERA,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.LIGHT,
]

_LOGGER = logging.getLogger(__name__)

PRINT_FILE_SCHEMA = vol.Schema(
    {
        # The name becomes part of a printer command and a line break ends it.
        vol.Required("file_name"): vol.All(
            cv.string,
            vol.Match(
                r"[^\x00-\x1f\x7f]+\Z",
                msg="needs a file name without line breaks or control characters",
            ),
        )
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:  # noqa: PLR0915
    """Set up Flashforge from a config entry."""
    printer = Printer(entry.data[CONF_IP_ADDRESS], port=entry.data[CONF_PORT])
    _LOGGER.debug("FlashForge printer setup")
    coordinator = FlashForgeDataUpdateCoordinator(hass, printer, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except (TimeoutError, ConnectionError) as err:
        _LOGGER.debug("Printer not responding: %s", err)
        raise ConfigEntryNotReady(err) from err
    # Save the coordinator object to be able to access it later on.
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(async_update_options))

    async def pause(_: ServiceCall) -> None:
        """Handle the service call."""
        _LOGGER.debug("Pause")
        async with printer_errors():
            await printer.connect()
            pr = await printer.network.sendPauseRequest()
        _LOGGER.debug("pauseRequest: %s", pr)

    async def continue_print(_: ServiceCall) -> None:
        """Handle the service call."""
        _LOGGER.debug("Continue")
        async with printer_errors():
            await printer.connect()
            pr = await printer.network.sendContinueRequest()
        _LOGGER.debug("ContinueRequest: %s", pr)

    async def abort(_: ServiceCall) -> None:
        """Handle the service call."""
        _LOGGER.debug("Abort")
        async with printer_errors():
            await printer.connect()
            pr = await printer.network.sendAbortRequest()
        _LOGGER.debug("AbortRequest: %s", pr)

    async def get_file_names(_: ServiceCall) -> ServiceResponse:
        """Handle the service call."""
        _LOGGER.debug("Get file names")
        async with printer_errors():
            await printer.connect()
            files_list = await printer.network.sendGetFileNames()
        _LOGGER.debug("FileNames: %s", files_list)
        if not files_list:
            return {"files": []}

        files_list = [f.removeprefix("/data/") for f in files_list]
        return {"files": files_list}

    async def print_file(call: ServiceCall) -> None:
        """Handle the service call."""
        _LOGGER.debug("print_file")
        filename = call.data["file_name"]
        async with printer_errors():
            await printer.connect()
        if printer.machine_status != "READY":
            msg = "printer status is not READY"
            raise HomeAssistantError(msg)
        async with printer_errors():
            pr = await printer.network.sendPrintRequest(file=filename)
        _LOGGER.debug("print_file: %s", pr)

    hass.services.async_register(DOMAIN, "pause", pause)
    hass.services.async_register(DOMAIN, "continue_print", continue_print)
    hass.services.async_register(DOMAIN, "abort", abort)
    hass.services.async_register(
        DOMAIN, "print_file", print_file, schema=PRINT_FILE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        "get_file_names",
        get_file_names,
        supports_response=SupportsResponse.ONLY,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    await coordinator.async_request_refresh()
    return True


async def async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply changed options, no reload needed."""
    coordinator: FlashForgeDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    coordinator.update_interval = scan_interval(entry)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok
