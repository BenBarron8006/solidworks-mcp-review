"""Dimensioning-method rules DM1-DM16 (solidworks_mcp/dimrules.py) on hand-built drawing records,
plus the rule table in docs/DRAWING_RULES.md."""

import copy
import re
from pathlib import Path

import pytest

from solidworks_mcp import dimrules as dr

DOC = Path(__file__).resolve().parents[2] / "docs" / "DRAWING_RULES.md"

# 100 x 60 x 10 plate: 5 x Ø6 at x = 10..90 step 20 on y = 30; pocket P1 x 40..60, y 15..25
XS = [10, 30, 50, 70, 90]
MODEL = {
    "part_class": "plate",
    "envelope_mm": {"min": [0, 0, 0], "max": [100, 60, 10]},
    "turned": None,
    "datum_levels_mm": {"x": 0, "y": 0, "z": 0},
    "features": [
        {"id": "H1", "type": "hole", "axis": "z", "dia_mm": 6, "count": 5,
         "centers_mm": [[x, 30, 10] for x in XS], "bolt_circle": False, "in_table": False},
        {"id": "P1", "type": "pocket", "open_axis": "z", "center_mm": [50, 20, 10],
         "walls_mm": {"x": [40, 60], "y": [15, 25]}, "located_by": "wall"},
    ],
    "levels": {
        "x": [{"v": 0, "features": ["datum", "envelope"], "face_area_mm2": 600},
              {"v": 100, "features": ["envelope"], "face_area_mm2": 600}]
        + [{"v": x, "features": ["H1"]} for x in XS if x != 50]
        + [{"v": 50, "features": ["H1"]}, {"v": 40, "features": ["P1"]}, {"v": 60, "features": ["P1"]}],
        "y": [{"v": 0, "features": ["datum", "envelope"]}, {"v": 60, "features": ["envelope"]},
              {"v": 30, "features": ["H1"]}, {"v": 15, "features": ["P1"]}, {"v": 25, "features": ["P1"]}],
        "z": [{"v": 0, "features": ["datum", "envelope"]}, {"v": 10, "features": ["envelope"]}],
    },
    "max_face_area_mm2": {"x": 600, "y": 1000, "z": 6000},
}
VIEWS = [{"role": "main", "looks_along": "z"}, {"role": "above", "looks_along": "y"},
         {"role": "right", "looks_along": "x"}]


def L(i, ax, a, b, view="main", side=None, off=10.0, **kw):
    side = side or ("top" if ax == "x" else "right" if ax == "y" else "left")
    return dict({"id": i, "kind": "linear", "axis": ax, "from_mm": a, "to_mm": b, "view": view, "side": side,
                 "offset_mm": off, "text_angle_deg": 0.0, "reference": False}, **kw)


def good():
    """A clean drawing of MODEL: baseline from the datums, pocket sized directly, pattern once + nX pitch."""
    return [
        L("x_h1", "x", 0, 10, off=10),
        L("x_p1w", "x", 40, 60, off=10, purpose="size"),
        L("x_p1", "x", 0, 40, off=16),
        L("x_pitch", "x", 10, 90, off=22, count=4, levels=XS, text="4X 20"),
        L("x_all", "x", 0, 100, off=28),
        L("y_p1w", "y", 15, 25, off=10, purpose="size"),
        L("y_p1", "y", 0, 15, off=16),
        L("y_h1", "y", 0, 30, off=22),
        L("y_all", "y", 0, 60, off=28),
        L("z_all", "z", 0, 10, view="above", side="left"),
        {"id": "c_h1", "kind": "callout", "feature": "H1", "view": "main", "text": "5X Ø6 THRU",
         "text_angle_deg": 0.0, "arc_sweep_deg": 360},
    ]


def run(dims, model=MODEL, final=False, **kw):
    return dr.check_dimensions(dims, model, views=VIEWS, final=final, **kw)


def kinds(res):
    return sorted(i["kind"] for i in res["issues"])


def edit(dims, i, **kw):
    out = copy.deepcopy(dims)
    for d in out:
        if d["id"] == i:
            d.update(kw)
    return out


def drop(dims, *ids):
    return [d for d in copy.deepcopy(dims) if d["id"] not in ids]


def test_clean_drawing_has_no_issues():
    res = run(good(), final=True)
    assert res["issues"] == [] and res["penalty"] == 0
    assert res["rules_run"] == [f"DM{n}" for n in range(1, 17)]


# ---------------------------------------------------------------- DM1 / DM2
def test_dm1_closed_chain():
    dims = good() + [L("x_rest", "x", 60, 100, off=10)]   # 0-40, 40-60, 60-100 chain + 0-100 overall
    dims = drop(dims, "x_h1", "x_pitch")                  # keep the holes out of it
    res = run(dims)
    assert "closed_chain" in kinds(res)
    i = next(i for i in res["issues"] if i["kind"] == "closed_chain")
    assert i["rule"] == "DM1" and i["catalog"] == "D3" and i["severity"] == "error"
    assert set(i["items"]) == {"x_all", "x_p1", "x_p1w", "x_rest"}


def test_dm1_reference_member_breaks_the_loop():
    dims = drop(good() + [L("x_rest", "x", 60, 100, off=10)], "x_h1", "x_pitch")
    assert "closed_chain" not in kinds(run(edit(dims, "x_all", reference=True)))


def test_dm1_left_to_drawcheck():
    dims = drop(good() + [L("x_rest", "x", 60, 100, off=10)], "x_h1", "x_pitch")
    res = run(dims, with_drawcheck=True)
    assert "closed_chain" not in kinds(res) and "DM1" not in res["rules_run"]


def test_dm2_double_location():
    res = run(good() + [L("x_h1_again", "x", 0, 50, side="bottom")])   # 50 already reached via the pitch
    assert kinds(res) == ["double_location"]
    assert res["issues"][0]["rule"] == "DM2"


def test_dm2_same_dimension_in_two_views():
    res = run(good() + [L("x_all_side", "x", 0, 100, view="above", side="top")])
    assert "double_location" in kinds(res)
    # the same repeat inside one view is drawcheck's 'duplicate' already
    same_view = good() + [L("x_h1_twice", "x", 0, 10, off=34)]
    assert "double_location" in kinds(run(same_view))
    assert "double_location" not in kinds(run(same_view, with_drawcheck=True))


# ---------------------------------------------------------------- DM3 / DM4
def test_dm3_mixed_origins():
    dims = edit(good(), "x_p1", from_mm=100, to_mm=60, purpose=None)   # pocket from the right edge
    dims = edit(dims, "x_p1w", from_mm=40, to_mm=60)
    res = run(dims)
    assert "mixed_origins" in kinds(res)


def test_dm4_origin_on_a_small_face():
    m = copy.deepcopy(MODEL)
    m["levels"]["x"][0]["face_area_mm2"] = 20          # under 10 % of 600
    res = run(good(), model=m)
    assert kinds(res) == ["origin_not_functional"]


def test_dm4_origin_on_a_chamfer_edge():
    m = copy.deepcopy(MODEL)
    m["levels"]["x"][0]["weak"] = True
    assert kinds(run(good(), model=m)) == ["origin_not_functional"]


# ---------------------------------------------------------------- DM5 / DM6
def test_dm5_size_by_subtraction():
    dims = drop(good(), "x_p1w") + [L("x_p1b", "x", 0, 60, side="bottom")]   # both walls from the datum
    res = run(dims)
    assert kinds(res) == ["size_by_subtraction"]
    assert res["issues"][0]["items"] == ["P1"]


def test_dm6_missing_overall():
    res = run(drop(good(), "z_all"))
    assert kinds(res) == ["missing_overall"]
    assert "overall z" in res["issues"][0]["message"]


def test_dm6_ordinate_overall_counts():
    dims = drop(good(), "x_all") + [
        {"id": "o0", "kind": "ordinate", "axis": "x", "from_mm": 0, "to_mm": 0, "ordinate_base": True, "view": "main"},
        {"id": "o100", "kind": "ordinate", "axis": "x", "from_mm": 0, "to_mm": 100, "view": "main"}]
    assert "missing_overall" not in kinds(run(dims))


def test_dm6_turned_needs_length_and_od():
    m = {"part_class": "turned", "envelope_mm": {"min": [0, -10, -10], "max": [80, 10, 10]},
         "turned": {"axis": "x", "dia_mm": 20}, "features": [], "levels": {}}
    res = dr.check_dimensions([L("len", "x", 0, 80)], m, views=VIEWS)
    assert [i["message"] for i in res["issues"]] == ["outside diameter 20 mm is not shown"]
    ok = dr.check_dimensions([L("len", "x", 0, 80), {"id": "od", "kind": "diameter", "value_mm": 20,
                                                     "view": "main"}], m, views=VIEWS)
    assert ok["issues"] == []


# ---------------------------------------------------------------- DM7 / DM8 / DM14 / DM15
def test_dm7_hidden_line():
    assert kinds(run(edit(good(), "y_p1", ends_hidden=True))) == ["hidden_line_dim"]


def test_dm8_hole_not_true_shape():
    dims = edit(good(), "y_h1", view="right", side="right")       # hole axis z, right view looks along x
    res = run(dims)
    assert kinds(res) == ["not_true_shape"]
    assert run(edit(good(), "c_h1", view="above"))["issues"][0]["kind"] == "not_true_shape"


def test_dm14_turned_diameter_in_end_view():
    m = {"part_class": "turned", "envelope_mm": {"min": [0, -10, -10], "max": [80, 10, 10]},
         "turned": {"axis": "x", "dia_mm": 20}, "features": [], "levels": {}}
    dims = [L("len", "x", 0, 80), {"id": "od", "kind": "diameter", "value_mm": 20, "view": "right"}]
    res = dr.check_dimensions(dims, m, views=VIEWS)
    assert [i["kind"] for i in res["issues"]] == ["turned_dia_in_end_view"]


def test_dm15_arc_type():
    dims = good() + [{"id": "r", "kind": "radius", "view": "main", "arc_sweep_deg": 270},
                     {"id": "d", "kind": "diameter", "view": "main", "arc_sweep_deg": 90},
                     {"id": "ok_r", "kind": "radius", "view": "main", "arc_sweep_deg": 90},
                     {"id": "ok_d", "kind": "diameter", "view": "main", "arc_sweep_deg": 360}]
    res = run(dims)
    assert sorted(i["items"][0] for i in res["issues"]) == ["d", "r"]
    assert kinds(res) == ["arc_type", "arc_type"]


# ---------------------------------------------------------------- DM9 / DM10
def test_dm9_first_row_too_close():
    res = run(edit(good(), "x_h1", offset_mm=6))
    assert "row_spacing" in kinds(res)


def test_dm9_rows_too_close():
    res = run(edit(good(), "x_p1", offset_mm=12))
    assert kinds(res) == ["row_spacing"]
    assert "2 mm apart" in res["issues"][0]["message"]


def test_dm9_overlap_in_one_row():
    res = run(edit(good(), "x_p1", offset_mm=10))       # 0-40 overlaps 0-10 in row 1
    assert "row_spacing" in kinds(res)


def test_dm10_larger_inside():
    dims = edit(edit(good(), "y_all", offset_mm=10), "y_p1w", offset_mm=28)
    res = run(dims)
    assert "larger_inside" in kinds(res)


# ---------------------------------------------------------------- DM11 / DM12 / DM13
def test_dm11_pattern_unrolled():
    dims = drop(good(), "x_pitch", "x_h1") + [L(f"x{x}", "x", 0, x, off=34 + 6 * k) for k, x in enumerate(XS)]
    res = run(dims)
    assert "pattern_unrolled" in kinds(res)


def test_dm11_ordinate_is_not_unrolling():
    dims = drop(good(), "x_pitch", "x_h1", "x_p1", "x_all") + [
        {"id": "o0", "kind": "ordinate", "axis": "x", "from_mm": 0, "to_mm": 0, "ordinate_base": True, "view": "main"}
    ] + [{"id": f"o{x}", "kind": "ordinate", "axis": "x", "from_mm": 0, "to_mm": x, "view": "main"}
         for x in XS + [40, 100]]
    assert "pattern_unrolled" not in kinds(run(dims))


def test_dm12_hole_table_due_and_small_table():
    m = copy.deepcopy(MODEL)
    m["features"] += [{"id": "H2", "type": "hole", "axis": "z", "dia_mm": 4, "count": 1, "centers_mm": [[20, 50, 10]]},
                      {"id": "H3", "type": "hole", "axis": "z", "dia_mm": 3, "count": 1, "centers_mm": [[80, 50, 10]]}]
    res = run(good(), model=m)
    assert "hole_table_due" in kinds(res)
    assert "hole_table_due" not in kinds(dr.check_dimensions(good(), m, views=VIEWS,
                                                              hole_tables=[{"face_axis": "z", "rows": [{}] * 7}]))
    small = dr.check_dimensions(good(), MODEL, views=VIEWS, hole_tables=[{"face_axis": "z", "rows": [{}] * 2}])
    assert kinds(small) == ["hole_table_due"]


def test_table_due_thresholds():
    st = dict(dr.DEFAULT_STYLE)
    grid = {"id": "G", "type": "hole", "axis": "z", "dia_mm": 6, "count": 12,
            "centers_mm": [[10 + 20 * i, 10 + 20 * j, 0] for i in range(4) for j in range(3)]}
    assert not dr.table_due([grid], st)                     # one regular grid: callout + pitch
    irregular = copy.deepcopy(grid)
    irregular["centers_mm"][0][0] = 3
    assert dr.table_due([irregular], st)
    three = [dict(grid, id=f"S{k}", dia_mm=d, count=2, centers_mm=[[k, 0, 0], [k, 9, 0]]) for k, d in enumerate((3, 4, 5))]
    assert dr.table_due(three, st)
    assert not dr.table_due(three[:1], st)


def test_dm13_ordinate_misuse():
    dims = drop(good(), "y_h1", "y_p1", "y_all") + [
        {"id": "yo0", "kind": "ordinate", "axis": "y", "from_mm": 0, "to_mm": 0, "ordinate_base": True, "view": "main"},
        {"id": "yo30", "kind": "ordinate", "axis": "y", "from_mm": 0, "to_mm": 30, "view": "main"},
        {"id": "yo15", "kind": "ordinate", "axis": "y", "from_mm": 0, "to_mm": 15, "view": "main"},
        {"id": "yo60", "kind": "ordinate", "axis": "y", "from_mm": 0, "to_mm": 60, "view": "main"}]
    res = run(dims)
    assert kinds(res) == ["ordinate_misuse"]
    assert "only 3 y location(s)" in res["issues"][0]["message"]
    assert run(dims, style={"ordinate_min_locations": 3})["issues"] == []


# ---------------------------------------------------------------- DM16 (hidden) and scoring
def test_dm16_style_only_in_final():
    dims = edit(good(), "x_h1", text_angle_deg=90)
    assert run(dims)["issues"] == []
    res = run(dims, final=True)
    assert kinds(res) == ["style_mismatch"]
    assert res["issues"][0]["severity"] == "info" and res["penalty"] == 0.5
    assert dr.fix_loop_view(res)["issues"] == [] and dr.fix_loop_view(res)["penalty"] == 0


def test_dm16_upside_down_text_is_not_horizontal_enough():
    assert kinds(run(edit(good(), "x_h1", text_angle_deg=180), final=True)) == ["style_mismatch"]
    assert run(edit(good(), "x_h1", text_angle_deg=360), final=True)["issues"] == []


def test_dm16_rows_off_style_and_chained_locations():
    res = run(edit(edit(good(), "x_all", offset_mm=40), "y_h1", scheme="chain", purpose="location"), final=True)
    assert kinds(res) == ["style_mismatch", "style_mismatch"]


def test_penalty_and_score():
    res = run(drop(good(), "z_all") + [L("x_h1_again", "x", 0, 50, side="bottom")])
    assert res["penalty"] == 7.0                       # warning 2 + error 5
    assert dr.score(96, res) == 89.0 and dr.score(3, res) == 0.0
    assert res["counts"] == {"double_location": 1, "missing_overall": 1}


def test_issue_record_shape():
    i = run(drop(good(), "z_all"))["issues"][0]
    assert set(i) == {"kind", "rule", "catalog", "severity", "message", "items", "where_mm", "fix"}


# ---------------------------------------------------------------- the rule table in the docs
def _doc_rows():
    rows = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and re.fullmatch(r"DM\d+", cells[1]):
            rows[cells[0]] = (cells[1], cells[2], cells[3])
    return rows


def test_docs_list_every_dm_rule():
    rows = _doc_rows()
    assert set(rows) == set(dr.RULES)
    for kind, (rule, cat, sev, _) in dr.RULES.items():
        assert rows[kind] == (rule, cat, sev), kind


def test_rule_ids_are_dm1_to_dm16():
    assert sorted(int(v[0][2:]) for v in dr.RULES.values()) == list(range(1, 17))
    assert [k for k, v in dr.RULES.items() if v[3]] == ["style_mismatch"]


def test_dm_kinds_do_not_collide_with_drawcheck_except_closed_chain():
    from solidworks_mcp.automation.drawcheck import _RULES
    assert set(dr.RULES) & set(_RULES) == dr.COVERED_BY_DRAWCHECK


@pytest.mark.parametrize("kind", sorted(dr.RULES))
def test_describe(kind):
    d = {r["kind"]: r for r in dr.describe()}[kind]
    assert d["rule"] == dr.RULES[kind][0]
