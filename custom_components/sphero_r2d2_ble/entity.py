"""Shared entity helpers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import R2D2Error
from .const import DOMAIN
from .coordinator import R2D2Coordinator
from .models import RuntimeData


class R2D2Entity(CoordinatorEntity[R2D2Coordinator]):
    """Base entity for the integration."""

    _attr_has_entity_name = True

    def __init__(self, runtime_data: RuntimeData, key: str) -> None:
        super().__init__(runtime_data.coordinator)
        self.runtime_data = runtime_data
        self.api = runtime_data.api
        self._attr_translation_key = key
        self._attr_unique_id = f"{self.api.address}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.api.address)},
            name=self.api.name,
            manufacturer="Sphero",
            model="Star Wars R2-D2",
            connections={(CONNECTION_BLUETOOTH, self.api.address)},
        )

    async def _async_command(
        self, action: Callable[..., Awaitable[None]], *args: Any
    ) -> None:
        """Run a droid command, reporting failures as Home Assistant errors."""
        try:
            await action(*args)
        except R2D2Error as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
