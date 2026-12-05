"""Screens with different scaling (decision 117): Excel reports positions with the scaling it
started under. Live case, 2026-12-05: a 100% 2560x1440 monitor next to a 125% laptop screen;
Excel said H2 was at x 751, it was at x 601, so every ring landed ~25% right and down."""
from gnomon.platform.win import scale_rect


def test_live_case_maps_onto_the_cell():
    # Excel at 120 dpi (its start), window on the 96 dpi monitor at (0, 0): factor 0.8
    assert scale_rect((751, 378, 841, 401), (0, 0), 96 / 120) == (601, 302, 673, 321)


def test_scales_about_the_monitor_origin():
    # a monitor to the left keeps its top-left under scaling; only the offset inside it scales
    assert scale_rect((-1920 + 500, 100, -1920 + 600, 200), (-1920, 0), 1.25) == (-1295, 125, -1170, 250)


def test_same_scaling_changes_nothing():
    r = (33, 349, 123, 378)
    assert scale_rect(r, (0, 0), 1.0) == r
