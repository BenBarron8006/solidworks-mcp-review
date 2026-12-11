"""Drawing rule check and fix loop: a clean generated drawing scores 100; a deliberately broken one
is caught item by item and fix_drawing brings it back."""

import pytest
from test_basic_features import make_block

pytestmark = pytest.mark.live


def _plate(s):
    make_block(s, 100, 60, 8)
    s.do("hole_wizard", "counterbore", "M5", [[-30, 0, 8], [30, 0, 8]], end="through")
    s.do("create_detailed_drawing", s.save_as("plate.SLDPRT"), dimension_style="ordinate")


def test_check_and_fix(scratch):
    s = scratch
    _plate(s)
    r = s.data("check_drawing")
    assert r["score"] == 100 and not r["issues"], r       # create_detailed_drawing already added centre marks
    assert any("DrawnBy" in i["message"] for i in r["reminders"])
    drw = s.doc
    dims = [i for i in s.a._dc_items(drw) if i["kind"] == "dimension"]
    callout = [d for d in dims if d["type"] == 5][0]
    thick = dims[-1]
    p = callout["ann"].GetPosition
    thick["ann"].SetPosition2(p[0] + 0.001, p[1], 0)            # thickness text onto the hole callout
    vert = [d for d in dims if d["type"] == 1 and abs(d["boxes"][0][2] - d["boxes"][0][0]) >
            abs(d["boxes"][0][3] - d["boxes"][0][1])][0]          # a horizontal-text (vertical) ordinate
    vert["ann"].SetPosition2(0.29, vert["ann"].GetPosition[1], 0)  # off the sheet, on the wrong side
    drw.GraphicsRedraw2()
    r = s.data("check_drawing")
    kinds = r["counts"]
    assert r["score"] < 80 and kinds.get("text_overlap") and kinds.get("off_sheet") \
        and kinds.get("line_over_part"), r
    r = s.data("fix_drawing", passes=3)
    assert r["score"] == 100 and not r["issues"], r
    assert r["scores"][0] < r["scores"][-1]


def test_missing_and_duplicate(scratch):
    s = scratch
    _plate(s)
    drw = s.doc
    # delete the hole callout: the hole size is no longer shown
    callout = [i for i in s.a._dc_items(drw) if i["kind"] == "dimension" and i["type"] == 5][0]
    s.do("delete_drawing_item", callout["name"])
    r = s.data("check_drawing")
    assert r["counts"].get("missing_hole"), r


def test_center_marks(scratch):
    s = scratch
    make_block(s, 100, 60, 8)
    s.do("hole_wizard", "counterbore", "M5", [[-30, 0, 8], [30, 0, 8]], end="through")
    r = s.do("create_detailed_drawing", s.save_as("plate.SLDPRT"), check=False, dimension_style="ordinate")
    assert "check" not in r["data"]
    drw = s.doc
    for v in s.a._views(drw):                      # remove any centre marks SolidWorks put in itself
        for a in (v.GetAnnotations or []):
            if a.GetType == 13:
                a.Select2(True, 0)
    drw.EditDelete()
    r = s.data("check_drawing")
    assert r["counts"].get("no_center_mark"), r
    r = s.data("fix_drawing")
    assert r["center_marks_added"] and r["score"] == 100, r
    assert s.data("add_center_marks", view=r["center_marks_added"][0])["count"] == 0   # no duplicates


def test_final_rules(scratch):
    s = scratch
    _plate(s)
    r = s.data("check_drawing", final=True)
    assert r["score"] == 100 and not r["issues"], r
    drw = s.doc
    dims = [i for i in s.a._dc_items(drw) if i["kind"] == "dimension"]
    # override a size's text, and delete the ordinate that locates the first hole column
    thick = [d for d in dims if d["type"] == 2][0]
    thick["obj"].SetText(0, "9.999")
    col = sorted((d for d in dims if d["type"] in (1, 7, 8) and 0.015 < d["value"] < 0.025), key=lambda d: d["value"])[0]
    s.do("delete_drawing_item", col["name"])
    drw.GraphicsRedraw2()
    assert s.data("check_drawing")["score"] == 100        # the visible rules don't see either problem
    r = s.data("check_drawing", final=True)
    assert r["counts"].get("text_mismatch") and r["counts"].get("unlocated_hole"), r
