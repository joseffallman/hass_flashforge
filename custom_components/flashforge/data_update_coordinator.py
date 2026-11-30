"""DataUpdateCoordinator for flashforge integration."""

import asyncio
import logging
from datetime import timedelta

from ffpp.Printer import ConnectionStatus, Printer
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_FAILED_UPDATES,
    STATUS_PAUSED,
    STATUS_PRINTING,
    UPDATE_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)

# Files can't be added while printing, so the file list isn't read then.
PRINTING_STATUSES = (STATUS_PRINTING, STATUS_PAUSED)


def scan_interval(config_entry: ConfigEntry) -> timedelta:
    """Return the polling interval set in the options."""
    seconds = config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    return timedelta(seconds=seconds)


class FlashForgeDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching FlashForgeprinter data."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, printer: Printer, config_entry: ConfigEntry
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DEFAULT_NAME}-{config_entry.entry_id}",
            update_interval=scan_interval(config_entry),
            update_method=self.async_update_data,
        )
        self.config_entry = config_entry
        self.printer = printer
        self._printer_offline = False
        self.data = {
            "status": None,
        }
        self.failedupdates = 0
        self._files: list[str] = []

    async def async_update_data(self) -> dict[str, list[str] | str | None]:
        """Update data via API."""
        try:
            async with asyncio.timeout(UPDATE_TIMEOUT):
                # The printer firmware stops accepting connections after too
                # many connections and requests, so everything is read in one
                # connection. It's closed afterwards, the printer accepts only
                # one connection and FlashPrint must be able to connect.
                await self.printer.update(disconnect=False)
                if self.printer.machine_status not in PRINTING_STATUSES:
                    files = await self.printer.network.sendGetFileNames(
                        disconnect=False
                    )
                    self._files = [f.removeprefix("/data/") for f in files or []]
                await self.printer.network.disconnect()
        except (TimeoutError, ConnectionError) as err:
            self.failedupdates += 1
            if self.failedupdates >= MAX_FAILED_UPDATES:
                self.failedupdates = 0
                raise UpdateFailed(err) from err
            return await self.async_update_data()

        self.failedupdates = 0

        return {"status": self.printer.machine_status, "files": self._files}

    async def async_config_entry_first_refresh(self) -> None:
        """Connect to printer and update with machine info."""
        self.printer.connected = ConnectionStatus.DISCONNECTED
        await self.printer.connect()

        return await super().async_config_entry_first_refresh()

    @property
    def device_info(self) -> DeviceInfo:
        """Device info."""
        unique_id = self.config_entry.unique_id or ""
        model = self.printer.machine_type
        name = self.printer.machine_name or self.config_entry.title
        firmware = self.printer.firmware
        sn = self.printer.serial
        mac = self.printer.mac_address

        return DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            manufacturer="FlashForge",
            model=model,
            name=name,
            sw_version=firmware,
            serial_number=sn,
            hw_version=mac,
        )
