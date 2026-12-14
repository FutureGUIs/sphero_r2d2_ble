"""RGB LED light regression tests with fake HA dependencies; no hardware needed.

Run with: python -m unittest discover -s tests -v
"""

import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch


COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "sphero_r2d2_ble"
PACKAGE = "_r2d2_light_tests"


def module(name, **attributes):
    result = ModuleType(name)
    result.__dict__.update(attributes)
    return result


class FakeEntity:
    def __init__(self, runtime_data, key):
        self.coordinator = runtime_data.coordinator
        self.api = runtime_data.api

    async def _async_command(self, action, *args):
        await action(*args)


class FakeCoordinator:
    def __init__(self):
        self.data = {}
        self.async_request_refresh = AsyncMock()

    def async_update_local_state(self, **changes):
        self.data = {**self.data, **changes}


class LedLightTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        dependencies = {
            PACKAGE: module(PACKAGE, __path__=[str(COMPONENT)]),
            f"{PACKAGE}.entity": module(f"{PACKAGE}.entity", R2D2Entity=FakeEntity),
            f"{PACKAGE}.models": module(f"{PACKAGE}.models", RuntimeData=object),
            "homeassistant": module("homeassistant"),
            "homeassistant.components": module("homeassistant.components"),
            "homeassistant.components.light": module(
                "homeassistant.components.light",
                ATTR_BRIGHTNESS="brightness",
                ATTR_RGB_COLOR="rgb_color",
                ColorMode=SimpleNamespace(RGB="rgb", BRIGHTNESS="brightness"),
                LightEntity=object,
            ),
            "homeassistant.config_entries": module("homeassistant.config_entries", ConfigEntry=object),
            "homeassistant.core": module("homeassistant.core", HomeAssistant=object),
            "homeassistant.helpers": module("homeassistant.helpers"),
            "homeassistant.helpers.entity_platform": module(
                "homeassistant.helpers.entity_platform", AddEntitiesCallback=object,
            ),
        }
        modules_patch = patch.dict(sys.modules, dependencies)
        modules_patch.start()
        self.addCleanup(modules_patch.stop)
        name = f"{PACKAGE}.light"
        spec = importlib.util.spec_from_file_location(name, COMPONENT / "light.py")
        self.light = importlib.util.module_from_spec(spec)
        sys.modules[name] = self.light
        spec.loader.exec_module(self.light)

        self.coordinator = FakeCoordinator()
        self.sent = []

        async def setter(rgb):
            self.sent.append(rgb)

        runtime = SimpleNamespace(
            coordinator=self.coordinator, api=SimpleNamespace(address="AA:BB"),
        )
        self.entity = self.light.R2D2LedLight(
            runtime, key="front_led", data_key="front_led", setter=setter,
        )

    async def test_turn_on_without_colour_defaults_to_white(self):
        await self.entity.async_turn_on()
        self.assertEqual(self.sent, [(255, 255, 255)])
        self.assertTrue(self.entity.is_on)
        self.assertEqual(self.entity.rgb_color, (255, 255, 255))
        self.assertEqual(self.entity.brightness, 255)

    async def test_brightness_scales_output_and_is_reported_separately(self):
        await self.entity.async_turn_on(rgb_color=(255, 0, 0), brightness=128)
        self.assertEqual(self.sent[-1], (128, 0, 0))
        self.assertEqual(self.entity.rgb_color, (255, 0, 0))
        self.assertEqual(self.entity.brightness, 128)

    async def test_hue_does_not_drift_after_dimming(self):
        await self.entity.async_turn_on(rgb_color=(255, 128, 0))
        await self.entity.async_turn_on(brightness=3)
        self.assertEqual(self.entity.rgb_color, (255, 128, 0))
        await self.entity.async_turn_on(brightness=255)
        self.assertEqual(self.sent[-1], (255, 128, 0))

    async def test_colour_change_keeps_brightness(self):
        await self.entity.async_turn_on(rgb_color=(255, 0, 0), brightness=64)
        await self.entity.async_turn_on(rgb_color=(0, 0, 255))
        self.assertEqual(self.sent[-1], (0, 0, 64))

    async def test_lowest_brightness_stays_visible(self):
        await self.entity.async_turn_on(rgb_color=(255, 100, 40), brightness=1)
        self.assertEqual(self.sent[-1], (1, 0, 0))
        self.assertTrue(self.entity.is_on)
        self.assertEqual(self.entity.rgb_color, (255, 100, 40))

    async def test_dim_colour_is_normalized_to_full_brightness_hue(self):
        await self.entity.async_turn_on(rgb_color=(100, 50, 0), brightness=255)
        self.assertEqual(self.sent[-1], (255, 128, 0))
        self.assertEqual(self.entity.rgb_color, (255, 128, 0))

    async def test_black_turns_off(self):
        await self.entity.async_turn_on(rgb_color=(255, 0, 0))
        await self.entity.async_turn_on(rgb_color=(0, 0, 0))
        self.assertEqual(self.sent[-1], (0, 0, 0))
        self.assertFalse(self.entity.is_on)
        self.assertIsNone(self.entity.brightness)

    async def test_off_then_on_restores_last_colour_and_brightness_defaults_full(self):
        await self.entity.async_turn_on(rgb_color=(0, 255, 0), brightness=50)
        await self.entity.async_turn_off()
        self.assertFalse(self.entity.is_on)
        self.assertEqual(self.entity.rgb_color, (0, 255, 0))
        await self.entity.async_turn_on()
        self.assertEqual(self.sent[-1], (0, 255, 0))

    async def test_unexpected_output_is_reported_as_normalized_hue(self):
        self.coordinator.data = {"front_led": (10, 20, 40)}
        self.assertEqual(self.entity.rgb_color, (64, 128, 255))
        self.assertEqual(self.entity.brightness, 40)


if __name__ == "__main__":
    unittest.main()
