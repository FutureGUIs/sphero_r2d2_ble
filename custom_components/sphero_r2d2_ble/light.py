"""Light platform for Sphero R2-D2 BLE."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import R2D2Entity
from .models import RuntimeData

RGB = tuple[int, int, int]
WHITE: RGB = (255, 255, 255)


def _normalize(rgb: RGB) -> RGB:
    """Scale a colour so its brightest channel is 255 (black becomes white)."""
    peak = max(rgb)
    if not peak:
        return WHITE
    r, g, b = (round(c * 255 / peak) for c in rgb)
    return (r, g, b)


def _scale(hue: RGB, brightness: int) -> RGB:
    """Dim a hue so its brightest channel equals ``brightness`` (0-255).

    Scaling against the peak channel keeps any non-zero brightness visible:
    the peak channel is never rounded down to 0.
    """
    brightness = max(0, min(255, int(brightness)))
    peak = max(hue)
    if not peak or not brightness:
        return (0, 0, 0)
    r, g, b = (round(c * brightness / peak) for c in hue)
    return (r, g, b)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime: RuntimeData = entry.runtime_data
    async_add_entities(
        [
            R2D2LedLight(
                runtime,
                name="Front LED",
                key="front_led",
                data_key="front_led",
                setter=runtime.api.async_set_front_led,
            ),
            R2D2LedLight(
                runtime,
                name="Back LED",
                key="back_led",
                data_key="back_led",
                setter=runtime.api.async_set_back_led,
            ),
            R2D2MonoLight(
                runtime,
                name="Logic Displays",
                key="logic_displays",
                data_key="logic_displays",
                setter=runtime.api.async_set_logic_displays,
            ),
            R2D2MonoLight(
                runtime,
                name="Holo Projector",
                key="holo_projector",
                data_key="holo_projector",
                setter=runtime.api.async_set_holo_projector,
            ),
        ]
    )


class R2D2LedLight(R2D2Entity, LightEntity):
    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB

    def __init__(
        self,
        runtime_data: RuntimeData,
        *,
        name: str,
        key: str,
        data_key: str,
        setter: Callable[[tuple[int, int, int]], Awaitable[None]],
    ) -> None:
        super().__init__(runtime_data)
        self._attr_name = name
        self._attr_unique_id = f"{self.api.address}_{key}"
        self._data_key = data_key
        self._setter = setter
        # Full-brightness hue chosen in Home Assistant; white until one is set.
        self._hue: RGB = WHITE

    @property
    def _output(self) -> RGB:
        """Colour actually sent to the droid (hue already scaled by brightness)."""
        r, g, b = self.coordinator.data.get(self._data_key) or (0, 0, 0)
        return (int(r), int(g), int(b))

    @property
    def brightness(self) -> int | None:
        output = self._output
        return max(output) if any(output) else None

    @property
    def rgb_color(self) -> RGB:
        """Full-brightness hue, as Home Assistant expects alongside brightness."""
        output = self._output
        if not any(output) or _scale(self._hue, max(output)) == output:
            # Report the chosen hue rather than re-deriving it from the rounded
            # output, which drifts at low brightness.
            return self._hue
        return _normalize(output)

    @property
    def is_on(self) -> bool:
        return any(self._output)

    async def async_turn_on(self, **kwargs: Any) -> None:
        if ATTR_RGB_COLOR in kwargs:
            r, g, b = (int(c) for c in kwargs[ATTR_RGB_COLOR])
            if not any((r, g, b)):
                await self.async_turn_off()
                return
            self._hue = _normalize((r, g, b))
        else:
            self._hue = self.rgb_color
        brightness = int(kwargs.get(ATTR_BRIGHTNESS, self.brightness or 255))
        color = _scale(self._hue, brightness)
        await self._setter(color)
        self.coordinator.async_update_local_state(
            **{
                self._data_key: color,
                "asleep": False,
                "connected": True,
            }
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._setter((0, 0, 0))
        self.coordinator.async_update_local_state(
            **{
                self._data_key: (0, 0, 0),
                "asleep": False,
                "connected": True,
            }
        )
        await self.coordinator.async_request_refresh()


class R2D2MonoLight(R2D2Entity, LightEntity):
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS

    def __init__(
        self,
        runtime_data: RuntimeData,
        *,
        name: str,
        key: str,
        data_key: str,
        setter: Callable[[int], Awaitable[None]],
    ) -> None:
        super().__init__(runtime_data)
        self._attr_name = name
        self._attr_unique_id = f"{self.api.address}_{key}"
        self._data_key = data_key
        self._setter = setter

    @property
    def brightness(self) -> int:
        return int(self.coordinator.data.get(self._data_key) or 0)

    @property
    def is_on(self) -> bool:
        return self.brightness > 0

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = int(kwargs.get(ATTR_BRIGHTNESS, self.brightness or 255))
        await self._setter(brightness)
        self.coordinator.async_update_local_state(
            **{
                self._data_key: brightness,
                "asleep": False,
                "connected": True,
            }
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._setter(0)
        self.coordinator.async_update_local_state(
            **{
                self._data_key: 0,
                "asleep": False,
                "connected": True,
            }
        )
        await self.coordinator.async_request_refresh()
