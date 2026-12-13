from zmk_dongle_battery.keyboard_shapes import SHAPES


def test_outlines_and_key_centers_fit_their_half_board_bounds():
    for profile, shape in SHAPES.items():
        aspect = shape["aspect"]
        for side in ("left", "right"):
            for x, y in shape[side]:
                assert 0 <= x <= 1, (profile, side, x)
                assert 0 <= y <= aspect, (profile, side, y, aspect)
        for row in shape["rows"]:
            for x, y in row:
                assert 0 <= x <= 1, (profile, x)
                assert 0 <= y <= aspect, (profile, y, aspect)
