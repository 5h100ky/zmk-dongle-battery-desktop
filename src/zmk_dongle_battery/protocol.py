"""ZMK Studio RPC framing and battery-history decoding.

The message framing and battery-history fields are adapted from the
AGPL-3.0-or-later Dux Shell implementation; see THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Protocol

SOF, ESC, EOF = 0xAB, 0xAC, 0xAD
SUBSYSTEM = "zmk__battery_history"
GET_HISTORY = b"\x0a\x00"
META_ERRORS = (
    "generic error",
    "unlock required",
    "rpc not found",
    "decode failed",
    "encode failed",
)

REQ_ID, SUB_META, SUB_CUSTOM = 1, 2, 100
RES_REQUEST_RESPONSE, RES_NOTIFICATION = 1, 2
CUSTOM_LIST, CUSTOM_CALL = 1, 2


class ProtocolError(Exception):
    """Raised when the dongle returns invalid or unsuccessful RPC data."""


class SerialLike(Protocol):
    def read(self, size: int = 1) -> bytes: ...

    def write(self, data: bytes) -> int: ...


def frame(data: bytes) -> bytes:
    result = bytearray([SOF])
    for byte in data:
        if byte in (SOF, ESC, EOF):
            result.append(ESC)
        result.append(byte)
    result.append(EOF)
    return bytes(result)


class Deframer:
    def __init__(self) -> None:
        self._buffer = bytearray()
        self._inside = False
        self._escaped = False

    def feed(self, data: bytes) -> list[bytes]:
        messages = []
        for byte in data:
            if not self._inside:
                if byte == SOF:
                    self._inside = True
                    self._buffer.clear()
            elif self._escaped:
                self._buffer.append(byte)
                self._escaped = False
            elif byte == ESC:
                self._escaped = True
            elif byte == EOF:
                messages.append(bytes(self._buffer))
                self._inside = False
            else:
                self._buffer.append(byte)
        return messages


def varint(number: int) -> bytes:
    if number < 0:
        raise ValueError("protobuf varints must be non-negative")
    result = bytearray()
    while number > 0x7F:
        result.append((number & 0x7F) | 0x80)
        number >>= 7
    result.append(number)
    return bytes(result)


def encode_fields(*fields: tuple[int, int | bytes]) -> bytes:
    result = bytearray()
    for field, value in fields:
        if isinstance(value, int):
            if value:
                result.extend(varint(field << 3))
                result.extend(varint(value))
        else:
            result.extend(varint((field << 3) | 2))
            result.extend(varint(len(value)))
            result.extend(value)
    return bytes(result)


def decode_fields(data: bytes) -> dict[int, list[int | bytes]]:
    fields: dict[int, list[int | bytes]] = {}
    offset = 0

    def read_varint() -> int:
        nonlocal offset
        value = shift = 0
        while offset < len(data):
            byte = data[offset]
            offset += 1
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                return value
            shift += 7
            if shift > 63:
                break
        raise ProtocolError("invalid or truncated protobuf varint")

    while offset < len(data):
        key = read_varint()
        field_number, wire_type = key >> 3, key & 7
        if field_number == 0:
            raise ProtocolError("invalid protobuf field number")
        if wire_type == 0:
            value: int | bytes = read_varint()
        elif wire_type == 2:
            length = read_varint()
            end = offset + length
            if end > len(data):
                raise ProtocolError("truncated protobuf field")
            value = data[offset:end]
            offset = end
        elif wire_type == 5:
            end = offset + 4
            if end > len(data):
                raise ProtocolError("truncated fixed32 protobuf field")
            value = data[offset:end]
            offset = end
        elif wire_type == 1:
            end = offset + 8
            if end > len(data):
                raise ProtocolError("truncated fixed64 protobuf field")
            value = data[offset:end]
            offset = end
        else:
            raise ProtocolError(f"unsupported protobuf wire type {wire_type}")
        fields.setdefault(field_number, []).append(value)
    return fields


def first(
    fields: dict[int, list[int | bytes]], number: int, default: int | bytes | None = None
) -> int | bytes | None:
    values = fields.get(number)
    return values[0] if values else default


def _as_bytes(value: int | bytes | None) -> bytes:
    if not isinstance(value, bytes):
        raise ProtocolError("unexpected protobuf field type")
    return value


def _as_int(value: int | bytes | None, default: int = 0) -> int:
    if value is None:
        return default
    if not isinstance(value, int):
        raise ProtocolError("unexpected protobuf field type")
    return value


class StudioClient:
    def __init__(self, port: SerialLike) -> None:
        self.port = port
        self._deframer = Deframer()
        self._request_id = 0
        self._notifications: list[dict[int, list[int | bytes]]] = []

    def _pump(self) -> list[dict[int, list[int | bytes]]]:
        replies = []
        for raw in self._deframer.feed(self.port.read(4096)):
            response = decode_fields(raw)
            if RES_NOTIFICATION in response:
                notification = decode_fields(_as_bytes(first(response, RES_NOTIFICATION)))
                custom = first(notification, SUB_CUSTOM)
                if custom is not None:
                    note = first(decode_fields(_as_bytes(custom)), 1)
                    if note is not None:
                        self._notifications.append(decode_fields(_as_bytes(note)))
            elif RES_REQUEST_RESPONSE in response:
                replies.append(decode_fields(_as_bytes(first(response, RES_REQUEST_RESPONSE))))
        return replies

    def call(
        self,
        custom_request: bytes,
        timeout: float = 5.0,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[int, list[int | bytes]]:
        self._request_id += 1
        request_id = self._request_id
        payload = encode_fields(
            (REQ_ID, request_id),
            (SUB_CUSTOM, custom_request),
        )
        self.port.write(frame(payload))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if cancelled and cancelled():
                raise ProtocolError("Reading canceled")
            for reply in self._pump():
                if _as_int(first(reply, REQ_ID)) != request_id:
                    continue
                if SUB_META in reply:
                    meta = decode_fields(_as_bytes(first(reply, SUB_META)))
                    code = _as_int(first(meta, 2))
                    reason = META_ERRORS[code] if code < len(META_ERRORS) else f"error {code}"
                    raise ProtocolError(f"The dongle returned an error: {reason}")
                return decode_fields(_as_bytes(first(reply, SUB_CUSTOM, b"")))
        raise ProtocolError(f"No reply to request {request_id}")

    def read_history(
        self,
        quiet_period: float = 1.5,
        timeout: float = 8.0,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[int, dict[str, int]]:
        response = self.call(encode_fields((CUSTOM_LIST, b"")), cancelled=cancelled)
        listing = decode_fields(_as_bytes(first(response, CUSTOM_LIST, b"")))
        subsystem_index = None
        for raw_subsystem in listing.get(1, []):
            subsystem = decode_fields(_as_bytes(raw_subsystem))
            name = _as_bytes(first(subsystem, 2, b"")).decode("utf-8", errors="replace")
            if name == SUBSYSTEM:
                subsystem_index = _as_int(first(subsystem, 1))
                break
        if subsystem_index is None:
            raise ProtocolError("Battery history is not enabled in the dongle firmware")

        seen = len(self._notifications)
        request = encode_fields(
            (CUSTOM_CALL, encode_fields((1, subsystem_index), (2, GET_HISTORY)))
        )
        call_response = self.call(request, cancelled=cancelled)
        raw_call = first(call_response, CUSTOM_CALL)
        if raw_call is not None:
            payload = first(decode_fields(_as_bytes(raw_call)), 2)
            if payload is not None:
                error = first(decode_fields(_as_bytes(payload)), 1)
                if error is not None:
                    message = _as_bytes(
                        first(decode_fields(_as_bytes(error)), 1, b"")
                    ).decode("utf-8", errors="replace")
                    raise ProtocolError(
                        f"Battery history request failed: {message or 'unknown error'}"
                    )

        latest: dict[int, dict[str, int]] = {}
        last_seen = time.monotonic()
        deadline = last_seen + timeout
        while time.monotonic() < deadline and time.monotonic() - last_seen < quiet_period:
            if cancelled and cancelled():
                raise ProtocolError("Reading canceled")
            for _ in self._pump():
                pass
            fresh = self._notifications[seen:]
            seen = len(self._notifications)
            for note in fresh:
                if _as_int(first(note, 1)) != subsystem_index:
                    continue
                last_seen = time.monotonic()
                history = decode_fields(_as_bytes(first(decode_fields(_as_bytes(first(note, 2))), 1, b"")))
                source = _as_int(first(history, 1))
                entry_raw = first(history, 2)
                if entry_raw is None:
                    continue
                entry = decode_fields(_as_bytes(entry_raw))
                index = _as_int(first(history, 5))
                if source not in latest or index >= latest[source]["index"]:
                    latest[source] = {
                        "index": index,
                        "level": _as_int(first(entry, 2)),
                        "timestamp": _as_int(first(entry, 1)),
                    }
        return latest


def read_battery_levels(
    port: SerialLike,
    attempts: int = 5,
    cancelled: Callable[[], bool] | None = None,
) -> dict[int, dict[str, int]]:
    client = StudioClient(port)
    latest: dict[int, dict[str, int]] = {}
    errors = []
    for _ in range(attempts):
        if cancelled and cancelled():
            raise ProtocolError("Reading canceled")
        try:
            for source, entry in client.read_history(cancelled=cancelled).items():
                if source in (1, 2) and (
                    source not in latest or entry["index"] > latest[source]["index"]
                ):
                    latest[source] = entry
            if 1 in latest and 2 in latest:
                return latest
        except ProtocolError as error:
            if cancelled and cancelled():
                raise ProtocolError("Reading canceled") from error
            errors.append(str(error))
            if "Battery history is not enabled" in str(error):
                raise
    if latest:
        return latest
    if errors:
        raise ProtocolError(errors[-1])
    raise ProtocolError("No battery history was received from the keyboard halves")
