"""Config flow for Flashforge."""

from typing import Any

import voluptuous as vol
from ffpp import Discovery
from ffpp.Printer import Printer
from homeassistant import config_entries
from homeassistant.components.network import async_get_source_ip
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import (
    CONF_SERIAL_NUMBER,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)


class FlashForgeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:  # noqa: ARG004
        """Return the options flow."""
        return FlashForgeOptionsFlow()

    ip_addr: str | None
    port: int
    serial: str
    machine_type: str
    printer: Printer

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Run when user trying to add component."""
        errors = {}
        self.port = 8899
        self.ip_addr = None

        if user_input is not None:
            if CONF_IP_ADDRESS not in user_input:
                # Try to discover printers on network and
                # then show the confirm form.
                return await self.async_step_auto()

            self.ip_addr = user_input[CONF_IP_ADDRESS]
            self.port = user_input[CONF_PORT]

            try:
                await self._get_printer_info(self.hass, user_input)

                return self._async_create_entry()
            except (TimeoutError, ConnectionError):
                errors[CONF_IP_ADDRESS] = "cannot_connect"

        return self._async_show_form(errors=errors)

    async def async_step_auto(self) -> ConfigFlowResult:
        """Try to discover ip of printer and return a confirm form."""
        ip = None
        port = 8899
        local_ip = await async_get_source_ip(self.hass)
        discovered_printers = await Discovery.getPrinters(
            self.hass.loop,
            limit=1,
            host_ip=local_ip,
        )
        # Get the first discovered printer ip
        for _, ip_addr in discovered_printers:
            ip = ip_addr
            break

        if ip is None:
            return self.async_abort(reason="no_devices_found")

        try:
            await self._get_printer_info(
                self.hass, {CONF_IP_ADDRESS: ip, CONF_PORT: port}
            )
        except (TimeoutError, ConnectionError):
            return self.async_abort(reason="no_devices_found")

        self._set_confirm_only()
        title = self.printer.machine_name or self.printer.serial or ""
        return self.async_show_form(
            step_id="auto_confirm",
            description_placeholders={
                "machine_name": title,
                "ip_addr": ip,
            },
        )

    async def async_step_auto_confirm(
        self, _: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """User confirmed to add device to Home Assistant."""
        return self._async_create_entry()

    @callback
    def _async_show_form(
        self,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        """Create and show the form for user."""
        data_schema = vol.Schema(
            {
                vol.Optional(
                    CONF_IP_ADDRESS,
                    description={"suggested_value": self.ip_addr},
                ): str,
                vol.Optional(CONF_PORT, default=self.port): cv.port,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors or {},
        )

    async def _get_printer_info(self, hass: HomeAssistant, user_input: dict) -> None:  # noqa: ARG002
        """Try to get info from given ip."""
        self.ip_addr = user_input[CONF_IP_ADDRESS]
        self.port = user_input[CONF_PORT]
        self.printer = Printer(self.ip_addr, self.port)

        await self.printer.connect()

        if self.printer.serial is not None:
            await self.async_set_unique_id(self.printer.serial)

        self._abort_if_unique_id_configured(
            updates={CONF_IP_ADDRESS: self.ip_addr, CONF_PORT: self.port}
        )

    @callback
    def _async_create_entry(self) -> ConfigFlowResult:
        """Create config entry."""
        title = self.printer.machine_name or self.printer.serial or ""
        return self.async_create_entry(
            title=title,
            data={
                CONF_IP_ADDRESS: self.ip_addr,
                CONF_PORT: self.port,
                CONF_SERIAL_NUMBER: self.printer.serial,
            },
        )


class FlashForgeOptionsFlow(OptionsFlow):
    """Options, the polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the options."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL])}
            )

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=10,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                }
            ),
        )
