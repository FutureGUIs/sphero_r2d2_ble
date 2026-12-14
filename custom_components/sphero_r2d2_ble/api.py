"""Async BLE client for the Sphero R2-D2 droid.

Packet framing lives in ``protocol.py`` (Sphero API v2 specification); the
command and characteristic identifiers used here are documented in
``const.py``. This module only handles the Home Assistant side: connection
lifecycle, serialising commands, reconnect backoff and cached state.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
import logging
import struct
from time import monotonic
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from . import protocol
from .const import (
    ANIMATION_ID_MAX,
    ANIMATION_ID_MIN,
    ANIMATRONIC_DEVICE_ID,
    ANIMATRONIC_PERFORM_LEG_ACTION,
    ANIMATRONIC_PLAY_ANIMATION,
    ANIMATRONIC_SET_HEAD_POSITION,
    ANTI_DOS_CHAR_UUID,
    ANTI_DOS_UNLOCK,
    API_CHAR_UUID,
    BATTERY_LEVEL_CHAR_UUID,
    DFU_CHAR_UUID,
    HEAD_POSITION_MAX,
    HEAD_POSITION_MIN,
    IO_DEVICE_ID,
    IO_SET_ALL_LEDS_WITH_16_BIT_MASK,
    POWER_DEVICE_ID,
    POWER_DID_SLEEP_NOTIFY,
    POWER_SLEEP,
    POWER_WAKE,
    R2_LED_BACK_BLUE,
    R2_LED_BACK_GREEN,
    R2_LED_BACK_RED,
    R2_LED_FRONT_BLUE,
    R2_LED_FRONT_GREEN,
    R2_LED_FRONT_RED,
    R2_LED_HOLO_PROJECTOR,
    R2_LED_LOGIC_DISPLAYS,
    STANCE_STOP,
    STANCE_TO_VALUE,
)

_LOGGER = logging.getLogger(__name__)

CONNECT_SETUP_TIMEOUT = 30
GATT_TIMEOUT = 15
SETTLE_DELAY = 0.3
RETRY_DELAY_MIN = 60.0
RETRY_DELAY_MAX = 300.0

_WAKE = (POWER_DEVICE_ID, POWER_WAKE)
_SLEEP = (POWER_DEVICE_ID, POWER_SLEEP)

RGB = tuple[int, int, int]


class R2D2Error(Exception):
    """Base exception for R2-D2 errors."""


class R2D2NotFoundError(R2D2Error):
    """Raised when Home Assistant has no connectable path to the droid."""


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _clamp_byte(value: int) -> int:
    return max(0, min(255, int(value)))


class R2D2Api:
    """Command and state wrapper for one droid."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        self.hass = hass
        self.address = address.upper()
        self.name = name

        self._lock = asyncio.Lock()
        self._client: BleakClient | None = None
        self._connected = False
        self._connecting = False
        self._stopped = False
        self._sequence = protocol.SequenceCounter()
        self._decoders: dict[str, protocol.StreamDecoder] = {}
        self._state_callback: Callable[[], None] | None = None

        self._retry_delay = RETRY_DELAY_MIN
        self._next_retry = 0.0
        self._startup_wake_pending = False

        self._nearby = False
        self._last_seen: datetime | None = None
        self._last_communication: datetime | None = None
        self._last_error: str | None = None

        self._battery: int | None = None
        self._battery_updated_at: datetime | None = None
        self._is_asleep = False
        self._sleep_state_source = "unknown"
        self._stance: str = STANCE_STOP
        self._front_led: RGB = (0, 0, 0)
        self._back_led: RGB = (0, 0, 0)
        self._logic_displays = 0
        self._holo_projector = 0
        self._head_position = 0.0

    # ------------------------------------------------------------------ state

    def set_state_callback(self, callback: Callable[[], None] | None) -> None:
        """Register a callback run on the event loop whenever state changes."""
        self._state_callback = callback

    def _notify_state(self) -> None:
        if self._state_callback is not None:
            self._state_callback()

    @property
    def is_connected(self) -> bool:
        client = self._client
        return self._connected and client is not None and client.is_connected

    @property
    def is_asleep(self) -> bool:
        return self._is_asleep

    def _mark_awake(self, source: str = "command") -> None:
        self._is_asleep = False
        self._sleep_state_source = source
        self._startup_wake_pending = False

    def _mark_asleep(self, source: str) -> None:
        self._is_asleep = True
        self._sleep_state_source = source
        self._startup_wake_pending = False

    def async_update_presence(self, nearby: bool) -> None:
        """Record advertisement presence (independent of the GATT session)."""
        if nearby:
            self._last_seen = _utcnow()
        if nearby != self._nearby:
            self._nearby = nearby
            self._notify_state()

    def status_snapshot(self) -> dict[str, Any]:
        """Return cached state without touching the radio."""
        connected = self.is_connected
        if self._connecting:
            connection_status = "connecting"
        elif connected:
            connection_status = "connected"
        else:
            connection_status = "disconnected"
        return {
            "connected": connected,
            "connection_status": connection_status,
            "nearby": self._nearby,
            "last_seen": self._last_seen,
            "last_communication": self._last_communication,
            "last_error": self._last_error,
            "battery": self._battery,
            "battery_updated_at": self._battery_updated_at,
            "asleep": self._is_asleep,
            "sleep_state_source": self._sleep_state_source,
            "stance": self._stance,
            "front_led": self._front_led,
            "back_led": self._back_led,
            "logic_displays": self._logic_displays,
            "holo_projector": self._holo_projector,
            "head_position": self._head_position,
        }

    # ------------------------------------------------------------- transport

    async def async_disconnect(self) -> None:
        async with self._lock:
            await self._disconnect_locked()

    async def async_shutdown(self) -> None:
        """Stop all future I/O and drop the connection (config entry unload)."""
        self._stopped = True
        self._state_callback = None
        await self.async_disconnect()

    async def _disconnect_locked(self) -> None:
        client, self._client = self._client, None
        self._connected = False
        self._decoders.clear()
        self._notify_state()
        if client is None or not client.is_connected:
            return
        try:
            async with asyncio.timeout(GATT_TIMEOUT):
                await client.disconnect()
        except (BleakError, TimeoutError):
            _LOGGER.debug("%s: disconnect failed", self.address, exc_info=True)

    def _on_disconnected(self, client: BleakClient) -> None:
        if client is not self._client:
            return  # A stale callback from a previous session.
        self._client = None
        self._connected = False
        self._decoders.clear()
        self._notify_state()

    def _raise_not_found(self) -> None:
        detail = ""
        diagnostics = getattr(bluetooth, "async_address_reachability_diagnostics", None)
        intent = getattr(bluetooth, "BluetoothReachabilityIntent", None)
        if diagnostics is not None and intent is not None:
            detail = f". {diagnostics(self.hass, self.address, intent.CONNECTION)}"
        raise R2D2NotFoundError(
            f"R2-D2 device {self.address} is not currently available to Home Assistant{detail}"
        )

    async def _connect_locked(self) -> BleakClient:
        if self._stopped:
            raise R2D2Error("R2-D2 integration is unloading")
        if self._client is not None and self._client.is_connected:
            return self._client

        self._client = None
        self._connected = False
        device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if device is None:
            self._raise_not_found()

        _LOGGER.debug("%s: connecting", self.address)
        self._connecting = True
        self._notify_state()
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                device,
                self.name,
                disconnected_callback=self._on_disconnected,
                max_attempts=3,
                use_services_cache=True,
            )
            self._client = client
            self._decoders.clear()
            async with asyncio.timeout(CONNECT_SETUP_TIMEOUT):
                await self._unlock_and_subscribe(client)
            if self._client is not client or not client.is_connected:
                raise R2D2Error("R2-D2 disconnected during initialization")
            self._connected = True
            self._last_error = None
            self._retry_delay = RETRY_DELAY_MIN
            self._next_retry = 0.0
        except BaseException:
            await self._disconnect_locked()
            raise
        finally:
            self._connecting = False
            self._notify_state()
        return client

    async def _unlock_and_subscribe(self, client: BleakClient) -> None:
        """Unlock the API characteristic and subscribe to notifications."""
        try:
            await client.start_notify(
                DFU_CHAR_UUID, self._make_notify_handler(client, DFU_CHAR_UUID)
            )
        except BleakError:
            _LOGGER.debug("%s: secondary notify channel unavailable", self.address, exc_info=True)
        await client.write_gatt_char(ANTI_DOS_CHAR_UUID, ANTI_DOS_UNLOCK, response=True)
        await client.start_notify(API_CHAR_UUID, self._make_notify_handler(client, API_CHAR_UUID))
        # Give the droid a moment to accept commands after the unlock.
        await asyncio.sleep(SETTLE_DELAY)

    def _make_notify_handler(self, client: BleakClient, channel: str):
        def _handler(_sender: Any, data: bytearray) -> None:
            self._handle_notification(client, channel, data)
        return _handler

    def _handle_notification(self, client: BleakClient, channel: str, data: bytearray) -> None:
        if self._stopped or client is not self._client:
            return
        decoder = self._decoders.setdefault(channel, protocol.StreamDecoder())
        for packet in decoder.feed(data):
            self._handle_packet(packet)

    def _handle_packet(self, packet: protocol.Packet) -> None:
        if packet.is_response:
            if packet.error not in (None, protocol.ErrorCode.SUCCESS):
                _LOGGER.debug(
                    "%s: command 0x%02x/0x%02x rejected: %s",
                    self.address, packet.device_id, packet.command_id, packet.error,
                )
            return
        if not packet.is_async:
            return
        did_sleep = (packet.device_id, packet.command_id) == (
            POWER_DEVICE_ID, POWER_DID_SLEEP_NOTIFY
        )
        if did_sleep and not packet.data:
            # "Will sleep" (0x19) is only a warning; "did sleep" confirms it.
            _LOGGER.debug("%s: droid reports it went to sleep", self.address)
            self._mark_asleep("notification")
            self._last_communication = _utcnow()
            self._notify_state()

    async def _write_packet_locked(
        self,
        device: int,
        command: int,
        payload: bytes,
        *,
        client: BleakClient | None = None,
        allow_disconnect: bool = False,
    ) -> None:
        client = client or await self._connect_locked()
        frame = protocol.encode(device, command, self._sequence.take(), payload)
        async with asyncio.timeout(GATT_TIMEOUT):
            await client.write_gatt_char(API_CHAR_UUID, frame, response=False)
        if not allow_disconnect and (self._client is not client or not client.is_connected):
            raise R2D2Error("R2-D2 disconnected while sending a command")
        self._last_communication = _utcnow()
        self._last_error = None

    async def _fail_locked(self, err: BaseException, action: str) -> R2D2Error:
        self._last_error = str(err) or type(err).__name__
        await self._disconnect_locked()
        return R2D2Error(f"R2-D2 {action} failed: {self._last_error}")

    # -------------------------------------------------------------- commands

    async def async_send_command(
        self,
        device: int,
        command: int,
        payload: bytes = b"",
        *,
        wake_delay: float = 0.0,
    ) -> None:
        """Send one command, waking the droid first unless it is a power command."""
        async with self._lock:
            try:
                if (device, command) not in (_WAKE, _SLEEP):
                    await self._write_packet_locked(*_WAKE, b"")
                    self._mark_awake()
                    if wake_delay:
                        self._notify_state()
                        # Hold the lock so a Sleep cannot slip in between.
                        await asyncio.sleep(wake_delay)
                        if not self.is_connected:
                            raise R2D2Error("R2-D2 disconnected while waking")
                await self._write_packet_locked(device, command, payload)
                if (device, command) != _SLEEP:
                    self._startup_wake_pending = False
            except (BleakError, TimeoutError, R2D2Error) as err:
                raise await self._fail_locked(err, "command") from err
            finally:
                self._notify_state()

    async def async_wake(self) -> None:
        await self.async_send_command(*_WAKE)
        self._mark_awake()
        self._notify_state()

    async def async_sleep(self) -> None:
        async with self._lock:
            try:
                # The droid may drop the link as soon as it sleeps.
                await self._write_packet_locked(*_SLEEP, b"", allow_disconnect=True)
            except (BleakError, TimeoutError, R2D2Error) as err:
                raise await self._fail_locked(err, "sleep") from err
            self._mark_asleep("command")
            await self._disconnect_locked()

    async def async_play_animation(self, animation_id: int) -> None:
        if not ANIMATION_ID_MIN <= animation_id <= ANIMATION_ID_MAX:
            raise ValueError(
                f"animation_id must be between {ANIMATION_ID_MIN} and {ANIMATION_ID_MAX}"
            )
        await self.async_send_command(
            ANIMATRONIC_DEVICE_ID,
            ANIMATRONIC_PLAY_ANIMATION,
            animation_id.to_bytes(2, "big"),
            wake_delay=0.5,
        )

    async def async_set_stance(self, stance: str) -> None:
        if stance not in STANCE_TO_VALUE:
            raise ValueError(f"Unsupported stance: {stance}")
        await self.async_send_command(
            ANIMATRONIC_DEVICE_ID,
            ANIMATRONIC_PERFORM_LEG_ACTION,
            bytes((STANCE_TO_VALUE[stance],)),
        )
        self._stance = stance

    async def async_set_head_position(self, position: float) -> None:
        degrees = min(float(HEAD_POSITION_MAX), max(float(HEAD_POSITION_MIN), float(position)))
        await self.async_send_command(
            ANIMATRONIC_DEVICE_ID,
            ANIMATRONIC_SET_HEAD_POSITION,
            struct.pack(">f", degrees),
        )
        self._head_position = degrees

    async def async_set_front_led(self, rgb: RGB) -> None:
        await self._set_leds(
            {R2_LED_FRONT_RED: rgb[0], R2_LED_FRONT_GREEN: rgb[1], R2_LED_FRONT_BLUE: rgb[2]}
        )
        self._front_led = rgb

    async def async_set_back_led(self, rgb: RGB) -> None:
        await self._set_leds(
            {R2_LED_BACK_RED: rgb[0], R2_LED_BACK_GREEN: rgb[1], R2_LED_BACK_BLUE: rgb[2]}
        )
        self._back_led = rgb

    async def async_set_logic_displays(self, brightness: int) -> None:
        level = _clamp_byte(brightness)
        await self._set_leds({R2_LED_LOGIC_DISPLAYS: level})
        self._logic_displays = level

    async def async_set_holo_projector(self, brightness: int) -> None:
        level = _clamp_byte(brightness)
        await self._set_leds({R2_LED_HOLO_PROJECTOR: level})
        self._holo_projector = level

    async def _set_leds(self, levels: dict[int, int]) -> None:
        """Set LEDs by index; values are sent in ascending index order."""
        mask = 0
        for index in levels:
            mask |= 1 << index
        values = bytes(_clamp_byte(levels[index]) for index in sorted(levels))
        await self.async_send_command(
            IO_DEVICE_ID,
            IO_SET_ALL_LEDS_WITH_16_BIT_MASK,
            mask.to_bytes(2, "big") + values,
        )

    # ---------------------------------------------------------------- polling

    async def async_startup(self) -> dict[str, Any]:
        """Queue a wake for the first successful connection, then poll."""
        if not self._is_asleep and not self._stopped:
            self._startup_wake_pending = True
        return await self.async_get_status()

    async def async_get_status(self) -> dict[str, Any]:
        """Poll the battery level without waking a sleeping droid."""
        async with self._lock:
            if self._stopped or self._is_asleep:
                return self.status_snapshot()
            if not self.is_connected and monotonic() < self._next_retry:
                return self.status_snapshot()
            try:
                client = await self._connect_locked()
                if self._startup_wake_pending:
                    await self._write_packet_locked(*_WAKE, b"", client=client)
                    self._mark_awake()
                async with asyncio.timeout(GATT_TIMEOUT):
                    raw = await client.read_gatt_char(BATTERY_LEVEL_CHAR_UUID)
                if raw:
                    now = _utcnow()
                    self._battery = int(raw[0])
                    self._battery_updated_at = now
                    self._last_communication = now
                    self._last_error = None
            except (BleakError, TimeoutError, R2D2Error) as err:
                _LOGGER.debug("%s: status poll failed", self.address, exc_info=True)
                self._last_error = str(err) or type(err).__name__
                if self._startup_wake_pending:
                    await self._disconnect_locked()
                if not self.is_connected:
                    self._next_retry = monotonic() + self._retry_delay
                    self._retry_delay = min(self._retry_delay * 2, RETRY_DELAY_MAX)
            return self.status_snapshot()
