import pytest

from zmk_dongle_battery import protocol
from zmk_dongle_battery.protocol import (
    Deframer,
    ProtocolError,
    decode_fields,
    encode_fields,
    frame,
)


def test_frame_escapes_control_bytes_and_deframes_incrementally():
    payload = bytes((0x01, 0xAB, 0xAC, 0xAD, 0x02))
    encoded = frame(payload)
    parser = Deframer()

    assert parser.feed(encoded[:3]) == []
    assert parser.feed(encoded[3:]) == [payload]


def test_protobuf_fields_round_trip_varints_and_bytes():
    encoded = encode_fields((1, 150), (2, b"battery"), (3, 0))

    assert decode_fields(encoded) == {1: [150], 2: [b"battery"]}


def test_protobuf_rejects_truncated_length_delimited_field():
    try:
        decode_fields(b"\x0a\x05xy")
    except ProtocolError as error:
        assert "truncated" in str(error)
    else:
        raise AssertionError("truncated protobuf field was accepted")


def test_history_reads_notifications_received_before_call_reply():
    def reply(request_id, body):
        return frame(encode_fields((1, encode_fields((1, request_id), (100, body)))))

    subsystem = encode_fields((1, 3), (2, b"zmk__battery_history"))
    listing = encode_fields((1, encode_fields((1, subsystem))))
    entry = encode_fields((1, 15), (2, 87))
    history = encode_fields((1, 1), (2, entry), (5, 2))
    note = encode_fields((1, 3), (2, encode_fields((1, history))))
    notification = frame(encode_fields((2, encode_fields((100, encode_fields((1, note)))))))

    class Port:
        def __init__(self):
            self.responses = []
            self.writes = 0

        def write(self, data):
            self.writes += 1
            self.responses.append(
                reply(1, listing)
                if self.writes == 1
                else notification + reply(2, encode_fields((2, b"")))
            )
            return len(data)

        def read(self, size=1):
            return self.responses.pop(0) if self.responses else b""

    result = protocol.StudioClient(Port()).read_history(quiet_period=0.001)
    assert result == {1: {"index": 2, "level": 87, "timestamp": 15}}


def test_history_surfaces_firmware_error(monkeypatch):
    client = protocol.StudioClient(None)
    subsystem = encode_fields((1, 3), (2, b"zmk__battery_history"))
    listing = {1: [encode_fields((1, subsystem))]}
    error = encode_fields((1, encode_fields((1, b"relay failed"))))
    response = {2: [encode_fields((1, 3), (2, error))]}
    responses = iter((listing, response))
    monkeypatch.setattr(client, "call", lambda *args, **kwargs: next(responses))

    with pytest.raises(ProtocolError, match="relay failed"):
        client.read_history()


def test_dongle_only_history_is_not_a_success(monkeypatch):
    monkeypatch.setattr(
        protocol.StudioClient,
        "read_history",
        lambda *args, **kwargs: {0: {"index": 0, "level": 100, "timestamp": 1}},
    )
    with pytest.raises(ProtocolError, match="No battery history"):
        protocol.read_battery_levels(None, attempts=1)


def test_partial_history_survives_retries(monkeypatch):
    results = iter((
        {0: {"index": 0, "level": 100, "timestamp": 1},
         1: {"index": 0, "level": 87, "timestamp": 1}},
        {2: {"index": 0, "level": 92, "timestamp": 1}},
    ))
    monkeypatch.setattr(
        protocol.StudioClient, "read_history", lambda *args, **kwargs: next(results)
    )
    assert set(protocol.read_battery_levels(None, attempts=2)) == {1, 2}


def test_cancellation_does_not_return_partial_history(monkeypatch):
    cancelled = False
    reads = 0

    def read_history(*args, **kwargs):
        nonlocal cancelled, reads
        reads += 1
        if reads == 1:
            return {1: {"index": 0, "level": 87, "timestamp": 1}}
        cancelled = True
        raise ProtocolError("Reading canceled")

    monkeypatch.setattr(protocol.StudioClient, "read_history", read_history)
    with pytest.raises(ProtocolError, match="Reading canceled"):
        protocol.read_battery_levels(None, attempts=2, cancelled=lambda: cancelled)
