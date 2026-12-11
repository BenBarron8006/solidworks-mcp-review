"""
Offline plate benchmark (SYNTHETIC; no SolidWorks).

A plate family with two identical Ø6 holes (A, B), a 4-hole Ø5 pattern, an asymmetric notch, two
configurations (LONG / SHORT), and equivalent metric and inch drawings. The design brief
(fixtures/plate/brief.json) and the answer key (fixtures/plate/answer_key.json) are separate files;
the key never comes from a drawing or a checker. Observations come from plate_obs.py.

Each case starts from a clean control that scores every requirement MET, changes one fact, and
asserts exactly which requirements change. The production scorer (benchmark.scoring.score_part)
and triage (benchmark.triage) are what run; the drawing-adapter decisions (which circle edge is a
hole's, which edge is the hole table's datum) are exercised on the real adapter code with fake COM.
"""

import json
from pathlib import Path

import pytest

import plate_obs as P
from benchmark import triage
from benchmark.registry import Part, validate
from benchmark.scoring import FAILED, MET, NOT_MEASURED, score_part

FIX = Path(__file__).resolve().parent / "fixtures" / "plate"


def load_part() -> Part:
    brief = json.loads((FIX / "brief.json").read_text(encoding="utf-8"))
    key = json.loads((FIX / "answer_key.json").read_text(encoding="utf-8"))
    data = {k: v for k, v in brief.items() if not k.startswith("_")}
    data["expected"] = key["expected"]
    validate(data, "plate")
    return Part(id=data["id"], tier=data["tier"], title=data["title"], description=data["description"],
                spec=data["spec"], expected=data["expected"], build=data["build"], raw=data)


PART = load_part()


def final_check():
    return {"score": 100.0, "issues": [], "reminders": [], "counts": {}, "final": True, "checks_skipped": []}


def score(obs, check="final"):
    chk = final_check() if check == "final" else check
    return score_part(PART, {"status": "ok", "check": chk, "items": {"observations": obs}})


def ident(ps):
    """requirement id -> status, identity requirements only."""
    return {r.id[3:]: r.status for r in ps.requirements if r.source == "identity"}


def req(ps, rid):
    return next(r for r in ps.requirements if r.id == "id:" + rid)


def changed(base, ps):
    now = ident(ps)
    return {k: now[k] for k in now if now[k] != base[k]}


# ---------------------------------------------------------------- the fixtures themselves
def test_brief_is_a_valid_part_spec():
    from solidworks_mcp.spec import validate_spec
    r = validate_spec(PART.spec)
    assert r["valid"] and not r["errors"], r["errors"]


def test_answer_key_is_independent_of_production_code():
    root = Path(__file__).resolve().parents[2]
    for f in list((root / "benchmark").rglob("*.py")) + list((root / "solidworks_mcp").rglob("*.py")):
        assert "answer_key" not in f.read_text(encoding="utf-8") or f.name == "identity.py", f
    key = json.loads((FIX / "answer_key.json").read_text(encoding="utf-8"))
    for r in key["expected"]["requirements"]:
        if r["kind"] in ("size", "location"):
            assert {"feature", "nominal", "units", "tol"} <= set(r), r
        if r["kind"] == "location":
            assert r["datum"] in key["expected"]["datums"] and r["axis"] in "xyz"


def test_key_records_feature_config_datum_axis_nominal_units_tolerance():
    exp = PART.expected
    assert exp["configuration"] == "LONG"
    a_x = next(r for r in exp["requirements"] if r["id"] == "A_x")
    assert (a_x["feature"], a_x["datum"], a_x["axis"], a_x["nominal"], a_x["units"]) == ("hole_A", "B", "x", 19.05, "mm")
    assert a_x["tol"]


# ---------------------------------------------------------------- clean controls: two schemes, two unit systems
@pytest.mark.parametrize("scheme", ["dims", "table"])
@pytest.mark.parametrize("units", ["mm", "inch"])
def test_clean_control_meets_every_requirement(scheme, units):
    ps = score(P.clean(scheme, units))
    bad = {k: v for k, v in ident(ps).items() if v != MET}
    assert not bad, [(r.id, r.status, r.detail) for r in ps.requirements if r.source == "identity" and r.status != MET]
    assert ps.overall.percent == 100.0


def test_metric_and_inch_drawings_are_equivalent():
    for scheme in ("dims", "table"):
        assert ident(score(P.clean(scheme, "mm"))) == ident(score(P.clean(scheme, "inch")))


def test_inch_display_is_converted():
    o = P.clean("table", "inch")
    p1 = next(r for r in o["tables"][0]["rows"] if r["feature"] == "P1")
    assert p1["y_text"] == "1.000"                      # 25.4 mm
    assert P.clean("table", "mm")["tables"][0]["rows"][2]["y_text"] == "25.4"


# ---------------------------------------------------------------- one fact per case
BASE = {s: ident(score(P.clean(s, "mm"))) for s in ("dims", "table")}


def test_case_dimension_on_the_other_6mm_hole():
    """D-A-DIA moved from hole A to hole B; it still shows Ø6."""
    o = P.variant(P.clean(), lambda o: P.ann(o, "D-A-DIA").update(attached=["hole_B"]))
    ps = score(o)
    assert changed(BASE["dims"], ps) == {"A_dia": FAILED}
    r = req(ps, "A_dia")
    assert r.evidence["attached"] == ["hole_B"] and r.evidence["annotation"] in ("D-A-DIA", "D-B-DIA")
    assert "hole_B" in r.detail and "hole_A" in r.detail


def test_case_symmetric_location_from_the_opposite_edge():
    """Hole A is 38.1 from the front edge and 38.1 from the back edge; the dimension uses the back."""
    o = P.variant(P.clean(), lambda o: P.ann(o, "D-A-Y").update(attached=["hole_A", "edge_back"]))
    ps = score(o)
    assert changed(BASE["dims"], ps) == {"A_y": FAILED}
    assert req(ps, "A_y").evidence["measured_from"] == ["edge_back"]


def _three_hole_pattern(o):
    pat = next(f for f in o["model"]["features"] if f["id"] == "pattern_P")
    pat["count"], pat["members"] = 3, ["P1", "P2", "P3"]
    o["annotations"] = [a for a in o["annotations"] if not a["id"].startswith("D-P4-")]


def test_case_three_holes_with_4x_callout():
    ps = score(P.variant(P.clean(), _three_hole_pattern))
    ch = changed(BASE["dims"], ps)
    assert ch["P_count"] == FAILED
    assert "P_dia" not in ch                             # the diameter is still right
    assert ch == {"P_count": FAILED, "P4_x": FAILED, "P4_y": FAILED}   # P4 is gone, so it has no location
    ev = req(ps, "P_count").evidence
    assert (ev["shown"], ev["model"], ev["expected"]) == (4, 3, 4)
    kinds = {f["requirement"]: f["kind"] for f in triage.diagnose(ps)}
    assert kinds["id:P_count"] == triage.MODEL_AND_ANNOTATION   # callout shows the spec, model is short


def test_case_25_4_shown_in_an_inch_table():
    """P1's Y is 25.4 mm; the inch table must show 1.000, not 25.4."""
    def bad(o):
        next(r for r in o["tables"][0]["rows"] if r["feature"] == "P1")["y_text"] = "25.4"
    base = ident(score(P.clean("table", "inch")))
    ps = score(P.variant(P.clean("table", "inch"), bad))
    assert changed(base, ps) == {"P1_y": FAILED}
    ev = req(ps, "P1_y").evidence
    assert ev["shown"] == "25.4" and ev["expected_text"] == "1.000"
    # the metric drawing shows 25.4 for the same requirement and passes
    assert ident(score(P.clean("table", "mm")))["P1_y"] == MET


def test_case_wrong_configuration_is_found_before_any_geometry_repair():
    def short(o):
        o["views"][0]["configuration"] = "SHORT"
        o["model"]["configuration"] = "SHORT"
        P.ann(o, "D-LEN").update(display="114.3", value_raw=0.1143)
    ps = score(P.variant(P.clean(), short))
    assert changed(BASE["dims"], ps) == {"cfg": FAILED, "length": FAILED}
    findings = triage.diagnose(ps)
    assert findings[0]["kind"] == "configuration_mismatch" and findings[0]["requirement"] == "id:cfg"
    assert "SHORT" in findings[0]["detail"] and "LONG" in findings[0]["detail"]
    later = findings[1:]
    assert later and all(f["kind"] == "blocked_by_configuration" for f in later)
    assert not any(f["kind"] in (triage.MODEL_DEFECT, triage.MODEL_AND_ANNOTATION) for f in findings)


@pytest.mark.parametrize("how", ["row", "tag"])
def test_case_hole_table_loses_one_location(how):
    def drop(o):
        rows = o["tables"][0]["rows"]
        i = next(i for i, r in enumerate(rows) if r["feature"] == "P3")
        if how == "row":
            del rows[i]
        else:
            rows[i]["tag"] = ""
    ps = score(P.variant(P.clean("table"), drop))
    ch = changed(BASE["table"], ps)
    assert {k for k, v in ch.items() if v == FAILED} >= {"P3_x", "P3_y"}
    assert set(ch) - {"P3_x", "P3_y"} <= {"P_count"}    # a removed row also lowers the table's count
    for rid in ("P3_x", "P3_y"):
        assert "P3" in req(ps, rid).detail
    if how == "tag":
        assert set(ch) == {"P3_x", "P3_y"}


@pytest.mark.parametrize("check,state", [
    ({}, "malformed"),
    ("not a dict", "malformed"),
    ({"score": 100, "issues": "none"}, "malformed"),
    ({"score": 100, "issues": [], "final": False}, "non_final"),
    ({"score": 100, "issues": []}, "non_final"),
    ({"score": 100, "issues": [], "final": True, "checks_skipped": ["count_mismatch"]}, "partial"),
])
def test_case_unusable_checker_result_earns_no_credit(check, state):
    ps = score(P.clean(), check=check)
    assert ps.checker_state == state
    full = score(P.clean())
    checks = {r.id: r.status for r in ps.requirements if r.source == "check"}
    full_checks = {r.id: r.status for r in full.requirements if r.source == "check"}
    if state == "malformed":
        assert set(checks.values()) == {NOT_MEASURED}
    elif state == "non_final":
        assert checks["check:D5"] == NOT_MEASURED and checks["check:D2:final"] == NOT_MEASURED
        assert checks["check:S2"] == MET
    else:
        assert checks["check:D18"] == NOT_MEASURED and checks["check:S2"] == MET
    assert all(full_checks[k] == MET for k in full_checks)
    assert ps.overall.total < full.overall.total          # withheld, not passed
    assert ident(ps) == ident(full)                       # observation facts are unaffected
    assert triage.diagnose(ps)[0]["kind"] == "checker_" + state


def test_case_reordered_observations_and_an_unrelated_feature():
    def shuffle(o):
        o["annotations"].reverse()
        o["views"].reverse()
        o["model"]["features"].reverse()
        o["model"]["features"].append({"id": "fillet_X", "type": "fillet", "radius": 1.0})
        o["annotations"].insert(3, {"id": "D-FIL", "kind": "radius", "view": "V-TOP", "attached": ["fillet_X"],
                                    "attach_state": "ok", "value_raw": 0.001, "raw_units": "m", "display": "R1"})
        o["annotations"].insert(0, {"id": "D-EXTRA", "kind": "diameter", "view": "V-TOP", "attached": ["boss_Z"],
                                    "attach_state": "ok", "value_raw": 0.006, "raw_units": "m", "display": "Ø6"})
    for scheme in ("dims", "table"):
        ps = score(P.variant(P.clean(scheme), shuffle))
        assert ident(ps) == BASE[scheme]
        assert [r.detail for r in ps.requirements] == [r.detail for r in score(P.variant(P.clean(scheme), shuffle)).requirements]


def test_numeric_match_without_attachment_evidence_is_not_a_pass():
    def unknown(o):
        a = P.ann(o, "D-A-DIA")
        a.pop("attached")
        a["attach_state"] = "unknown"
    ps = score(P.variant(P.clean(), unknown))
    assert changed(BASE["dims"], ps) == {"A_dia": NOT_MEASURED}


def test_dangling_dimension_fails():
    ps = score(P.variant(P.clean(), lambda o: P.ann(o, "D-B-X").update(attach_state="dangling")))
    assert changed(BASE["dims"], ps) == {"B_x": FAILED} and "dangling" in req(ps, "B_x").detail


def test_no_observations_leaves_identity_requirements_unmeasured():
    ps = score_part(PART, {"status": "ok", "check": final_check(), "items": {}})
    assert set(ident(ps).values()) == {NOT_MEASURED}


def test_spec_model_drawing_resolution():
    assert triage.resolve(6, 6, 8) == triage.ANNOTATION_REPAIR
    assert triage.resolve(6, 8, 8) == triage.MODEL_DEFECT
    assert triage.resolve(6, 8, 6) == triage.MODEL_AND_ANNOTATION
    assert triage.resolve(6, 6, 6) == triage.CONSISTENT
    assert triage.resolve(None, 6, 8) == triage.DESIGN_DECISION
    assert triage.resolve(6, 6, 8, ambiguous=True) == triage.DESIGN_DECISION


# ---------------------------------------------------------------- the drawing adapter, with fake COM
class _Arr:
    def __init__(self, data):
        self.ArrayData = data


class _Curve:
    def __init__(self, center=None, r=None, line=None):
        self.IsCircle, self.IsLine = center is not None, line is not None
        if center is not None:
            self.CircleParams = (*center, 0.0, 0.0, 1.0, r)
        self.line = line


class _Edge:
    def __init__(self, eid, curve):
        self.id, self.GetCurve = eid, curve

    def GetClosestPointOn(self, x, y, z):
        if self.GetCurve.IsCircle:
            c = self.GetCurve.CircleParams
            return (c[0], c[1], c[2])
        (x0, y0), (x1, y1) = self.GetCurve.line
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
        return (x0 + t * dx, y0 + t * dy, z)


def _plate_edges(order=None):
    """Top view of the plate, model metres; identity transform (view axes = model X, Y; out of sheet +Z)."""
    m = 0.001
    edges = [_Edge(h, _Curve(center=(x * m, y * m, 0.009525), r=d / 2 * m)) for h, (x, y, d) in P.HOLES.items()]
    L, W = 127 * m, 76.2 * m
    edges += [_Edge("edge_left", _Curve(line=((0, 0), (0, W)))), _Edge("edge_right", _Curve(line=((L, 0), (L, W)))),
              _Edge("edge_front", _Curve(line=((0, 0), (L, 0)))), _Edge("edge_back", _Curve(line=((0, W), (L, W))))]
    if order:
        edges = [next(e for e in edges if e.id == i) for i in order] + [e for e in edges if e.id not in order]
    return edges


class _View:
    def __init__(self, edges):
        self.edges, self.Name = edges, "V-TOP"
        self.ModelToViewTransform = _Arr([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1.0])
        self.attempts = []

    def GetVisibleEntities2(self, comp, kind):
        return list(self.edges)

    def SelectEntity(self, e, append):
        ok = e is not None
        self.attempts.append((getattr(e, "id", None), bool(append), ok))
        return ok


@pytest.fixture
def adapter(monkeypatch):
    import win32com.client
    from fakesw import Var
    from solidworks_mcp.automation import SolidWorksAutomation
    monkeypatch.setattr(win32com.client, "VARIANT", Var, raising=False)
    return SolidWorksAutomation()


@pytest.mark.parametrize("order", [None, ["hole_B", "hole_A"], ["hole_A", "hole_B"]])
def test_adapter_picks_the_requested_6mm_hole_not_its_twin(adapter, order):
    v = _View(_plate_edges(order))
    for name in ("hole_A", "hole_B"):
        x, y, d = P.HOLES[name]
        h = {"center": (x / 1000, y / 1000, 0.009525), "foot": (x / 1000, y / 1000, 0.0), "dia": d / 1000,
             "axis": (0, 0, 1)}
        e = adapter._pd_hole_edge(v, h)
        assert e is not None and e.id == name


class _Table:
    def __init__(self, rows):
        self.rows = rows
        self.RowCount, self.ColumnCount = len(rows), len(rows[0])

    def Text(self, r, c):
        return self.rows[r][c]


class _Drw:
    def __init__(self, view):
        self.view = view
        self.SelectionManager = type("SM", (), {"SetSelectedObjectMark": lambda *a: True})()

    def ActivateView(self, name):
        return True

    def ClearSelection2(self, *a):
        return True


@pytest.mark.parametrize("order", [None, ["edge_right", "edge_back", "edge_front", "edge_left"]])
def test_adapter_hole_table_selects_the_datum_corner_edge_first(adapter, monkeypatch, tmp_path, order):
    """add_hole_table(datum at the B/C corner): the first selection is the datum edge nearest the corner
    (left or front, never the opposite right/back edge), then every circle, in a recorded order."""
    v = _View(_plate_edges(order))
    drw = _Drw(v)
    tmpl = tmp_path / "t.sldholtbt"
    tmpl.write_text("x")
    monkeypatch.setattr(adapter, "_d2_view", lambda view: (drw, v, None), raising=False)
    v.InsertHoleTable3 = lambda *a: _Table([["TAG", "X", "Y", "SIZE"], ["A1", "19.05", "38.1", "Ø6 THRU"]])
    r = adapter.add_hole_table(0, 0, 0, 10, 10, template=str(tmpl), unit="mm")
    assert r["success"], r
    first = v.attempts[0]
    assert first[0] in ("edge_left", "edge_front") and first[1] is False and first[2] is True
    circles = [a[0] for a in v.attempts[1:]]
    assert sorted(circles) == sorted(P.HOLES) and all(a[1] for a in v.attempts[1:])
    assert r["data"]["rows"][1][0] == "A1"
    assert not any(a[0] in ("edge_right", "edge_back") for a in v.attempts)
