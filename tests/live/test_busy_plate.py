"""Busy plate (fillets, pocket, chamfer, plain and counterbored holes) under the dimension planner,
and the drawing APIs of DESIGN_INTENT section 4 (L9)."""
import json
import math

import pytest

from test_basic_features import make_block

pytestmark = pytest.mark.live


def build(s):
    make_block(s, 100, 60, 10)
    for x, y, z in ((-50, -30, 5), (50, -30, 5), (50, 30, 5), (-50, 30, 5)):
        s.do("select_edge", x, y, z, append=(x, y) != (-50, -30), unit="mm")
    s.do("fillet_edges", 5, unit="mm")
    s.do("hole_wizard", "counterbore", "M5", [[-35, 18, 10], [35, 18, 10]], end="through")
    s.do("create_sketch_on_face", 0, -18, 10, unit="mm")
    s.do("draw_circle", -35, -18, 3, unit="mm")
    s.do("draw_circle", 35, -18, 3, unit="mm")
    s.do("cut_extrude", 0, through_all=True, unit="mm")
    s.do("create_sketch_on_face", 0, 0, 10, unit="mm")
    s.do("draw_rectangle", -10, -8, 10, 8, unit="mm")
    s.do("cut_extrude", 4, unit="mm")
    s.do("select_edge", 0, 30, 10, unit="mm")
    s.do("chamfer_edges", 1, unit="mm")
    return s.save_as("l1.SLDPRT")


def test_probe(scratch):
    s = scratch
    part = build(s)
    r = s.do("create_detailed_drawing", part, check=False)
    print("GEN", r["message"][:600])
    drw = s.doc
    out = {}
    views = s.a._views(drw)
    # IsDangling / GetAttachedEntityTypes on every dimension and note
    rows = []
    for v in views:
        for a in (v.GetAnnotations or []):
            try:
                t = a.GetType
                types = a.GetAttachedEntityTypes
                rows.append((v.Name, t, a.GetName, a.IsDangling, list(types) if types else None))
            except Exception as ex:
                rows.append((v.Name, "err", str(ex)))
    out["annotations"] = rows
    # AddHoleCallout2 on a cut-extrude hole edge (radius 3 mm, seen as a circle)
    main = views[0]
    hc_txt = None
    for e in s.a._visible_edges(main):
        try:
            c = e.GetCurve
            if c.IsCircle and abs(c.CircleParams[6] - 0.003) < 1e-6 and e.GetStartVertex is None:
                drw.ClearSelection2(True)
                ok = main.SelectEntity(e, False)
                hc = drw.AddHoleCallout2(0.02, 0.02, 0)
                hc_txt = (ok, None if hc is None else hc.GetText(3), None if hc is None else hc.GetText(1))
                break
        except Exception as ex:
            hc_txt = ("err", str(ex))
            break
    out["hole_callout_on_cut"] = hc_txt
    print("PROBE", json.dumps(out, default=str)[:4000])
    assert all(r[3] is False for r in rows if len(r) == 5), rows          # nothing dangling
    assert all(r[4] for r in rows if len(r) == 5 and r[1] == 4), rows       # every dimension attached
    assert hc_txt and hc_txt[0] is True and hc_txt[2] is not None, hc_txt   # callout on a cut hole


def test_render(scratch):
    s = scratch
    part = build(s)
    r = s.do("create_detailed_drawing", part)
    print("GEN", r["message"][:900])
    d = s.data("check_drawing", final=True, render=True, output_path=s.path("l1.png"))
    print("CHK", d["score"], json.dumps([(i["rule"], i["kind"], i["message"]) for i in d["issues"]])[:1500], d["image"])
    assert "1:2" in r["message"], r["message"]                  # fits at a sensible scale
    assert not any("typed hole callout" in w for w in r["data"].get("warnings", [])), r
    assert d["score"] >= 85, d["issues"]
    kinds = {i["kind"] for i in d["issues"]}
    assert not kinds & {"missing_hole", "missing_extent", "text_overlap", "off_sheet"}, d["issues"]
