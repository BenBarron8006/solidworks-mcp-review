"""Holes, parameters, materials, sketch status, export, drawings: measured on scratch parts."""

import math
import os
import pytest
from conftest import approx, _val
from test_basic_features import make_block

pytestmark = pytest.mark.live


def test_plain_and_counterbored_hole(scratch):
    s = scratch
    make_block(s)  # top face z=20
    v0 = s.volume()
    s.do("add_hole", 0, 20, 20, -30, 0, 8, through_all=True, unit="mm")
    v1 = s.volume()
    assert approx(v1, v0 - math.pi * 4 ** 2 * 20)
    s.do("add_hole", 0, 20, 20, 30, 0, 6, through_all=True, cbore_diameter=11, cbore_depth=6, unit="mm")
    expect = v1 - math.pi * 3 ** 2 * 20 - math.pi * (5.5 ** 2 - 3 ** 2) * 6
    assert approx(s.volume(), expect)


def test_hole_wizard_clearance_count(scratch):
    s = scratch
    make_block(s)
    v0 = s.volume()
    locs = [[-30, -10, 20], [0, -10, 20], [30, -10, 20], [0, 10, 20]]
    r = s.do("hole_wizard", "drill", "6", locs, end="through")
    hw = [n for n, t in s.features() if t == "HoleWzd"]
    assert len(hw) == 1
    # 4 through holes of 6 mm drill
    assert approx(s.volume(), v0 - 4 * math.pi * 3 ** 2 * 20, rel=1e-3)
    # each hole leaves one cylindrical face
    body = s.doc.GetBodies2(0, True)[0]
    faces = _val(body, "GetFaces")
    cyl = [f for f in faces if _val(_val(f, "GetSurface"), "IsCylinder")]
    assert len(cyl) == 4


def test_hole_wizard_tapped_blind(scratch):
    s = scratch
    make_block(s, d=30)
    v0 = s.volume()
    s.do("hole_wizard", "tapped", "M6", [[0, 0, 30]], end="blind", depth=12)
    v = s.volume()
    assert v < v0
    # tap drill for M6 is 5 mm; thread 12 deep + drill overrun: removed volume must be at least a 5 mm x 12 mm hole
    assert v0 - v >= math.pi * 2.5 ** 2 * 12 * 0.99
    assert v0 - v <= math.pi * 3.0 ** 2 * 30


def test_set_dimension_changes_volume(scratch):
    s = scratch
    make_block(s)
    dims = s.data("list_dimensions")
    names = [d["name"] for d in dims["dimensions"]]
    depth = [n for n in names if n.endswith("@Boss-Extrude1")]
    assert depth, names
    s.do("set_dimension", depth[0], 35)
    assert approx(s.volume(), 100 * 50 * 35)


def test_global_variable_equation(scratch):
    s = scratch
    make_block(s)
    s.do("set_equation", "Thick", "12mm")  # unit given: the test template may be inch
    s.do("set_equation", "D1@Boss-Extrude1", '"Thick" * 2')
    eq = s.data("list_equations")
    assert any("Thick" in str(e) for e in eq.get("equations", eq.get("items", [eq])))
    assert approx(s.volume(), 100 * 50 * 24)


def test_material_mass(scratch):
    s = scratch
    make_block(s)
    s.do("set_material", "6061 Alloy")
    m = s.mass()
    assert approx(m["density_kg_m3"], 2700, rel=1e-3)
    assert approx(m["mass_g"], 100 * 50 * 20 * 1e-9 * 2700 * 1000, rel=1e-3)
    assert "6061" in m.get("material", "")


def test_sketch_fully_defined_status(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -20, -10, 20, 10, unit="mm")
    s.do("fully_define_sketch")
    s.do("extrude_sketch", 5, unit="mm")
    rows = s.data("check_fully_defined")["sketches"]
    assert rows, rows
    status = str(rows[0]).lower()
    assert "fully" in status, rows


def test_export_formats(scratch):
    s = scratch
    make_block(s)
    s.save_as("block.SLDPRT")
    for ext in ("STEP", "STL", "x_t"):
        p = s.path(f"block.{ext}")
        s.do("export_file", p)
        assert os.path.getsize(p) > 500, ext


def test_snapshot_compare_detects_change(scratch):
    s = scratch
    make_block(s)
    s.do("snapshot_model", "before", capture=False)
    s.do("select_edge", 50, 25, 10, unit="mm")
    s.do("fillet_edges", 5, unit="mm")
    r = s.do("compare_to_snapshot", "before", capture=False)
    txt = str(r).lower()
    assert "fillet" in txt and "volume" in txt


def test_detailed_drawing_has_views(scratch):
    s = scratch
    make_block(s)
    s.do("add_hole", 0, 20, 20, -30, 0, 8, through_all=True, unit="mm")
    part_path = s.save_as("plate.SLDPRT")
    r = s.do("create_detailed_drawing", part_path, notes="LIVE TEST")
    drw = s.app.ActiveDoc
    assert _val(drw, "GetType") == 3
    import win32com.client
    views = [win32com.client.Dispatch(v) for sheet in (_val(drw, "GetViews") or [])
             for v in (sheet or [])[1:]]  # [0] of each sheet is the sheet itself
    assert len(views) >= 2, len(views)
    dims = sum(_val(v, "GetDimensionCount") or 0 for v in views)
    assert dims >= 3, dims
    pdf = s.path("plate.PDF")
    s.do("export_file", pdf)
    assert os.path.getsize(pdf) > 2000
