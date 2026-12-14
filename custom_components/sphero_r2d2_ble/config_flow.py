"""Config flow for Sphero R2-D2 BLE."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS, CONF_NAME

from .bluetooth import async_discovered_droids, discovery_name
from .const import DEFAULT_NAME, DOMAIN

_MAC_RE = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")


class SpheroR2D2BleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Sphero R2-D2 BLE."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_address: str | None = None
        self._discovered_name: str | None = None

    async def _async_create(self, address: str, name: str) -> ConfigFlowResult:
        await self.async_set_unique_id(address, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=name, data={CONF_ADDRESS: address, CONF_NAME: name}
        )

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a droid found by Home Assistant Bluetooth discovery."""
        if not discovery_info.connectable:
            return self.async_abort(reason="not_supported")
        address = discovery_info.address.upper()
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        self._discovered_address = address
        self._discovered_name = discovery_name(discovery_info)
        self.context["title_placeholders"] = {"name": self._discovered_name}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user to confirm a discovered droid."""
        assert self._discovered_address is not None
        assert self._discovered_name is not None
        if user_input is not None:
            return await self._async_create(self._discovered_address, self._discovered_name)
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": self._discovered_name},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a discovered droid or enter an address manually."""
        errors: dict[str, str] = {}
        configured = self._async_current_ids(include_ignore=False)
        discovered = [
            droid for droid in async_discovered_droids(self.hass)
            if droid.address.upper() not in configured
        ]

        if user_input is not None:
            address = str(user_input[CONF_ADDRESS]).strip().upper().replace("-", ":")
            if _MAC_RE.match(address):
                chosen = next(
                    (droid for droid in discovered if droid.address.upper() == address), None
                )
                name = chosen.name if chosen else user_input.get(CONF_NAME) or DEFAULT_NAME
                return await self._async_create(address, name)
            errors[CONF_ADDRESS] = "invalid_address"

        if discovered:
            options = {
                droid.address.upper(): f"{droid.name} ({droid.address}, RSSI {droid.rssi})"
                for droid in discovered
            }
            schema = vol.Schema({vol.Required(CONF_ADDRESS): vol.In(options)})
        else:
            schema = vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): str,
                    vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
                }
            )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
