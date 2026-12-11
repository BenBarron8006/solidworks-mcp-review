"""Core part modeling: sketches, extrude, cut, revolve, fillet, chamfer, shell, patterns, mirror.
Every test checks the measured solid against a hand calculation."""

import math
import pytest
from conftest import approx

pytestmark = pytest.mark.live


def make_block(s, w=100.0, h=50.0, d=20.0, plane="Front"):
    s.new_part()
    s.do("create_sketch", plane)
    s.do("draw_rectangle", -w / 2, -h / 2, w / 2, h / 2, unit="mm")
    s.do("extrude_sketch", d, unit="mm")


def test_block_extrude(scratch):
    make_block(scratch)
    m = scratch.mass()
    assert approx(m["volume"], 100 * 50 * 20)
    assert approx(m["surface_area"], 2 * (100 * 50 + 100 * 20 + 50 * 20))
    size = sorted(m["bounding_box"]["size"])
    assert approx(size[0], 20) and approx(size[1], 50) and approx(size[2], 100)
    assert scratch.rebuild_errors() == []


def test_midplane_extrude_and_cut_through(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Top")
    s.do("draw_rectangle", -40, -30, 40, 30, unit="mm")
    s.do("extrude_sketch", 10, both_directions=True, unit="mm")
    v0 = s.volume()
    bb = s.mass()["bounding_box"]
    # both_directions extrudes the full depth each way? record which, then the cut must match
    t = round(bb["size"][1], 6)
    assert approx(v0, 80 * 60 * t)
    s.do("create_sketch", "Top")
    s.do("draw_circle", 0, 0, 10, unit="mm")
    s.do("cut_extrude", through_all=True, both_directions=True, unit="mm")
    assert approx(s.volume(), v0 - math.pi * 10 ** 2 * t)


def test_cylinder_and_blind_cut(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_circle", 0, 0, 25, unit="mm")
    s.do("extrude_sketch", 40, unit="mm")
    assert approx(s.volume(), math.pi * 25 ** 2 * 40)
    s.do("create_sketch_on_face", 0, 0, 40, unit="mm")
    s.do("draw_circle", 0, 0, 10, unit="mm")
    s.do("cut_extrude", 15, unit="mm")
    assert approx(s.volume(), math.pi * 25 ** 2 * 40 - math.pi * 10 ** 2 * 15)


def test_revolve_ring(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_centerline", 0, -50, 0, 50, unit="mm")
    s.do("draw_rectangle", 20, 0, 30, 10, unit="mm")
    s.do("revolve_sketch", 360)
    assert approx(s.volume(), math.pi * (30 ** 2 - 20 ** 2) * 10)


def test_polygon_prism(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_polygon", 0, 0, 20, 6, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    # radius is either circumscribed or inscribed: accept the one the tool documents
    a_circ = 3 * math.sqrt(3) / 2 * 20 ** 2
    a_insc = 2 * math.sqrt(3) * 20 ** 2
    v = s.volume()
    assert approx(v, a_circ * 10) or approx(v, a_insc * 10), v


def test_fillet_one_edge(scratch):
    s = scratch
    make_block(s)  # x +-50, y +-25, z 0..20
    v0 = s.volume()
    s.do("select_edge", 50, 25, 10, unit="mm")  # vertical edge, length 20
    s.do("fillet_edges", 5, unit="mm")
    assert approx(s.volume(), v0 - (1 - math.pi / 4) * 5 ** 2 * 20)


def test_chamfer_one_edge(scratch):
    s = scratch
    make_block(s)
    v0 = s.volume()
    s.do("select_edge", 0, 25, 20, unit="mm")  # top long edge, length 100
    s.do("chamfer_edges", 3, unit="mm")
    assert approx(s.volume(), v0 - 0.5 * 3 * 3 * 100)


def test_shell_open_top(scratch):
    s = scratch
    make_block(s)
    s.do("select_face", 0, 0, 20, unit="mm")
    s.do("shell", 2, unit="mm")
    inner = (100 - 4) * (50 - 4) * (20 - 2)
    assert approx(s.volume(), 100 * 50 * 20 - inner)


def test_linear_pattern_holes(scratch):
    s = scratch
    make_block(s)
    s.do("create_sketch_on_face", 0, 0, 20, unit="mm")
    s.do("draw_circle", -40, 0, 4, unit="mm")
    s.do("cut_extrude", through_all=True, unit="mm")
    cut = s.last("Cut-Extrude")
    v1 = s.volume()
    s.do("linear_pattern", [cut], 5, 20, 0, -25, 20, unit="mm")
    assert approx(s.volume(), v1 - 4 * math.pi * 4 ** 2 * 20)


def test_mirror_boss(scratch):
    s = scratch
    make_block(s)
    s.do("create_sketch_on_face", 0, 0, 20, unit="mm")
    s.do("draw_circle", 30, 0, 5, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    boss = s.last("Boss-Extrude")
    s.do("mirror_features", [boss], "Right")
    assert approx(s.volume(), 100 * 50 * 20 + 2 * math.pi * 25 * 10)


def test_circular_pattern(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Top")
    s.do("draw_circle", 0, 0, 40, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    s.do("create_sketch", "Top")
    s.do("draw_circle", 30, 0, 4, unit="mm")
    s.do("cut_extrude", through_all=True, both_directions=True, unit="mm")
    cut = s.last("Cut-Extrude")
    s.do("create_axis", "Front", "Right")
    axis = s.last("Axis")
    s.do("circular_pattern", [cut], 6, axis)
    assert approx(s.volume(), math.pi * 40 ** 2 * 10 - 6 * math.pi * 16 * 10)


def test_ref_plane_offset_extrude(scratch):
    s = scratch
    s.new_part()
    s.do("create_ref_plane", "Top", 30, unit="mm")
    plane = s.last("Plane")
    s.do("create_sketch", plane)
    s.do("draw_rectangle", -10, -10, 10, 10, unit="mm")
    s.do("extrude_sketch", 5, unit="mm")
    m = s.mass()
    assert approx(m["volume"], 20 * 20 * 5)
    assert approx(m["center_of_mass"][1], 32.5) or approx(m["center_of_mass"][1], 27.5)
