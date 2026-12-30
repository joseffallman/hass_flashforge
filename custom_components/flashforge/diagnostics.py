"""Diagnostics for the Flashforge integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.const import CONF_PORT, CONF_SCAN_INTERVAL

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .data_update_coordinator import FlashForgeDataUpdateCoordinator


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """
    Return diagnostics for a config entry.

    Serial number, IP and MAC address are left out, and names of the printer
    and files too as they can be personal. Only add values that are safe to
    share in a public issue.
    """
    entry_data = {
        "state": entry.state.value,
        "port": entry.data.get(CONF_PORT),
        "scan_interval": entry.options.get(CONF_SCAN_INTERVAL),
    }
    coordinator: FlashForgeDataUpdateCoordinator | None = hass.data.get(DOMAIN, {}).get(
        entry.entry_id
    )
    if coordinator is None:
        # The printer isn't set up, there is nothing else to show.
        return {"entry": entry_data}

    printer = coordinator.printer
    estimator = coordinator.estimator
    # Home Assistant keeps the last exception after the printer is back.
    error = None if coordinator.last_update_success else coordinator.last_exception
    if error is not None and error.__cause__ is not None:
        error = error.__cause__

    return {
        "entry": entry_data,
        "printer": {
            "machine_type": printer.machine_type,
            "firmware": printer.firmware,
            "extruder_count": printer.extruder_count,
            "machine_status": printer.machine_status,
            "move_mode": printer.move_mode,
            "status": printer.status,
            "print_percent": printer.print_percent,
            "print_layer": printer.print_layer,
            "job_layers": printer.job_layers,
            "printing_a_file": bool(printer.job_file),
            "extruders": [
                {"name": tool.name, "now": tool.now, "target": tool.target}
                for tool in printer.extruder_tools
            ],
            "beds": [
                {"name": tool.name, "now": tool.now, "target": tool.target}
                for tool in printer.bed_tools
            ],
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            # Only the type, the text can have the IP address.
            "last_error": type(error).__name__ if error is not None else None,
            "files_on_printer": len(coordinator.data.get("files") or []),
            "job_remaining": coordinator.job_remaining,
            "job_end": coordinator.job_end,
            "estimate_state": estimator.state,
            "observed_progress": estimator.observed_progress,
            "resets": estimator.resets,
            "last_reset": estimator.last_reset,
        },
    }
