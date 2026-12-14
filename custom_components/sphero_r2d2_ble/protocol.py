"""Sphero API v2 packet framing.

Implemented from Sphero's published "General API" specification for v2
robots (sdk.sphero.com/docs/api_spec/general_api, archived copy:
https://web.archive.org/web/20231001145625/https://sdk.sphero.com/docs/api_spec/general_api/).

Frame layout, before escaping:

    FLAGS [TID] [SID] DID CID SEQ [ERR] DATA... CHK

The frame is wrapped in a start-of-packet byte (SOP) and end-of-packet byte
(EOP). SOP, EOP and the escape byte are escaped inside the frame. CHK is the
bitwise inverse of the low byte of the sum of every unescaped byte before it.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag

SOP = 0x8D
EOP = 0xD8
ESC = 0xAB

# Byte that follows ESC for each escaped value (escaped value is byte & ~0x88).
_ESCAPE = {ESC: 0x23, SOP: 0x05, EOP: 0x50}
_UNESCAPE = {value: key for key, value in _ESCAPE.items()}

# Sequence numbers are a single byte; 0xFF is reserved by the robot for
# asynchronous notifications, so commands cycle through 0x00-0xFE.
SEQ_ASYNC = 0xFF
_SEQ_MODULO = 0xFF

MAX_FRAME_LENGTH = 1024


class Flags(IntFlag):
    """Header flag bits from the v2 specification."""

    IS_RESPONSE = 0x01
    REQUESTS_RESPONSE = 0x02
    REQUESTS_ERROR_RESPONSE = 0x04
    IS_ACTIVITY = 0x08
    HAS_TARGET_ID = 0x10
    HAS_SOURCE_ID = 0x20
    EXTENDED_FLAGS = 0x80


class ErrorCode(IntEnum):
    """Response error codes from the v2 specification."""

    SUCCESS = 0x00
    BAD_DEVICE_ID = 0x01
    BAD_COMMAND_ID = 0x02
    NOT_YET_IMPLEMENTED = 0x03
    COMMAND_IS_RESTRICTED = 0x04
    BAD_DATA_LENGTH = 0x05
    COMMAND_FAILED = 0x06
    BAD_PARAMETER_VALUE = 0x07
    BUSY = 0x08
    BAD_TARGET_ID = 0x09
    TARGET_UNAVAILABLE = 0x0A


class PacketError(ValueError):
    """Raised when a received frame is malformed."""


def checksum(data: Iterable[int]) -> int:
    """Return the v2 checksum for unescaped header and payload bytes."""
    return ~sum(data) & 0xFF


def _escape(data: Iterable[int]) -> Iterator[int]:
    for byte in data:
        if byte in _ESCAPE:
            yield ESC
            yield _ESCAPE[byte]
        else:
            yield byte


def _unescape(data: Iterable[int]) -> bytearray:
    output = bytearray()
    pending_escape = False
    for byte in data:
        if pending_escape:
            if byte not in _UNESCAPE:
                raise PacketError(f"invalid escape sequence 0x{byte:02x}")
            output.append(_UNESCAPE[byte])
            pending_escape = False
        elif byte == ESC:
            pending_escape = True
        else:
            output.append(byte)
    if pending_escape:
        raise PacketError("frame ends inside an escape sequence")
    return output


@dataclass(slots=True, frozen=True)
class Packet:
    """A decoded v2 packet."""

    flags: Flags
    device_id: int
    command_id: int
    sequence: int
    data: bytes = b""
    error: ErrorCode | int | None = None
    target_id: int | None = None
    source_id: int | None = None

    @property
    def is_response(self) -> bool:
        return bool(self.flags & Flags.IS_RESPONSE)

    @property
    def is_async(self) -> bool:
        """True for an unsolicited notification (not a reply to a command)."""
        return not self.is_response and self.sequence == SEQ_ASYNC


def encode(
    device_id: int,
    command_id: int,
    sequence: int,
    data: bytes = b"",
    *,
    flags: Flags = Flags.REQUESTS_RESPONSE | Flags.IS_ACTIVITY,
) -> bytes:
    """Build an escaped, framed command packet without routing IDs."""
    if flags & (Flags.HAS_TARGET_ID | Flags.HAS_SOURCE_ID | Flags.EXTENDED_FLAGS):
        raise ValueError("routed and extended packets are not supported")
    for name, value in (
        ("device_id", device_id), ("command_id", command_id), ("sequence", sequence),
    ):
        if not 0 <= value <= 0xFF:
            raise ValueError(f"{name} must fit in one byte")
    body = bytes((int(flags), device_id, command_id, sequence)) + bytes(data)
    return bytes((SOP, *_escape(body + bytes((checksum(body),))), EOP))


def decode(frame: bytes | bytearray) -> Packet:
    """Decode the bytes between SOP and EOP (exclusive) into a Packet."""
    raw = _unescape(frame)
    if len(raw) < 5:
        raise PacketError("frame too short")
    *body, received = raw
    if checksum(body) != received:
        raise PacketError("bad checksum")

    flags = Flags(body[0])
    if flags & Flags.EXTENDED_FLAGS:
        raise PacketError("extended flags are not supported")
    index = 1
    target_id = source_id = None
    if flags & Flags.HAS_TARGET_ID:
        target_id = body[index]
        index += 1
    if flags & Flags.HAS_SOURCE_ID:
        source_id = body[index]
        index += 1
    if len(body) < index + 3:
        raise PacketError("frame too short for header")
    device_id, command_id, sequence = body[index:index + 3]
    index += 3

    error: ErrorCode | int | None = None
    if flags & Flags.IS_RESPONSE:
        if len(body) <= index:
            raise PacketError("response is missing its error code")
        code = body[index]
        error = ErrorCode(code) if code in ErrorCode._value2member_map_ else code
        index += 1

    return Packet(
        flags=flags,
        device_id=device_id,
        command_id=command_id,
        sequence=sequence,
        data=bytes(body[index:]),
        error=error,
        target_id=target_id,
        source_id=source_id,
    )


@dataclass
class SequenceCounter:
    """Hands out command sequence numbers, skipping the async value."""

    _next: int = 0

    def take(self) -> int:
        value = self._next
        self._next = (self._next + 1) % _SEQ_MODULO
        return value


@dataclass
class StreamDecoder:
    """Reassembles packets from a byte stream split across BLE notifications.

    Malformed frames are dropped and counted; the decoder resynchronises on the
    next SOP byte.
    """

    _buffer: bytearray | None = None
    dropped: int = field(default=0)

    def reset(self) -> None:
        self._buffer = None

    def feed(self, chunk: Iterable[int]) -> list[Packet]:
        packets: list[Packet] = []
        for byte in chunk:
            if byte == SOP:
                if self._buffer:
                    self.dropped += 1
                self._buffer = bytearray()
            elif byte == EOP:
                frame, self._buffer = self._buffer, None
                if frame is None:
                    continue
                try:
                    packets.append(decode(frame))
                except PacketError:
                    self.dropped += 1
            elif self._buffer is not None:
                self._buffer.append(byte)
                if len(self._buffer) > MAX_FRAME_LENGTH:
                    self._buffer = None
                    self.dropped += 1
        return packets
