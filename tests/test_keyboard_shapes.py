from zmk_dongle_battery.keyboard_shapes import SHAPES


def test_outlines_fit_their_half_board_bounds():
    for profile, shape in SHAPES.items():
        aspect = shape["aspect"]
        for side in ("left", "right"):
            for x, y in shape[side]:
                assert 0 <= x <= 1, (profile, side, x)
                assert 0 <= y <= aspect, (profile, side, y, aspect)
