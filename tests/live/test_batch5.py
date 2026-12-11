"""Batch 5 (batch5.py): view scale, model dimensions, ordinate dimensions, table cells, feature
reorder, mates list, moving components, ellipse, offset pocket, colours."""

import math
import pytest
from conftest import approx
from test_basic_features import make_block
from test_drawings2 import _first_ok, _plate_drawing
from test_modeling2 import _mates

pytestmark = pytest.mark.live


def _plain_drawing(s):
    make_block(s)
    s.do("add_hole", -30, 0, 20, -30, 0, 8, through_all=True, unit="mm")
    part = s.save_as("plate.SLDPRT")
    s.do("create_drawing", part, insert_dimensions=False)
    items = s.data("list_drawing_items")
    return [v["name"] if isinstance(v, dict) else v for v in items.get("views", [])]


def test_view_scale(scratch):
    s = scratch
    views = _plain_drawing(s)
    r = s.data("set_view_scale", 0.5, view=views[0])
    assert approx(r["scale"], 0.5), r


def test_ordinate_dimensions(scratch):
    s = scratch
    views = _plain_drawing(s)
    # left edge, hole edge, right edge of the +Z face (model points on visible edges)
    r = _first_ok(s, views, "add_ordinate_dimensions", [[-50, 0, 20], [-26, 0, 20], [50, 0, 20]],
                  60, 40, direction="horizontal", unit="mm")
    assert r["data"]["added"] >= 2, r


def test_table_cells(scratch):
    s = scratch
    views = _plate_drawing(s, holes=((-30, 0), (30, 0)))
    _first_ok(s, views, "add_hole_table", -50, -25, 20, 20, 60, unit="mm")
    tables = s.data("list_tables")["tables"]
    hole = [t for t in tables if t["type"] == "hole"]
    assert hole, tables
    r = s.data("set_table_cell", hole[0]["index"], 0, 0, "TAG")
    assert r["text"] == "TAG"
    assert s.data("list_tables")["tables"][hole[0]["index"]]["rows"][0][0] == "TAG"


def test_reorder_feature(scratch):
    s = scratch
    make_block(s)
    s.do("create_ref_plane", "Top", 10, unit="mm")
    p1 = s.last("Plane")
    s.do("create_ref_plane", "Right", 15, unit="mm")
    p2 = s.last("Plane")
    r = s.data("reorder_feature", p2, p1, "before")
    names = [n for n, _ in s.features()]
    assert names.index(p2) == names.index(p1) - 1, (r, names)
    assert not s.do("reorder_feature", "NoSuch", p1, "before", expect=False)["success"]


def test_move_component_mates_and_colour(scratch):
    s = scratch
    make_block(s)                                    # 100 x 50 x 20 centred in x, y
    r = s.data("set_appearance", [255, 0, 0])
    assert r["rgb"] == [255, 0, 0], r
    a = s.save_as("A.SLDPRT")
    s.new_assembly()
    s.do("insert_component", a, 0, 0, 0, unit="mm")
    s.do("insert_component", a, 0, 0, 100, unit="mm")
    names = sorted(c["name"] for c in s.data("list_components")["components"])
    r0 = s.data("check_interference")
    assert not (r0.get("interferences") or r0.get("pairs")), r0
    # turn the second copy 90 degrees about Z on top of the first: overlap 50 x 50 x 20
    # insert_component centres the part's box on the point, so read where A-1 really is
    a1 = [c for c in s.doc.GetComponents(True) if c.Name2 == names[0]][0]
    z1 = round(list(a1.Transform2.ArrayData)[11] * 1000, 4)
    r = s.data("move_component", names[1], 0, 0, z1, rz=90, unit="mm")
    assert r["position_mm"] == [0.0, 0.0, z1], r
    r = s.data("check_interference")
    inter = r.get("interferences") or r.get("pairs") or []
    assert len(inter) == 1 and approx(inter[0]["volume_mm3"], 50 * 50 * 20, rel=1e-3), inter
    s.do("move_component", names[1], 0, 0, z1 + 40, unit="mm")
    s.do("add_mate", "coincident", names[0], 0, 0, 20, names[1], 0, 0, 0, unit="mm")
    mates = s.data("list_mates")["mates"]
    assert [m["type"] for m in mates] == ["coincident"], mates
    r = s.data("set_appearance", [0, 0, 255], component=names[1])
    assert r["rgb"] == [0, 0, 255], r


def test_ellipse_and_offset_pocket(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_ellipse", 0, 0, 20, 10, angle=30, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    assert approx(s.volume(), math.pi * 20 * 10 * 10, rel=1e-3)   # elliptic surfaces: ~0.02 % mass-property error
    make_block(s)
    r = s.data("cut_offset_pocket", 0, 0, 20, 5, 10, unit="mm")
    assert approx(r["volume_removed_mm3"], 90 * 40 * 10, rel=1e-4), r
