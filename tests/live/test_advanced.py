"""Sweep, loft, spline, configurations and sheet metal (advanced.py), measured on scratch parts.
Test ideas follow hjbaard/SolidWorks-MCP's volume-vs-hand-calculation tests (MIT)."""

import math
import pytest
from conftest import approx, _val

pytestmark = pytest.mark.live


def test_round_sweep_along_bent_path(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    # L path: 100 straight, 90 deg arc R20, 60 straight
    s.do("draw_line", 0, 0, 100, 0, unit="mm")
    s.do("draw_arc_center", 100, 20, 20, -90, 0, unit="mm")
    s.do("draw_line", 120, 20, 120, 80, unit="mm")
    s.do("exit_sketch")
    r = s.data("sweep", diameter=10, unit="mm")
    path_len = 100 + math.pi / 2 * 20 + 60
    assert approx(r["volume_mm3"], math.pi * 5 ** 2 * path_len, rel=1e-3), r
    assert approx(s.volume(), r["volume_mm3"], rel=1e-6)


def test_profile_sweep_along_spline(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Right")
    s.do("draw_rectangle", -4, -3, 4, 3, unit="mm")   # 8 x 6 profile around the origin
    s.do("exit_sketch")
    s.do("create_sketch", "Front")
    s.do("draw_line", 0, 0, 80, 0, unit="mm")          # straight path along +X, perpendicular to Right
    s.do("exit_sketch")
    r = s.data("sweep", unit="mm")
    assert approx(r["volume_mm3"], 8 * 6 * 80, rel=1e-4), r


def test_spline_drawn(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    r = s.data("draw_spline", [[0, 0], [30, 10], [60, 0]], unit="mm")
    assert r["length_mm"] > 60


def test_loft_frustum(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Top")
    s.do("draw_circle", 0, 0, 20, unit="mm")
    s.do("exit_sketch")
    s.do("create_ref_plane", "Top", 50, unit="mm")
    s.do("create_sketch", s.last("Plane"))
    s.do("draw_circle", 0, 0, 10, unit="mm")
    s.do("exit_sketch")
    r = s.data("loft", count=2)
    frustum = math.pi * 50 / 3 * (20 ** 2 + 20 * 10 + 10 ** 2)
    assert approx(r["volume_mm3"], frustum, rel=1e-3), r


def test_loft_square_to_square(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Top")
    s.do("draw_rectangle", -20, -20, 20, 20, unit="mm")
    s.do("exit_sketch")
    s.do("create_ref_plane", "Top", 30, unit="mm")
    s.do("create_sketch", s.last("Plane"))
    s.do("draw_rectangle", -10, -10, 10, 10, unit="mm")
    s.do("exit_sketch")
    r = s.data("loft", count=2)
    # square frustum (ruled): h/3 (A1 + A2 + sqrt(A1 A2))
    v = 30 / 3 * (40 * 40 + 20 * 20 + 40 * 20)
    assert approx(r["volume_mm3"], v, rel=1e-3), r


def test_configurations_suppress(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -50, -25, 50, 25, unit="mm")
    s.do("extrude_sketch", 20, unit="mm")
    s.do("create_sketch_on_face", 0, 0, 20, unit="mm")
    s.do("draw_circle", 0, 0, 10, unit="mm")
    s.do("cut_extrude", through_all=True, unit="mm")
    cut = s.last("Cut-Extrude")
    first = s.data("list_configurations")["active"]
    s.do("add_configuration", "NoHole")
    r = s.data("suppress_feature", cut, True)
    assert approx(r["volume_mm3"], 100 * 50 * 20)
    r = s.data("activate_configuration", first)
    assert approx(r["volume_mm3"], 100 * 50 * 20 - math.pi * 100 * 20)
    r = s.data("activate_configuration", "NoHole")
    assert approx(r["volume_mm3"], 100 * 50 * 20)
    assert set(s.data("list_configurations")["configurations"]) >= {first, "NoHole"}


def _plate(s):
    s.new_part()
    s.do("create_sketch", "Top")
    s.do("draw_rectangle", 0, 0, 100, 60, unit="mm")
    s.do("exit_sketch")
    r = s.data("create_base_flange", 2, 2, 0.5, unit="mm")
    assert approx(r["volume_mm3"], 100 * 60 * 2, rel=1e-4), r
    return r


def test_sheet_metal_base_flange(scratch):
    r = _plate(scratch)
    assert sorted(r["bounding_box_mm"]["size"])[0] == pytest.approx(2, abs=1e-3)


def test_sheet_metal_edge_flange_and_flat(scratch):
    s = scratch
    bb = _plate(s)["bounding_box_mm"]
    # the x=100 edge on the top face of the plate (Top-plane sketch: the plate's thickness is along Y)
    zmid = (bb["min"][2] + bb["max"][2]) / 2
    r = s.data("add_edge_flange", 100, bb["max"][1], zmid, 30, unit="mm")
    assert r["volume_mm3"] > 100 * 60 * 2 + 0.8 * 25 * 60 * 2, r
    flat = s.data("set_flat_pattern", True)
    size = sorted(flat["bounding_box_mm"]["size"])
    # blank = plate + flange: the long side grows by about the flange length (bend allowance aside)
    assert size[0] == pytest.approx(2, abs=1e-3)
    assert 125 < size[2] < 135 and approx(size[1], 60), flat
    folded = s.data("set_flat_pattern", False)
    assert sorted(folded["bounding_box_mm"]["size"])[2] < 110
