"""create_detailed_drawing fixes: long vertical shafts drawn horizontal, D-flats dimensioned, THRU
counterbore callouts, thin-plate thickness text clear of its extension lines."""

import pytest
from conftest import _val
from test_basic_features import make_block

pytestmark = pytest.mark.live
IN = 25.4


def _dim_values(s):
    """{view: [values in mm]} from list_drawing_items (template in inches)."""
    out = {}
    for d in s.data("list_drawing_items")["dimensions"]:
        v = d["value"]
        if v.endswith("in"):
            out.setdefault(d["view"], []).append(round(float(v[:-2]) * IN, 1))
    return out


def _d_shaft(s, vertical):
    s.new_part()
    s.do("create_sketch", "Top" if vertical else "Right")
    s.do("draw_circle", 0, 0, 10, unit="mm")
    s.do("extrude_sketch", 150, unit="mm")
    s.do("create_sketch", "Front" if vertical else "Top")
    if vertical:
        s.do("draw_rectangle", 7, 100, 15, 160, unit="mm")
    else:
        s.do("draw_rectangle", 100, 7, 160, 15, unit="mm")
    s.do("cut_extrude", 0, through_all=True, both_directions=True, unit="mm")
    return s.save_as("dshaft.SLDPRT")


@pytest.mark.parametrize("vertical", [True, False])
def test_d_flat_shaft(scratch, vertical):
    s = scratch
    r = s.data("create_detailed_drawing", _d_shaft(s, vertical))
    assert r["part_type"] == "turned" and len(r["side_views"]) == 1, r
    items = s.data("list_drawing_items")
    views = {v["name"]: v for v in items["views"]}
    main = views[r["views"][0]]["outline_mm"]
    assert main[2] - main[0] > 3 * (main[3] - main[1]), main          # axis horizontal on the sheet
    vals = _dim_values(s)
    assert {150.0, 100.0} <= set(vals[r["views"][0]]) or {150.0, 50.0} <= set(vals[r["views"][0]]), vals
    end = r["views"][1]
    assert 7.0 in vals.get(end, []), vals                               # flat 7 mm from the centre


def test_thru_counterbore_and_thin_plate(scratch):
    s = scratch
    make_block(s, 100, 60, 3)
    s.do("hole_wizard", "counterbore", "M5", [[-30, 0, 3], [30, 0, 3]], end="through")
    r = s.data("create_detailed_drawing", s.save_as("plate.SLDPRT"))
    drw = s.doc
    views = s.a._views(drw)
    texts = []
    for v in views:
        d = v.GetFirstDisplayDimension5
        while d is not None:
            if d.GetType == 5:
                texts.append(d.GetText(3))
            d = d.GetNext5
    assert texts and all("THRU" in t and "<HOLE-DEPTH>" not in t.split("THRU")[0][-15:] for t in texts), texts
    side = [v for v in views if v.Name == r["views"][1]][0]
    o = side.GetOutline
    d = side.GetFirstDisplayDimension5
    pos = d.GetAnnotation.GetPosition
    assert pos[1] > o[3], (pos, o)                                     # thickness text above the plate, not between its arrows
