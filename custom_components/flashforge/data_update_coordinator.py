"""DataUpdateCoordinator for flashforge integration."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from ffpp.Printer import ConnectionStatus, Printer
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_FAILED_UPDATES,
    MISSED_UPDATE_INTERVAL,
    STATUS_PAUSED,
    STATUS_PRINTING,
    UPDATE_TIMEOUT,
)
from .estimator import PrintTimeEstimator

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# Files can't be added while printing, so the file list isn't read then.
PRINTING_STATUSES = (STATUS_PRINTING, STATUS_PAUSED)


def scan_interval(config_entry: ConfigEntry) -> timedelta:
    """Return the polling interval set in the options."""
    seconds = config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    return timedelta(seconds=seconds)


def error_message(err: Exception) -> str:
    """Return a readable message, timeouts often don't have any text."""
    return str(err) or "No answer from the printer"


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
        self._may_miss_update = False
        self._files: list[str] = []
        self.estimator = PrintTimeEstimator()
        self.job_remaining: int | None = None
        self.job_end: datetime | None = None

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
            if (
                isinstance(err, ConnectionError)
                and self.failedupdates < MAX_FAILED_UPDATES
            ):
                # The connection was lost, a new one often works right away.
                return await self.async_update_data()
            self.failedupdates = 0
            return self._missed_update(err)

        self.failedupdates = 0
        self._may_miss_update = True
        self.update_interval = scan_interval(self.config_entry)
        self._update_job_estimate()

        return {"status": self.printer.machine_status, "files": self._files}

    def _missed_update(self, err: Exception) -> dict[str, list[str] | str | None]:
        """Keep the last values once, fail when the next update is missed too."""
        if not self._may_miss_update:
            self.update_interval = scan_interval(self.config_entry)
            raise UpdateFailed(error_message(err)) from err
        _LOGGER.debug("Missed an update, keep the values: %s", error_message(err))
        self._may_miss_update = False
        self.update_interval = timedelta(seconds=MISSED_UPDATE_INTERVAL)
        return self.data

    def _update_job_estimate(self) -> None:
        self.estimator.update(
            status=self.printer.machine_status,
            progress=self.printer.print_percent,
            now=time.monotonic(),
        )
        remaining = self.estimator.remaining
        _LOGGER.debug(
            "Job estimate: status=%r progress=%r remaining=%r",
            self.printer.machine_status,
            self.printer.print_percent,
            remaining,
        )
        if remaining is None:
            self.job_remaining = None
            self.job_end = None
            return
        self.job_remaining = round(remaining / 60)
        end = dt_util.utcnow() + timedelta(seconds=remaining)
        self.job_end = end.replace(second=0, microsecond=0)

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
