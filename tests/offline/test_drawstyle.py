"""House drawing style (solidworks_mcp/drawstyle.py) and how the dimension planner uses it.
The two parts below are shaped like the simple plates in the maintainer's sample drawings (made-up sizes
of the same kind); no SolidWorks."""

import types

import dimplan_parts as P
import pytest

from solidworks_mcp import dimplan as dp
from solidworks_mcp import drawstyle as ds

K = 25.4


def _inch_part(hi, groups):
    lo = [0, 0, 0]
    return {"analyze_part": P._res(P.analyze(lo, hi, groups, unit="inch")),
            "list_faces": P._res(P.box_faces(lo, [v * K for v in hi]))}


def bearing_block():
    """2.00 x 2.25 x .50 in block: press-fit bore through the face, two tapped holes in the bottom edge."""
    return _inch_part([2.0, 2.25, 0.5], [
        P.group(1.125, [(1.0, 1.22, 0.5)]),
        P.group(0.201, [(0.25, 0, 0.25), (1.75, 0, 0.25)], axis=(0, 1, 0), thru=False, depth=0.6)])


BEARING_SPEC = {
    "schema": "solidworks-mcp/part-spec@1", "name": "bearing-block", "units": "inch", "datum": "bbox_min",
    "features": [
        {"id": "B1", "type": "hole", "diameter": 1.125, "depth": "thru", "axis": "z", "positions": [[1.0, 1.22]],
         "tol": {"plus": 0.0005, "minus": 0}},
        {"id": "H2", "type": "hole", "diameter": 0.201, "depth": 0.6, "axis": "y",
         "positions": [[0.25, 0.25], [1.75, 0.25]]},
        {"id": "T1", "type": "thread", "designation": "1/4-20 UNC", "depth": 0.5, "on": "H2"}]}


def stop_plate():
    """.75 x 3.00 x .50 in bar: one small through hole near one end."""
    return _inch_part([0.75, 3.0, 0.5], [P.group(0.080, [(0.375, 2.6, 0.5)])])


def bearing_plan(**kw):
    kw.setdefault("stock", '1/2" x 2" x 4"')
    return dp.plan_dimensions(bearing_block(), spec=BEARING_SPEC, **kw)


def texts(plan, **match):
    return sorted(d["text"] for d in plan["dimensions"] if all(d.get(k) == v for k, v in match.items()))


# ---------------------------------------------------------------- number formats
@pytest.mark.parametrize("v,places,out", [(0.375, 3, ".375"), (2.25, 2, "2.25"), (3, 2, "3.00"), (0.5, 2, ".50"),
                                          (0.0, 2, ".00"), (-0.25, 3, "-.250"), (12.5, 1, "12.5")])
def test_fmt_inch_has_no_leading_zero(v, places, out):
    assert ds.fmt_inch(v, places) == out


def test_fmt_number_mm_and_inch():
    assert ds.fmt_number(6.6) == "6.6" and ds.fmt_number(10.0) == "10"
    assert ds.fmt_number(6.35, "inch") == ".250"                  # 3 places when no role given
    assert ds.fmt_number(6.35, "inch", 2) == ".25"
    assert ds.fmt_number(6.6, "mm", 2) == "6.60"


def test_decimals_follow_the_tolerance_block():
    st = ds.HOUSE_STYLE
    assert ds.decimals(st, "inch", "overall") == 2 and ds.decimals(st, "inch", "hole_location") == 3
    assert ds.decimals(st, "inch", "hole_size") == 3 and ds.decimals(st, "inch", "depth") == 2
    assert ds.decimals(st, "mm", "overall") is None               # metric keeps the no-trailing-zero form
    assert ds.decimals(None, "inch", "overall") is None


def test_tolerance_places_match_the_value_inch():
    """The press-fit case: value and deviations share 4 places (Ø1.125 -.0003/-.0012 is the habit)."""
    t = ds.fmt_tolerance(1.125 * K, -0.0003 * K, -0.0012 * K, "inch")
    assert t["text"] == "1.1250 -.0003/-.0012" and t["kind"] == "bilateral"
    assert (t["nominal"], t["upper"], t["lower"]) == ("1.1250", "-.0003", "-.0012")


def test_tolerance_unilateral_and_equal():
    u = ds.fmt_tolerance(0.5 * K, 0.0, -0.005 * K, "inch")
    assert u["text"] == ".500 +.000/-.005" and u["kind"] == "unilateral"      # zero keeps its sign and places
    e = ds.fmt_tolerance(1.0 * K, 0.005 * K, -0.005 * K, "inch")
    assert e["text"] == "1.000±.005" and e["kind"] == "equal"
    m = ds.fmt_tolerance(20.0, 0.0, -0.013, "mm")
    assert m["text"] == "20 0/-0.013"                                         # metric: single zero, no sign
    assert ds.fmt_tolerance(20.0, -0.013, 0.0, "mm")["upper"] == "0"          # order of the two does not matter


# ---------------------------------------------------------------- stock
@pytest.mark.parametrize("text,inches", [('1/2" x 2" x 4"', [0.5, 2, 4]), ("11x11x1/4", [0.25, 11, 11]),
                                         ('3/4" x 1/2"', [0.5, 0.75]), ("1-1/2 X .75", [0.75, 1.5]),
                                         ("1 1/4 x 2", [1.25, 2])])
def test_parse_stock_strings_are_inch(text, inches):
    assert ds.parse_stock(text) == pytest.approx([v * K for v in inches])


def test_parse_stock_other_forms():
    assert ds.parse_stock("12 x 50 x 100 mm") == pytest.approx([12, 50, 100])
    assert ds.parse_stock([100, 12]) == pytest.approx([12, 100])
    assert ds.parse_stock({"size": [2, 0.5], "unit": "inch"}) == pytest.approx([12.7, 50.8])
    assert ds.parse_stock(None) == []


def test_match_stock_uses_each_size_once():
    stock, used = ds.parse_stock("1/2 x 1/2 x 4"), [False] * 3
    assert ds.match_stock(12.7, stock, used) and ds.match_stock(12.7, stock, used)
    assert not ds.match_stock(12.7, stock, used) and not ds.match_stock(50.8, stock, used)


# ---------------------------------------------------------------- threads
def test_thread_class_added():
    assert ds.thread_text("1/4-20 UNC", None)[0] == "1/4-20 UNC-2B"
    assert "assumed" in ds.thread_text("1/4-20 UNC", None)[1]
    assert ds.thread_text("1/4-20 UNC", "3B") == ("1/4-20 UNC-3B", None)
    assert ds.thread_text("M5x0.8", "6H") == ("M5x0.8-6H", None)
    assert ds.thread_text("M12x1.75", None, external=True)[0] == "M12x1.75-6g"
    assert ds.thread_text("3/8-16 UNC", None, external=True)[0] == "3/8-16 UNC-2A"


def test_thread_class_left_alone():
    assert ds.thread_text("1/4-20 UNC-2B", None) == ("1/4-20 UNC-2B", None)    # already has one
    assert ds.thread_text("M6x1-6H", None) == ("M6x1-6H", None)
    assert ds.thread_text("1/8-27 NPT", None) == ("1/8-27 NPT", None)          # pipe threads: no class
    assert ds.thread_text("1/4-20 UNC", None, ds.REPORT_DEFAULTS) == ("1/4-20 UNC", None)


# ---------------------------------------------------------------- the profile itself
def test_every_habit_has_a_verdict_and_a_reason():
    ids = [h["id"] for h in ds.HABITS]
    assert len(ids) == len(set(ids))
    for h in ds.HABITS:
        assert h["asme"] in ("agrees", "agrees_if", "conflicts"), h
        assert h["seen"] and h["why"], h
        assert h["key"] is None or h["key"] in ds.HOUSE_STYLE, h
    assert {h["id"] for h in ds.HABITS if h["asme"] == "conflicts"} >= {"thru_all", "thread_class", "fit_tolerance",
                                                                       "title_scale"}


def test_house_style_is_the_planner_default():
    st = dp.get_style()
    assert st["name"] == "house" and st["thru_text"] == "THRU" and st["row_gap_mm"] == 9.0
    assert st["first_row_mm"] >= 10.0                       # Y14.2 minimum wins over the closer measured rows
    assert dp.get_style("report_defaults")["row_gap_mm"] == 6.0
    over = dp.get_style({"inch_decimals": {"overall": 3}})
    assert over["inch_decimals"] == {"overall": 3}
    assert dp.get_style()["inch_decimals"]["overall"] == 2  # overrides do not leak into the shared profile


# ---------------------------------------------------------------- the planner in house style
def test_bearing_block_reads_like_the_sample_drawing():
    plan = bearing_plan()
    assert plan["self_check"]["issues"] == []
    assert texts(plan, reference=True) == ["(.50)", "(2.00)"]           # stock faces: REF
    assert all(d["stock"] for d in plan["dimensions"] if d["reference"])
    assert texts(plan, purpose="overall", reference=False) == ["2.25"]   # the cut length is toleranced
    assert texts(plan, feature="B1") == ["1.000", "1.220"]              # bore located in 3 places
    assert texts(plan, feature="H2") == [".250", ".250", "1.500"]        # edge to hole, then hole to hole
    calls = {c["feature"]: c["text"] for c in plan["callouts"]}
    assert calls["H2"] == "2X 1/4-20 UNC-2B ↧ .50 MIN"
    assert calls["B1"] == "Ø1.1250 +.0005/-.0000 THRU"
    assert any("2B assumed" in w for w in plan["warnings"])


def test_house_style_placement_and_views():
    plan = bearing_plan()
    st = plan["style"]
    for d in plan["dimensions"]:
        assert d["side"] == st["sides"][d["view"]][d["orientation"]]
        assert d["offset_mm"] == pytest.approx(10.0 + d["row"] * 9.0)
    assert {v["role"]: v["position"] for v in plan["views"]}["above"] == "below"
    assert all(d["text_angle_deg"] == 0 for d in plan["dimensions"] + plan["callouts"])


def test_title_block_conventions():
    tb = bearing_plan()["title_block"]
    assert tb["units_note"] == "UNITS: INCHES" and tb["stock_size"] == '1/2" x 2" x 4"'
    assert tb["tolerance_heading"] == "UNLESS OTHERWISE SPECIFIED" and "SCALE" in tb["fields"]
    assert tb["general_tolerances"] == {"X.X": 0.1, "X.XX": 0.010, "X.XXX": 0.005, "ANGLES_DEG": 0.5}
    assert tb["date_format"] == "YYYY-MM-DD" and tb["first_revision"] == "A"
    tb2 = bearing_plan(stock=[12.7, 50.8, 101.6])["title_block"]          # stock as numbers: text made up
    assert tb2["stock_size"] == ".50 x 2.00 x 4.00"


def test_no_stock_means_no_reference_overall():
    plan = bearing_plan(stock=None)
    assert texts(plan, reference=True) == []
    assert texts(plan, purpose="overall") == [".50", "2.00", "2.25"]
    assert plan["self_check"]["issues"] == []


def test_report_defaults_ignore_stock_and_keep_old_forms():
    plan = bearing_plan(style="report_defaults")
    assert texts(plan, reference=True) == []
    calls = {c["feature"]: c["text"] for c in plan["callouts"]}
    assert calls["H2"].startswith("2X 1/4-20 UNC ↧ .500\n")              # tap drill line, no class
    assert plan["title_block"] is None
    assert {d["side"] for d in plan["dimensions"] if d["view"] == "main" and d["orientation"] == "horizontal"} \
        <= {"top"}


def test_stop_plate_bar_stock():
    plan = dp.plan_dimensions(stop_plate(), stock='3/4" x 1/2"')
    assert plan["self_check"]["issues"] == []
    assert texts(plan, reference=True) == ["(.50)", "(.75)"]
    assert texts(plan, purpose="overall", reference=False) == ["3.00"]
    assert texts(plan, purpose="location") == [".375", "2.600"]
    assert [c["text"] for c in plan["callouts"]] == ["Ø.080 THRU"]


def test_stock_ref_only_on_a_leaf_face():
    """A face that something else is located from keeps its toleranced overall dimension."""
    def fake(tags):
        lv = types.SimpleNamespace(nodes=[{"tags": t} for t in tags])
        return types.SimpleNamespace(st={"stock_ref": True}, stock_mm=[50.8], stock_used=[False], _cur_levels=lv)
    env = [("envelope", "min")]
    edges = [{"a": 0, "b": 1}, {"a": 0, "b": 2}]                         # 0 = datum, 1 = far face, 2 = a hole
    f = fake([env, [("envelope", "max")], [("H1", "centre")]])
    assert dp._Planner._stock_ref_ok(f, edges, 0, 1, 50.8)
    assert not dp._Planner._stock_ref_ok(f, edges, 0, 1, 50.8)           # the stock size is used up
    assert not dp._Planner._stock_ref_ok(fake([env, env, env]), edges, 0, 1, 50.0)    # not a stock size
    # the far face carries a feature level (a slot wall on the edge): keep it toleranced
    assert not dp._Planner._stock_ref_ok(fake([env, [("envelope", "max"), ("S1", "wall")], env]), edges, 0, 1, 50.8)
    # something is located from the far face and the datum end also has other links: keep it toleranced
    busy = [{"a": 0, "b": 1}, {"a": 1, "b": 2}, {"a": 0, "b": 3}]
    assert not dp._Planner._stock_ref_ok(fake([env, env, env, env]), busy, 0, 1, 50.8)
