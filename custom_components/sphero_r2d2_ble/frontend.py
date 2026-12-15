"""Serve the route-drawing Lovelace card that ships with the integration."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CARD_FILENAME = "sphero-r2d2-route-card.js"
CARD_DIR = Path(__file__).parent / "www"
URL_BASE = f"/{DOMAIN}"
_DATA_KEY = f"{DOMAIN}_card_registered"


def _version() -> str:
    manifest = json.loads((Path(__file__).parent / "manifest.json").read_text())
    return manifest.get("version", "0")


async def async_register_card(hass: HomeAssistant) -> None:
    """Expose the card at /sphero_r2d2_ble/ and load it on every dashboard."""
    if getattr(hass, "http", None) is None or hass.data.get(_DATA_KEY):
        return
    version = await hass.async_add_executor_job(_version)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL_BASE, str(CARD_DIR), True)]
    )
    add_extra_js_url(hass, f"{URL_BASE}/{CARD_FILENAME}?v={version}")
    hass.data[_DATA_KEY] = True
    _LOGGER.debug("Registered route card at %s/%s", URL_BASE, CARD_FILENAME)
