"""Batch 6 (batch6.py): reference point, coordinate system, helix, sketch editing, bodies, feature
folders, rollback, drawing view display, sheets, delete view."""

import math
import pytest
from conftest import approx
from test_basic_features import make_block
from test_batch5 import _plain_drawing

pytestmark = pytest.mark.live


def test_ref_point_and_coordinate_system(scratch):
    s = scratch
    make_block(s)                                     # x -50..50, y -25..25, z 0..20
    r = s.data("create_ref_point", 0, 0, 20, unit="mm")
    assert r["point_mm"] == [0.0, 0.0, 20.0], r
    r = s.data("create_ref_point", 0, 25, 20, at="edge_midpoint", unit="mm")
    assert r["point_mm"] == [0.0, 25.0, 20.0], r
    s.do("add_hole", 30, 0, 20, 30, 0, 8, through_all=True, unit="mm")
    r = s.data("create_ref_point", 34, 0, 20, at="arc_center", unit="mm")
    assert r["point_mm"] == [30.0, 0.0, 20.0], r
    r = s.data("create_coordinate_system", 50, 25, 20, unit="mm")
    assert r["origin_mm"] == [50.0, 25.0, 20.0], r


def test_helix(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Top")
    s.do("draw_circle", 0, 0, 10, unit="mm")
    r = s.data("create_helix", 5, 4, unit="mm")
    assert "rebuild_error_code" not in r, r
    assert any(t == "Helix" for _, t in s.features()), s.features()


def test_sketch_editing(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_line", 10, 0, 10, 20, unit="mm")
    s.do("draw_centerline", 0, -30, 0, 30, unit="mm")
    assert s.data("mirror_sketch", [[10, 10]], [0, 5], unit="mm")["added"] >= 1
    s.do("sketch_point", 5, 5, unit="mm")
    s.do("toggle_construction", 10, 10, unit="mm")
    s.do("draw_circle", 30, 0, 3, unit="mm")
    assert s.data("sketch_linear_pattern", [[33, 0]], 3, 10, unit="mm")["added"] == 2
    s.do("draw_line", -40, -10, -40, 10, unit="mm")
    s.do("draw_line", -50, 0, -30, 0, unit="mm")
    s.do("trim_sketch", -35, 0, unit="mm")
    # the three circles extrude; the construction line, mirrored line and trimmed lines are open
    s.do("toggle_construction", -10, 10, unit="mm")
    s.do("toggle_construction", -40, 5, unit="mm")
    s.do("toggle_construction", -45, 0, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    assert approx(s.volume(), 3 * math.pi * 9 * 10, rel=1e-6)


def test_convert_face_edges(scratch):
    s = scratch
    make_block(s)
    s.do("add_hole", -30, 0, 20, -30, 0, 8, through_all=True, unit="mm")
    v0 = s.volume()
    s.do("create_sketch_on_face", 0, 0, 20, unit="mm")
    assert s.data("convert_face_edges", 0, 0, 20, unit="mm")["added"] >= 5
    s.do("extrude_sketch", 5, unit="mm")
    assert approx(s.volume() - v0, (100 * 50 - math.pi * 16) * 5, rel=1e-4)


def test_bodies_move_copy_delete(scratch):
    s = scratch
    make_block(s)
    r = s.data("move_copy_body", 0, dz=50, copy=True, unit="mm")
    assert r["bodies_after"] == 2 and approx(r["volume_mm3"], 200000), r
    r = s.data("delete_body", 1)
    assert r["bodies_after"] == 1 and approx(r["volume_mm3"], 100000), r
    r = s.data("move_copy_body", 0, dx=10, unit="mm")
    assert r["bounding_box_mm"]["min"][0] == -40.0, r


def test_folder_and_rollback(scratch):
    s = scratch
    make_block(s)
    ext = s.last("Boss-Extrude")
    s.do("create_ref_plane", "Top", 10, unit="mm")
    p1 = s.last("Plane")
    s.do("create_ref_plane", "Right", 15, unit="mm")
    p2 = s.last("Plane")
    r = s.data("create_feature_folder", [p1, p2], "Refs")
    assert r["folder"] == "Refs" and sorted(r["features"]) == sorted([p1, p2]), r
    r = s.data("set_rollback", ext, "before")
    assert not r.get("volume_mm3"), r
    r = s.data("set_rollback")
    assert approx(r["volume_mm3"], 100000), r


def test_drawing_display_sheets_delete_view(scratch):
    s = scratch
    views = _plain_drawing(s)
    s.do("set_view_display_mode", "shaded_edges", view=views[0])
    r = s.data("list_sheets")
    assert len(r["sheets"]) == 1 and r["active"] == r["sheets"][0], r
    s.do("rename_sheet", "Main")
    assert s.data("list_sheets")["sheets"] == ["Main"]
    r = s.data("delete_view", views[-1])
    assert views[-1] not in r["views"] and len(r["views"]) == len(views) - 1, r
