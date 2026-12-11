"""Batch 7 (batch7.py): sketch dimensions and relations, delete face, projected view, note
editing, delete configuration, pack and go."""

import os
import math
import pytest
from conftest import approx
from test_basic_features import make_block
from test_batch5 import _plain_drawing

pytestmark = pytest.mark.live


def test_sketch_dimensions_and_relations(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", 0, 0, 40, 20, unit="mm")
    r = s.data("add_sketch_dimension", [[20, 0]], 20, -10, value=50, unit="mm")
    assert r["value"] == 50 and not r["angular"], r
    s.do("add_sketch_dimension", [[0, 10]], -10, 10, value=30, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    assert approx(s.volume(), 50 * 30 * 10)

    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_circle", 0, 0, 5, unit="mm")
    s.do("draw_circle", 30, 0, 8, unit="mm")
    s.do("add_sketch_dimension", [[5, 0]], 0, 15, value=10, unit="mm")     # circle 1: dia 10
    s.do("add_sketch_relation", "equal", [[0, 5], [30, 8]], unit="mm")
    r = s.do("add_sketch_relation", "parallel", [[0, 5]], unit="mm", expect=False)
    assert not r["success"]
    s.do("extrude_sketch", 10, unit="mm")
    assert approx(s.volume(), 2 * math.pi * 25 * 10, rel=1e-6)


def test_delete_face(scratch):
    s = scratch
    make_block(s)
    s.do("add_hole", -30, 0, 20, -30, 0, 8, through_all=True, unit="mm")
    r = s.data("delete_face", [[-26, 0, 10]], unit="mm")        # the hole wall
    assert approx(r["volume_mm3"], 100000) and r["solid_bodies"] == 1, r


def test_projected_view_and_note(scratch):
    s = scratch
    views = _plain_drawing(s)
    s.do("delete_view", views[-1])
    r = s.data("add_projected_view", "left", view=views[0])
    assert r["view"] not in views, r
    s.do("add_drawing_note", "OLD", 20, 20, unit="mm")
    notes = s.data("list_drawing_items")["notes"]
    name = [n["name"] for n in notes if n.get("text") == "OLD"][0]
    assert s.data("edit_note", name, "NEW TEXT")["text"] == "NEW TEXT"


def test_delete_configuration(scratch):
    s = scratch
    make_block(s)
    first = s.data("list_configurations")["active"]
    s.do("add_configuration", "Alt")
    s.do("activate_configuration", "Alt")
    assert not s.do("delete_configuration", "Alt", expect=False)["success"]     # active one
    s.do("activate_configuration", first)
    r = s.data("delete_configuration", "Alt")
    assert r["configurations"] == [first], r


def test_pack_and_go(scratch):
    s = scratch
    make_block(s)
    a = s.save_as("A.SLDPRT")
    s.new_assembly()
    s.do("insert_component", a, 0, 0, 0, unit="mm")
    s.save_as("Asm.SLDASM")
    dest = s.path("packed")
    r = s.data("pack_and_go", dest, prefix="P_")
    assert len(r["files"]) == 2 and all(f.startswith("P_") for f in r["files"]), r
    assert r["references_outside"] == [], r
    assert all(os.path.getsize(os.path.join(dest, f)) > 0 for f in r["files"])
