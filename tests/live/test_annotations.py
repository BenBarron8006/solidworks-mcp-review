"""GD&T, datum tags and surface finish on a drawing of a scratch part (annotations.py)."""

import pytest
from conftest import _val
from test_basic_features import make_block

pytestmark = pytest.mark.live


def _drawing(s):
    make_block(s)
    s.do("add_hole", 0, 20, 20, -30, 0, 8, through_all=True, unit="mm")
    part = s.save_as("plate.SLDPRT")
    s.do("create_detailed_drawing", part)
    items = s.data("list_drawing_items")
    views = [v["name"] if isinstance(v, dict) else v for v in items.get("views", [])]
    assert views, items
    return items, views


def _try_views(s, views, method, *args, **kw):
    last = None
    for v in views:
        r = s.do(method, *args, view=v, expect=False, **kw)
        if r["success"]:
            return r
        last = r
    raise AssertionError(last)


def test_datum_gtol_surface_finish(scratch):
    s = scratch
    items, views = _drawing(s)
    # bottom face edge of the plate (z=0 face, y=-25 edge) as datum A
    r = _try_views(s, views, "add_datum_tag", "A", leader_x=0, leader_y=-25, leader_z=0, x=60, y=40, unit="mm")
    assert r["data"]["label"] == "A"
    _try_views(s, views, "add_datum_tag", "B", leader_x=-50, leader_y=25, leader_z=10, x=40, y=60, unit="mm")
    r = s.data("add_gtol", "flatness", 0.05, x=120, y=150)
    assert r["tolerance"] == "0.05"
    r = s.data("add_gtol", "position", 0.1, x=120, y=140, datums=["A", "B"], diameter_zone=True,
               material_condition="mmc")
    assert r["datums"] == ["A", "B"]
    r = _try_views(s, views, "add_surface_finish", leader_x=0, leader_y=25, leader_z=20, x=150, y=120,
                   roughness="1.6", unit="mm")
    assert r["success"]
    bad = s.do("add_gtol", "position", 0.1, x=1, y=1, expect=False)
    assert not bad["success"] and "datum" in bad["message"]
    pdf = s.path("annotated.PDF")
    s.do("export_file", pdf)
