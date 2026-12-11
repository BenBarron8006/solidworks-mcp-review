"""Batch 1 (modeling2.py): cut sweep/loft, rib, draft, sketch slot/fillet/offset/text, bodies,
assembly edits. Measured against hand calculations on scratch parts."""

import math
import pytest
from conftest import approx

pytestmark = pytest.mark.live


def mid_block(s):
    """100 x 50 x 20 block centred on the origin (x +-50, y +-25, z +-10)."""
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -50, -25, 50, 25, unit="mm")
    s.do("extrude_sketch", 20, both_directions=True, unit="mm")
    assert approx(s.volume(), 100000)


def test_cut_sweep_bore(scratch):
    s = scratch
    mid_block(s)
    s.do("create_sketch", "Right")
    s.do("draw_circle", 0, 0, 3, unit="mm")
    s.do("exit_sketch")
    s.do("create_sketch", "Front")
    s.do("draw_line", 0, 0, 60, 0, unit="mm")
    s.do("exit_sketch")
    r = s.data("cut_sweep")
    assert approx(r["volume_mm3"], 100000 - math.pi * 9 * 50, rel=1e-4), r


def test_cut_loft_tapered_bore(scratch):
    s = scratch
    mid_block(s)
    s.do("create_sketch", "Right")
    s.do("draw_circle", 0, 0, 5, unit="mm")
    s.do("exit_sketch")
    s.do("create_ref_plane", "Right", 30, unit="mm")
    s.do("create_sketch", s.last("Plane"))
    s.do("draw_circle", 0, 0, 2, unit="mm")
    s.do("exit_sketch")
    r = s.data("cut_loft", count=2)
    frustum = math.pi * 30 / 3 * (25 + 10 + 4)
    assert approx(r["volume_mm3"], 100000 - frustum, rel=1e-3), r


def test_rib_in_inner_corner(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    pts = [(0, 0), (60, 0), (60, 5), (5, 5), (5, 60), (0, 60), (0, 0)]
    for a, b in zip(pts, pts[1:]):
        s.do("draw_line", *a, *b, unit="mm")
    s.do("extrude_sketch", 40, both_directions=True, unit="mm")
    v0 = s.volume()
    assert approx(v0, (60 * 5 + 55 * 5) * 40)
    s.do("create_sketch", "Front")
    s.do("draw_line", 5, 35, 35, 5, unit="mm")
    r = s.data("add_rib", 4, unit="mm")
    assert approx(r["volume_mm3"] - v0, 0.5 * 30 * 30 * 4, rel=1e-3), r


def test_draft_side_face(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -50, -25, 50, 25, unit="mm")
    s.do("extrude_sketch", 20, unit="mm")              # z 0..20
    r = s.data("add_draft", 5, [0, 0, 0], [[50, 0, 10]], unit="mm")
    wedge = 0.5 * 20 * (20 * math.tan(math.radians(5))) * 50
    assert approx(abs(r["volume_change_mm3"]), wedge, rel=1e-3), r


def test_slot_extrude(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_slot", -30, 0, 30, 0, 10, unit="mm")
    s.do("extrude_sketch", 5, unit="mm")
    assert approx(s.volume(), (60 * 10 + math.pi * 25) * 5, rel=1e-4)


def test_sketch_fillet_corner(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -20, -10, 20, 10, unit="mm")
    s.do("sketch_fillet", 20, 10, 5, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    assert approx(s.volume(), (800 - (1 - math.pi / 4) * 25) * 10, rel=1e-4)


def test_offset_ring(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_circle", 0, 0, 10, unit="mm")
    s.do("offset_sketch", 10, 0, 3, chain=True, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    v = s.volume()
    assert approx(v, math.pi * (13 ** 2 - 10 ** 2) * 10, rel=1e-4) or \
        approx(v, math.pi * (10 ** 2 - 7 ** 2) * 10, rel=1e-4), v


def test_engraved_text(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -50, -25, 50, 25, unit="mm")
    s.do("extrude_sketch", 20, unit="mm")
    s.do("create_sketch_on_face", 0, 0, 20, unit="mm")
    r = s.data("add_sketch_text", "MCP 42", -40, -5, 10, unit="mm")
    s.do("cut_extrude", 1, unit="mm")
    removed = 100000 - s.volume()
    # letter area: a few percent of the text box (60 x 10 mm), at 1 mm deep
    assert 20 < removed < 600, removed
    assert r["height_set"], r


def test_split_and_combine(scratch):
    s = scratch
    mid_block(s)
    r = s.data("split_body", "Right")
    assert len(r["bodies"]) == 2, r
    vols = sorted(b["volume_mm3"] for b in s.data("list_bodies")["bodies"])
    assert approx(vols[0], 50000, rel=1e-4) and approx(vols[1], 50000, rel=1e-4)
    r = s.data("combine_bodies", "add")
    assert r["bodies_after"] == 1 and approx(r["volume_mm3"], 100000)


def _mates(s):
    """Mate names inside the Mates folder (sub-features of the MateGroup)."""
    from conftest import _val
    out, f = [], _val(s.doc, "FirstFeature")
    while f is not None:
        if _val(f, "GetTypeName2") == "MateGroup":
            sub = _val(f, "GetFirstSubFeature")
            while sub is not None:
                out.append(sub.Name)
                sub = _val(sub, "GetNextSubFeature")
        f = _val(f, "GetNextFeature")
    return out


def test_assembly_edits(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -50, -25, 50, 25, unit="mm")
    s.do("extrude_sketch", 20, unit="mm")
    a = s.save_as("A.SLDPRT")
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -20, -20, 20, 20, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    b = s.save_as("B.SLDPRT")
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -10, -10, 10, 10, unit="mm")
    s.do("extrude_sketch", 10, unit="mm")
    c = s.save_as("C.SLDPRT")
    s.new_assembly()
    s.do("insert_component", a, 0, 0, 0, unit="mm")
    s.do("insert_component", b, 0, 0, 60, unit="mm")
    names = sorted((x["name"] for x in s.data("list_components")["components"]),
                   key=lambda n: not n.endswith("_A-1"))   # SolidWorks order is not guaranteed
    s.do("add_mate", "coincident", names[0], 0, 0, 20, names[1], 0, 0, 0, unit="mm")
    assert approx(s.volume(), 100000 + 16000)
    mate = _mates(s)
    assert mate, "no mate found in the Mates folder"
    r = s.data("suppress_feature", mate[-1], True)
    s.do("suppress_feature", mate[-1], False)
    s.do("suppress_component", names[1], True)
    assert approx(s.volume(), 100000)
    s.do("suppress_component", names[1], False)
    s.do("replace_component", names[1], c)
    assert approx(s.volume(), 100000 + 4000)
