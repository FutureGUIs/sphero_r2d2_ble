"""Buttons for Sphero R2-D2 BLE."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import R2D2Entity
from .models import RuntimeData


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime: RuntimeData = entry.runtime_data
    async_add_entities(
        [
            R2D2ActionButton(
                runtime,
                "wake",
                runtime.api.async_wake,
                {"asleep": False, "connected": True},
            ),
            R2D2ActionButton(
                runtime,
                "sleep",
                runtime.api.async_sleep,
                {"asleep": True},
            ),
            R2D2PlayAnimationButton(runtime),
            R2D2ActionButton(runtime, "stop_driving", runtime.api.async_stop_driving),
        ]
    )


class R2D2ActionButton(R2D2Entity, ButtonEntity):
    def __init__(
        self,
        runtime_data: RuntimeData,
        key: str,
        action: Callable[[], Awaitable[None]],
        state_changes: dict[str, object] | None = None,
    ) -> None:
        super().__init__(runtime_data, key)
        self._action = action
        self._state_changes = state_changes or {}

    async def async_press(self) -> None:
        await self._async_command(self._action)
        if self._state_changes:
            self.coordinator.async_update_local_state(**self._state_changes)
        await self.coordinator.async_request_refresh()


class R2D2PlayAnimationButton(R2D2Entity, ButtonEntity):
    def __init__(self, runtime_data: RuntimeData) -> None:
        super().__init__(runtime_data, "play_animation")

    async def async_press(self) -> None:
        await self._async_command(
            self.api.async_play_animation, self.runtime_data.selected_animation
        )
        self.coordinator.async_update_local_state(asleep=False, connected=True)
        await self.coordinator.async_request_refresh()
