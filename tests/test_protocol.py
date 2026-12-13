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
