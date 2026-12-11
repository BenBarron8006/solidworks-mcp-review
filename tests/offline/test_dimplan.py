"""Dimension planner (solidworks_mcp/dimplan.py): datums, one size and one location per feature,
baseline / chain / ordinate per stack, hole tables, views, row placement, and the plan's own
DM-rule check. No SolidWorks: inputs are hand-written observed dicts."""

import json
from pathlib import Path

import dimplan_parts as P
import pytest
from spec_observed import plate_observed, shaft_observed

from solidworks_mcp import dimplan as dp
from solidworks_mcp import dimrules as dr

DOCS = Path(__file__).resolve().parents[2] / "docs" / "spec_examples"
PLATE_SPEC = json.loads((DOCS / "mounting_plate.json").read_text(encoding="utf-8"))
SHAFT_SPEC = json.loads((DOCS / "stepped_shaft.json").read_text(encoding="utf-8"))

ALL_PARTS = {
    "plate_spec": (plate_observed, PLATE_SPEC), "plate_bare": (plate_observed, None),
    "shaft": (shaft_observed, SHAFT_SPEC), "grid": (P.grid_plate, None), "ordinate": (P.ordinate_plate, None),
    "table": (P.table_plate, None), "side_hole": (P.side_hole_block, None), "stepped": (P.stepped_block, None),
    "flange": (P.flange, None), "cube": (P.cube, None), "inch": (P.inch_plate, None),
    "recognize_only": (P.recognize_only_plate, None),
}


def plan_of(name, **kw):
    obs, spec = ALL_PARTS[name]
    return dp.plan_dimensions(obs(), spec=spec, **kw)


def dims(plan, **match):
    return [d for d in plan["dimensions"] if all(d.get(k) == v for k, v in match.items())]


def texts(plan, **match):
    return sorted(d["text"] for d in dims(plan, **match))


# ---------------------------------------------------------------- invariants on every part
@pytest.mark.parametrize("name", sorted(ALL_PARTS))
def test_plan_passes_its_own_dm_rules(name):
    plan = plan_of(name)
    assert plan["self_check"]["issues"] == [], plan["self_check"]["issues"]


@pytest.mark.parametrize("name", sorted(ALL_PARTS))
def test_plan_shape_and_json(name):
    plan = plan_of(name)
    assert plan["schema"] == dp.SCHEMA
    json.dumps(plan)                                   # plain data only
    assert plan["views"][0]["role"] == "main"
    roles = {v["role"] for v in plan["views"]}
    for d in plan["dimensions"] + plan["callouts"]:
        assert d["view"] in roles, d
        assert d.get("text_angle_deg", 0) == 0          # House style: horizontal text everywhere
    ids = [d["id"] for d in plan["dimensions"] + plan["callouts"]]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("name", sorted(ALL_PARTS))
def test_every_level_located_exactly_once(name):
    """Per axis the non-REF linear/ordinate dims form a spanning tree over the levels they touch:
    edges = nodes - 1 per connected group (no loops, nothing located twice)."""
    plan = plan_of(name)
    for ax in "xyz":
        edges = []
        for d in plan["dimensions"]:
            if d.get("axis") != ax or d["reference"] or d.get("own_size") or d.get("ordinate_base"):
                continue
            lv = d.get("levels") or [d["from_mm"], d["to_mm"]]
            edges += list(zip(lv, lv[1:]))
        nodes = sorted({round(v, 3) for e in edges for v in e})
        parent = {n: n for n in nodes}

        def find(a):
            while parent[a] != a:
                a = parent[a]
            return a
        for a, b in edges:
            ra, rb = find(round(a, 3)), find(round(b, 3))
            assert ra != rb, (name, ax, a, b)
            parent[ra] = rb


@pytest.mark.parametrize("name", sorted(ALL_PARTS))
def test_rows_follow_the_style(name):
    plan = plan_of(name)
    st = plan["style"]
    for d in plan["dimensions"]:
        if d["kind"] == "linear":
            assert d["offset_mm"] == pytest.approx(st["first_row_mm"] + d["row"] * st["row_gap_mm"])


# ---------------------------------------------------------------- the mounting plate with its spec
def test_plate_datums_are_the_functional_faces():
    plan = plan_of("plate_spec")
    assert plan["part_class"] == "prismatic"
    a, b, c = (plan["datums"][k] for k in "ABC")
    assert (a["side"], a["level_mm"]) == ("-z", 0.0)            # largest flat face, holes run through it
    assert (b["side"], b["level_mm"]) == ("-y", -30.0)          # long edge (100 mm) along x
    assert (c["side"], c["level_mm"]) == ("-x", -50.0)
    assert plan["origin_mm"] == [-50.0, -30.0, 0.0]
    main = plan["views"][0]
    assert (main["looks_along"], main["sw_view"], main["h"], main["v"]) == ("z", "*Front", "x", "y")


def test_plate_each_feature_sized_and_located_once():
    plan = plan_of("plate_spec")
    # overall sizes, outermost
    assert {d["text"] for d in dims(plan, purpose="overall")} == {"100", "60", "12"}
    # pocket P1 20 x 12: sized directly, located once from each datum
    assert sorted(d["text"] for d in dims(plan, feature="P1", purpose="size")) == ["12", "20"]
    p1_loc = dims(plan, feature="P1", purpose="location")
    assert sorted((d["axis"], d["text"]) for d in p1_loc) == [("x", "15"), ("y", "24")]
    # slot S1 30 x 8: own sizes, located by its centre lines (x shared with H2 at 50, y = 30)
    assert sorted(d["text"] for d in dims(plan, feature="S1", purpose="size")) == ["30", "8"]
    assert [d["text"] for d in dims(plan, axis="y", feature="S1", purpose="location")] == ["30"]
    # 4 counterbored holes: located once (10 / 10), spacing given once (80 / 40)
    assert [d["text"] for d in dims(plan, axis="x", feature="H1", purpose="location")] == ["10"]
    assert sorted(d["text"] for d in dims(plan, purpose="pitch")) == ["40", "80"]
    # nothing is ordinate on this (not plate-like) part
    assert not dims(plan, kind="ordinate")


def test_plate_partial_arcs_are_not_holes():
    """analyze_part counts slot ends and pocket corners as holes; the spec's slot and pocket absorb them."""
    plan = plan_of("plate_spec")
    holes = {f["id"]: f for f in plan["model"]["features"] if f["type"] == "hole"}
    assert sorted((h["dia_mm"], h["count"]) for h in holes.values()) == [(4.2, 2), (6.6, 4)]
    assert not plan["hole_tables"]


def test_plate_callouts_use_y14_5_symbols():
    plan = plan_of("plate_spec")
    t = {c["feature"]: c["text"] for c in plan["callouts"]}
    assert t["H1"] == "4X Ø6.6 THRU ⌴ Ø11 ↧ 6.5"
    assert t["H2"] == "2X M5x0.8-6H ↧ 8 MIN"            # house style: class, MIN depth, no tap drill line
    old = {c["feature"]: c["text"] for c in plan_of("plate_spec", style="report_defaults")["callouts"]
           if c["purpose"] == "hole"}
    assert old["H2"] == "2X M5x0.8 ↧ 8\nØ4.2 ↧ 10"       # report defaults: thread line, then tap drill
    assert t["P1"] == "4X R3 ↧ 4"                                 # closed pocket: depth in a callout
    assert t["C1"] == "8X 0.5 X 45°"
    assert t["S1"] == "2X R"                                      # full-R slot ends: no value
    assert any(c["text"] == "4X R5" for c in plan["callouts"])    # outside corner rounds
    for c in plan["callouts"]:
        assert c.get("leader_angle_deg", 45) == 45
        assert not any(w in c["text"] for w in ("DRILL", "REAM", "BORE", "MILL"))


def test_plate_rows_smallest_nearest():
    plan = plan_of("plate_spec")
    top = sorted(dims(plan, view="main", side="bottom"), key=lambda d: d["row"])   # house style: below
    # within the stack a dimension never sits inside a shorter one it overlaps
    for i, a in enumerate(top):
        for b in top[i + 1:]:
            (a0, a1), (b0, b1) = dr._span(a), dr._span(b)
            if a0 < b1 - 1e-6 and b0 < a1 - 1e-6 and a1 - a0 < b1 - b0:
                assert a["row"] < b["row"]
    assert top[-1]["text"] == "100"                              # overall outermost


def test_plate_without_spec_uses_a_hole_table_for_the_arcs():
    """Without the spec the 12 'holes' in 4 sizes (incl. slot ends and pocket corners) meet the
    table thresholds; the pocket floor shows as a step face."""
    plan = plan_of("plate_bare")
    assert len(plan["hole_tables"]) == 1
    rows = plan["hole_tables"][0]["rows"]
    assert len(rows) == 12
    assert rows[0]["tag"] == "A1" and rows[0]["size"].startswith("Ø11") is False
    # table coordinates are measured from the datum origin (-50, -30)
    assert all(0 <= r["x"] <= 100 and 0 <= r["y"] <= 60 for r in rows)
    assert not plan["callouts"] or all(c["purpose"] != "hole" for c in plan["callouts"])


# ---------------------------------------------------------------- patterns, ordinate, hole tables
def test_grid_pattern_located_once_with_nx_pitch():
    plan = plan_of("grid")
    assert plan["part_class"] == "plate"
    assert texts(plan, purpose="pitch") == ["2X 40", "3X 50"]
    pitch = dims(plan, purpose="pitch", axis="x")[0]
    assert pitch["levels"] == [25, 75, 125, 175] and pitch["count"] == 3
    assert texts(plan, purpose="location") == ["25", "35"]
    assert not plan["hole_tables"]                               # one regular grid: callout, not table
    assert [c["text"] for c in plan["callouts"]] == ["12X Ø6.6 THRU"]


def test_ordinate_only_on_plates_with_six_or_more_locations():
    plan = plan_of("ordinate")
    xs = dims(plan, axis="x", kind="ordinate")
    assert len(xs) == 9                                          # base 0, 7 holes, overall 240
    assert [d["text"] for d in xs if d.get("ordinate_base")] == ["0"]
    assert sorted(d["value_mm"] for d in xs if not d.get("ordinate_base")) == [12, 30, 61, 95, 130, 171, 220, 240]
    assert all(d["text_angle_deg"] == 0 for d in xs)              # horizontal text
    assert not dims(plan, axis="y", kind="ordinate")              # only 1 y location: baseline
    assert texts(plan, axis="y") == ["100", "50"]


def test_ordinate_threshold_comes_from_the_style():
    plan = plan_of("ordinate", style={"ordinate_min_locations": 20})
    assert not dims(plan, kind="ordinate")
    assert plan["self_check"]["issues"] == []


def test_irregular_group_is_not_chained():
    """Unequal spacing is not a pattern: each hole is located from the datum (no tolerance stack)."""
    plan = plan_of("ordinate", style={"ordinate_min_locations": 20})
    assert not dims(plan, scheme="chain")
    assert len(dims(plan, axis="x", scheme="baseline", purpose="location")) == 7


def test_hole_table_for_three_sizes():
    plan = plan_of("table")
    (t,) = plan["hole_tables"]
    assert t["face_axis"] == "z" and t["view"] == "main" and t["columns"] == ["tag", "x", "y", "size"]
    assert [r["tag"] for r in t["rows"]] == ["A1", "A2", "B1", "B2", "C1", "C2"]
    assert t["rows"][0] == {"tag": "A1", "feature": t["rows"][0]["feature"], "x": 20, "y": 20, "size": "Ø10 THRU"}
    # tabled holes leave the dimension tree: only the envelope is dimensioned
    assert {d["purpose"] for d in plan["dimensions"]} == {"overall"}
    assert not [c for c in plan["callouts"] if c["purpose"] == "hole"]


def test_hole_table_thresholds_from_style():
    plan = plan_of("table", style={"hole_table_min_sizes": 4})
    assert not plan["hole_tables"]
    assert len([c for c in plan["callouts"] if c["purpose"] == "hole"]) == 3


# ---------------------------------------------------------------- views
def test_side_hole_dimensioned_where_it_is_a_circle():
    plan = plan_of("side_hole")
    side = next(h for h in plan["model"]["features"] if h["type"] == "hole" and h["axis"] == "x")
    right = next(v for v in plan["views"] if v["role"] == "right")
    assert right["looks_along"] == "x" and right["sw_view"] == "*Right"
    assert [c["view"] for c in plan["callouts"] if c["feature"] == side["id"]] == ["right"]
    z_loc = [d for d in plan["dimensions"] if d["axis"] == "z" and d["purpose"] == "location"]
    assert [(d["view"], d["text"]) for d in z_loc] == [("right", "12")]
    assert next(c for c in plan["callouts"] if c["feature"] == side["id"])["text"] == "Ø5 ↧ 15"


def test_step_faces_go_in_a_side_view():
    plan = plan_of("stepped")
    s = dims(plan, purpose="location")
    assert sorted((d["axis"], d["view"], d["text"]) for d in s) == [("x", "above", "50"), ("z", "above", "18")]


def test_sparse_density_skips_step_faces():
    plan = plan_of("stepped", density="sparse")
    assert not dims(plan, purpose="location")
    assert {d["text"] for d in dims(plan, purpose="overall")} == {"80", "50", "30"}


# ---------------------------------------------------------------- turned parts
def test_shaft_diameters_in_profile_and_lengths_from_the_shoulder():
    plan = plan_of("shaft")
    assert plan["part_class"] == "turned"
    assert plan["datums"]["A"]["kind"] == "axis" and plan["datums"]["A"]["axis"] == "x"
    assert plan["datums"]["B"]["level_mm"] == 0.0
    main = plan["views"][0]
    assert main["h"] == "x" and main["role_name"] == "profile"
    assert texts(plan, kind="diameter") == ["M12x1.75-6g", "Ø19.994", "Ø25"]     # external class assumed
    assert any("6g assumed" in w for w in plan["warnings"])
    assert all(d["view"] == "main" and d["orientation"] == "vertical" for d in dims(plan, kind="diameter"))
    assert sorted(d["value_mm"] for d in dims(plan, axis="x")) == [60, 95, 120]
    assert all(d["scheme"] == "baseline" and d["from_mm"] == 0 for d in dims(plan, axis="x"))
    assert not dims(plan, kind="ordinate")
    end = [c for c in plan["callouts"] if c["purpose"] == "hole"]
    assert [(c["view"], c["text"]) for c in end] == [("right", "Ø3.15 ↧ 8")]
    assert next(v for v in plan["views"] if v["role"] == "right")["role_name"] == "end"


def test_flange_bolt_circle_and_question():
    plan = plan_of("flange")
    assert plan["part_class"] == "turned"
    bc = next(c for c in plan["callouts"] if "BC" in c["text"])
    assert bc["text"] == "6X Ø9 THRU EQ SP ON Ø80 BC"
    assert texts(plan, kind="diameter") == ["Ø100"]
    # 7000 vs 6700 mm2 end faces are within 10 %: Claude asks the user once
    assert [q["id"] for q in plan["questions"]] == ["datum_B"]


def test_bolt_circle_angle_when_no_hole_sits_on_an_axis():
    obs = P.flange()
    g = obs["analyze_part"]["data"]["hole_groups"][0]
    import math
    g["centers"] = [[40 * math.cos(math.radians(15 + 60 * k)), 40 * math.sin(math.radians(15 + 60 * k)), 12]
                    for k in range(6)]
    plan = dp.plan_dimensions(obs)
    ang = [d for d in plan["dimensions"] if d["kind"] == "angle"]
    assert len(ang) == 1 and ang[0]["value_deg"] == pytest.approx(15) and ang[0]["text"] == "15°"


# ---------------------------------------------------------------- datums, chains, units, inputs
def test_equal_faces_raise_a_datum_question():
    plan = plan_of("cube")
    assert [q["id"] for q in plan["questions"]] == ["datum_A"]
    assert len(plan["questions"][0]["options"]) == 2


def test_datum_override():
    plan = plan_of("cube", datums={"A": "-y", "B": "+x"})
    assert plan["datums"]["A"]["side"] == "-y"
    assert plan["datums"]["B"] == {"axis": "x", "source": "override", "kind": "face", "side": "+x", "level_mm": 50,
                                   "area_mm2": None}
    assert plan["origin_mm"][0] == 50
    assert not plan["questions"]
    with pytest.raises(ValueError):
        plan_of("cube", datums={"A": "sideways"})


def _two_pocket_obs():
    lo, hi = [0, 0, 0], [100, 40, 20]
    return {"analyze_part": {"unit": "mm", "bbox_min": lo, "bbox_max": hi, "size": [100, 40, 20],
                             "outer_diameter": None, "hole_groups": []}}


TWO = [{"id": "P1", "type": "pocket", "center": [30, 20, 20], "axis": "+z", "size": {"x": 60, "y": 20}, "depth": 5},
       {"id": "P2", "type": "pocket", "center": [80, 20, 20], "axis": "+z", "size": {"x": 40, "y": 20}, "depth": 5}]


def test_closed_chain_becomes_ref():
    """Two pockets end to end across the whole length: 60 + 40 = 100 closes a loop with the
    overall, so the second pocket size is shown as REF."""
    plan = dp.plan_dimensions(_two_pocket_obs(), features=TWO)
    x = dims(plan, axis="x")
    refs = [d for d in x if d["reference"]]
    assert [(d["feature"], d["text"]) for d in refs] == [("P2", "(40)")]
    assert plan["self_check"]["issues"] == []


def test_closed_chain_omit_style():
    plan = dp.plan_dimensions(_two_pocket_obs(), features=TWO, style={"closed_chain": "omit"})
    assert not [d for d in plan["dimensions"] if d["reference"]]
    assert any("close a chain" in w for w in plan["warnings"])
    # dropping a link loses that pocket's size, which DM5 then reports
    assert [(i["kind"], i["items"]) for i in plan["self_check"]["issues"]] == [("size_by_subtraction", ["P2"])]


def test_inch_values_use_inch_format():
    plan = plan_of("inch")
    assert plan["unit"] == "inch"
    assert texts(plan, purpose="overall") == [".25", "2.00", "4.00"]     # house style: X.XX for overall
    assert texts(plan_of("inch", style="report_defaults"), purpose="overall") == [".250", "2.000", "4.000"]
    assert plan["callouts"][0]["text"] == "2X Ø.257 THRU"
    assert dp.plan_dimensions(P.inch_plate(), unit="mm")["callouts"][0]["text"] == "2X Ø6.528 THRU"


def test_recognize_holes_input_merges_counterbores():
    plan = plan_of("recognize_only")
    assert [c["text"] for c in plan["callouts"]] == ["2X Ø6.6 THRU ⌴ Ø11 ↧ 6.5"]
    assert texts(plan, purpose="pitch") == ["60"]


def test_wrapped_and_bare_tool_results_give_the_same_plan():
    a = dp.plan_dimensions(plate_observed(wrapped=True), spec=PLATE_SPEC)
    b = dp.plan_dimensions(plate_observed(wrapped=False), spec=PLATE_SPEC)
    assert a == b


def test_bad_inputs():
    with pytest.raises(ValueError):
        dp.plan_dimensions({})
    with pytest.raises(ValueError):
        plan_of("grid", style="no_such_style")
    with pytest.raises(ValueError):
        plan_of("grid", unit="furlong")


def test_angled_hole_is_reported_not_dimensioned():
    obs = P.side_hole_block()
    obs["analyze_part"]["data"]["hole_groups"].append(
        P.group(4, [(30, 5, 25)], axis=(0, 0.7071, 0.7071), thru=False, depth=8))
    plan = dp.plan_dimensions(obs)
    assert any("auxiliary view" in w for w in plan["warnings"])
    assert plan["self_check"]["issues"] == []


def test_partial_cylinders_from_list_faces_are_fillets():
    """A concave arc whose faces cover a quarter of the cylinder is a fillet, not a hole."""
    obs = P.side_hole_block()
    obs["analyze_part"]["data"]["hole_groups"].append(P.group(6, [(5, 5, 30)], depth=30))
    obs["list_faces"]["data"]["faces"].append({"kind": "hole", "area_mm2": 3.1416 * 6 * 30 / 4, "diameter_mm": 6,
                                               "axis": [0, 0, 1], "center_mm": [5, 5, 0], "length_mm": 30,
                                               "point_mm": [3, 3, 15]})
    plan = dp.plan_dimensions(obs)
    assert not any(f["dia_mm"] == 6 for f in plan["model"]["features"] if f["type"] == "hole")
    assert any(c["text"] == "R3" for c in plan["callouts"])


def test_fmt_value():
    assert dp.fmt_value(10) == "10" and dp.fmt_value(6.6) == "6.6" and dp.fmt_value(0.5) == "0.5"
    assert dp.fmt_value(25.4 * 0.25, "inch") == ".250" and dp.fmt_value(25.4 * 4, "inch") == "4.000"


def test_markdown_summary():
    md = dp.plan_to_markdown(plan_of("plate_spec"))
    assert md.startswith("Dimension plan (prismatic, mm)")
    assert "Datum A: -z" in md and "4X Ø6.6 THRU" in md


def test_style_profile():
    st = dp.get_style()
    assert (st["first_row_mm"], st["row_gap_mm"], st["ordinate_min_locations"], st["hole_table_min_holes"],
            st["hole_table_min_sizes"], st["text"], st["scheme_default"]) == (10, 9, 6, 8, 3, "horizontal", "baseline")
    assert dp.get_style({"row_gap_mm": 8})["row_gap_mm"] == 8
