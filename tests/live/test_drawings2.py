"""Batch 2 (drawings2.py): detail/break/auxiliary/broken-out views, sheets, custom properties,
hole and revision tables, center marks, weld symbols, export pack. Scratch parts and drawings only."""

import os
import pytest
from conftest import approx
from test_basic_features import make_block

pytestmark = pytest.mark.live


def _plate_drawing(s, holes=((-30, 0),)):
    make_block(s)                                    # 100 x 50 x 20, z 0..20
    for hx, hy in holes:
        s.do("add_hole", hx, hy, 20, hx, hy, 8, through_all=True, unit="mm")
    part = s.save_as("plate.SLDPRT")
    s.do("create_detailed_drawing", part)
    items = s.data("list_drawing_items")
    views = [v["name"] if isinstance(v, dict) else v for v in items.get("views", [])]
    assert views, items
    return views


def _first_ok(s, views, method, *args, **kw):
    last = None
    for v in views:
        r = s.do(method, *args, view=v, expect=False, **kw)
        if r["success"]:
            return r
        last = r
    raise AssertionError(last)


def test_detail_aux_broken_out(scratch):
    s = scratch
    views = _plate_drawing(s)
    r = _first_ok(s, views, "add_detail_view", -30, 0, 20, 10, 60, 60, scale=2, label="D", unit="mm")
    assert approx(r["data"]["scale"], 2.0), r
    r = _first_ok(s, views, "add_auxiliary_view", 50, 0, 10, 230, 60, label="E", unit="mm")
    assert r["data"]["view"], r
    r = _first_ok(s, views, "add_broken_out_section", -30, 0, 20, 8, 10, unit="mm")
    assert r["success"]


def test_custom_properties_and_sheets(scratch):
    s = scratch
    make_block(s)
    r = s.data("set_custom_properties", {"PartNo": "MCP-001", "Finish": "Anodize"})
    assert r["properties"]["PartNo"]["value"] == "MCP-001", r
    assert s.data("get_custom_properties")["properties"]["Finish"]["value"] == "Anodize"
    part = s.save_as("props.SLDPRT")
    s.do("create_detailed_drawing", part)
    r = s.data("activate_sheet", "Sheet1")
    assert "Sheet1" in r["sheets"], r
    assert not s.do("activate_sheet", "NoSuchSheet", expect=False)["success"]


def test_hole_table_lists_holes(scratch):
    s = scratch
    views = _plate_drawing(s, holes=((-30, 0), (0, 10), (30, -10)))
    r = _first_ok(s, views, "add_hole_table", -50, -25, 20, 20, 60, unit="mm")
    rows = r["data"]["rows"]
    body = [row for row in rows if any(c.strip() in ("A1", "A2", "A3", "A") for c in row)]
    assert len(body) >= 3 or len(rows) >= 4, rows
    assert any("8" in c for row in rows for c in row), rows
    assert r["data"].get("selection_failed") == [], r["data"].get("selection_failed")   # PR 10 check 6


def test_revision_table_center_marks_weld(scratch):
    s = scratch
    views = _plate_drawing(s, holes=((-30, 0), (30, 0)))
    r = s.data("add_revision_table")
    assert r is not None
    # create_detailed_drawing already marks every hole, so a second pass adds none
    marks = sum(len(s.a._dc_center_marks(v)) for v in s.a._views(s.doc))
    assert marks >= 2, marks
    r = _first_ok(s, views, "add_center_marks")
    assert r["data"]["count"] == 0, r
    r = _first_ok(s, views, "add_weld_symbol", 50, 0, 20, symbol="fillet", size="5", unit="mm")
    assert r["data"]["code"] == "FILL"
    bad = s.do("add_weld_symbol", 50, 0, 20, symbol="glue", expect=False)
    assert not bad["success"]


def test_export_pack(scratch):
    s = scratch
    _plate_drawing(s)
    folder = os.path.join(str(s.out), "pack")
    files = s.data("export_pack", folder, name="plate")["files"]
    exts = sorted(os.path.splitext(f["path"])[1] for f in files)
    assert exts == [".DXF", ".PDF", ".STEP"], files
    assert all(f["bytes"] > 1000 for f in files), files
