"""The Sphero R2-D2 BLE integration."""

from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant.components import bluetooth as ha_bluetooth
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.typing import ConfigType

from .api import R2D2Api, R2D2Error
from .const import (
    ANIMATION_ID_MAX,
    ANIMATION_ID_MIN,
    ATTR_ANIMATION_ID,
    ATTR_DURATION,
    ATTR_FULL_SPEED_CM_S,
    ATTR_HEADING,
    ATTR_POINTS,
    ATTR_SPEED,
    ATTR_STANCE,
    CONF_ADDRESS,
    CONF_NAME,
    DEFAULT_DRIVE_SPEED,
    DEFAULT_FULL_SPEED_CM_S,
    DOMAIN,
    MAX_DRIVE_SECONDS,
    MAX_ROUTE_POINTS,
    PLATFORMS,
    SERVICE_DRIVE,
    SERVICE_DRIVE_PATH,
    SERVICE_PLAY_ANIMATION,
    SERVICE_SET_STANCE,
    SERVICE_STOP,
    STANCE_TO_VALUE,
)
from .coordinator import R2D2Coordinator
from .frontend import async_register_card
from .models import RuntimeData
from .route import plan_route

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ATTR_ENTITY_ID = "entity_id"
ATTR_DEVICE_ID = "device_id"

_TARGET_FIELDS = {
    vol.Optional(ATTR_ENTITY_ID): cv.entity_id,
    vol.Optional(ATTR_DEVICE_ID): cv.string,
}

PLAY_ANIMATION_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ANIMATION_ID): vol.All(
            vol.Coerce(int), vol.Range(min=ANIMATION_ID_MIN, max=ANIMATION_ID_MAX)
        ),
        **_TARGET_FIELDS,
    }
)

SET_STANCE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_STANCE): vol.In(list(STANCE_TO_VALUE)),
        **_TARGET_FIELDS,
    }
)

_SPEED = vol.All(vol.Coerce(int), vol.Range(min=1, max=255))

DRIVE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_HEADING): vol.All(vol.Coerce(int), vol.Range(min=0, max=359)),
        vol.Optional(ATTR_SPEED, default=DEFAULT_DRIVE_SPEED): _SPEED,
        vol.Required(ATTR_DURATION): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=MAX_DRIVE_SECONDS)
        ),
        **_TARGET_FIELDS,
    }
)

DRIVE_PATH_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_POINTS): vol.All(
            [vol.ExactSequence([vol.Coerce(float), vol.Coerce(float)])],
            vol.Length(min=2, max=MAX_ROUTE_POINTS),
        ),
        vol.Optional(ATTR_SPEED, default=DEFAULT_DRIVE_SPEED): _SPEED,
        vol.Optional(ATTR_FULL_SPEED_CM_S, default=DEFAULT_FULL_SPEED_CM_S): vol.All(
            vol.Coerce(float), vol.Range(min=5, max=1000)
        ),
        **_TARGET_FIELDS,
    }
)

STOP_SCHEMA = vol.Schema(_TARGET_FIELDS)

type R2D2ConfigEntry = ConfigEntry[RuntimeData]


def _loaded_runtime(hass: HomeAssistant, entry_id: str | None) -> RuntimeData | None:
    """Return runtime data for a loaded config entry of this integration."""
    if entry_id is None:
        return None
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry.runtime_data


def _resolve_runtime(hass: HomeAssistant, call: ServiceCall) -> RuntimeData:
    """Find the droid targeted by a service call."""
    if entity_id := call.data.get(ATTR_ENTITY_ID):
        registry_entry = er.async_get(hass).async_get(entity_id)
        if registry_entry is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="entity_not_found",
                translation_placeholders={"entity_id": entity_id},
            )
        runtime = _loaded_runtime(hass, registry_entry.config_entry_id)
        if runtime is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="entity_not_r2d2",
                translation_placeholders={"entity_id": entity_id},
            )
        return runtime

    if device_id := call.data.get(ATTR_DEVICE_ID):
        device = dr.async_get(hass).async_get(device_id)
        if device is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="device_not_found",
                translation_placeholders={"device_id": device_id},
            )
        for entry_id in device.config_entries:
            if (runtime := _loaded_runtime(hass, entry_id)) is not None:
                return runtime
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="device_not_r2d2",
            translation_placeholders={"device_id": device_id},
        )

    loaded = [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if len(loaded) == 1:
        return loaded[0]
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="target_required"
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register integration-wide services."""

    async def handle_play_animation(call: ServiceCall) -> None:
        runtime = _resolve_runtime(hass, call)
        try:
            await runtime.api.async_play_animation(call.data[ATTR_ANIMATION_ID])
        except R2D2Error as err:
            raise HomeAssistantError(str(err)) from err
        await runtime.coordinator.async_request_refresh()

    async def handle_set_stance(call: ServiceCall) -> None:
        runtime = _resolve_runtime(hass, call)
        stance = call.data[ATTR_STANCE]
        try:
            await runtime.api.async_set_stance(stance)
        except R2D2Error as err:
            raise HomeAssistantError(str(err)) from err
        runtime.coordinator.async_update_local_state(stance=stance)
        await runtime.coordinator.async_request_refresh()

    async def handle_drive(call: ServiceCall) -> None:
        runtime = _resolve_runtime(hass, call)
        try:
            await runtime.api.async_drive(
                call.data[ATTR_HEADING], call.data[ATTR_SPEED], call.data[ATTR_DURATION]
            )
        except R2D2Error as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_drive_path(call: ServiceCall) -> None:
        runtime = _resolve_runtime(hass, call)
        try:
            steps = plan_route(
                call.data[ATTR_POINTS],
                speed=call.data[ATTR_SPEED],
                full_speed_cm_s=call.data[ATTR_FULL_SPEED_CM_S],
            )
            await runtime.api.async_drive_route(steps)
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="route_invalid",
                translation_placeholders={"error": str(err)},
            ) from err
        except R2D2Error as err:
            raise HomeAssistantError(str(err)) from err

    async def handle_stop(call: ServiceCall) -> None:
        runtime = _resolve_runtime(hass, call)
        try:
            await runtime.api.async_stop_driving()
        except R2D2Error as err:
            raise HomeAssistantError(str(err)) from err

    hass.services.async_register(
        DOMAIN, SERVICE_PLAY_ANIMATION, handle_play_animation, schema=PLAY_ANIMATION_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_DRIVE, handle_drive, schema=DRIVE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_DRIVE_PATH, handle_drive_path, schema=DRIVE_PATH_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_STOP, handle_stop, schema=STOP_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_SET_STANCE, handle_set_stance, schema=SET_STANCE_SCHEMA
    )
    # The card is optional; a problem serving it must not break the integration.
    try:
        await async_register_card(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Could not register the route card")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: R2D2ConfigEntry) -> bool:
    """Set up a droid from a config entry."""
    api = R2D2Api(hass, address=entry.data[CONF_ADDRESS], name=entry.data[CONF_NAME])
    coordinator = R2D2Coordinator(hass, _LOGGER, api, entry)
    entry.async_on_unload(lambda: api.set_state_callback(None))

    def _seen(*_args) -> None:
        api.async_update_presence(True)

    def _unavailable(_service_info) -> None:
        api.async_update_presence(False)

    api.async_update_presence(
        ha_bluetooth.async_address_present(hass, api.address, connectable=False)
    )
    # Newer HA releases can deliver every advertisement; older ones only report
    # changes. Presence is diagnostic only and never drives the GATT session.
    register_advertisement = getattr(ha_bluetooth, "async_register_advertisement_callback", None)
    if register_advertisement is not None:
        entry.async_on_unload(register_advertisement(hass, _seen, api.address))
    else:
        entry.async_on_unload(
            ha_bluetooth.async_register_callback(
                hass,
                _seen,
                {"address": api.address, "connectable": False},
                ha_bluetooth.BluetoothScanningMode.PASSIVE,
            )
        )
    entry.async_on_unload(
        ha_bluetooth.async_track_unavailable(hass, _unavailable, api.address, connectable=False)
    )

    # Entities (notably Wake) must load even when the droid is off, so the
    # first connection attempt happens in the background after platform setup.
    coordinator.async_update_local_state(**api.status_snapshot())
    entry.runtime_data = RuntimeData(api=api, coordinator=coordinator)

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await api.async_shutdown()
        raise
    entry.async_create_background_task(
        hass, coordinator.async_startup(), f"{DOMAIN} startup {api.address}"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: R2D2ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.api.async_shutdown()
    return unload_ok
