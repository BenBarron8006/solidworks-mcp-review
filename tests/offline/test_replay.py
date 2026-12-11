"""
Offline replay (benchmark/replay.py) and its first regression. SYNTHETIC fixtures only; nothing was
captured from SolidWorks. See docs/REPLAY.md.

Regression: the dimension meant for hole A (Ø6) is attached to hole B (also Ø6). Control and defect
differ in exactly one recorded fact (the attachment); requirement, geometry, units and displayed
value are identical. The expected outcome comes from a separate record (plate_hole_a_dim.expected.json)
derived from the approved spec, never from a checker's verdict. Replay calls the production scorer
(benchmark.scoring.score_part); only the COM observation boundary is substituted.
"""

import copy
import json
from pathlib import Path

import pytest

import win32com.client
from benchmark import replay
from benchmark.scoring import FAILED, MET, NOT_MEASURED, _find
from fakesw import Var
from test_plate_benchmark import PART

FIX = Path(__file__).resolve().parent / "fixtures" / "replay"
EXP = replay.load_expected(FIX / "plate_hole_a_dim.expected.json")
SCOPE = EXP["requirements_in_scope"]


def load(name):
    return replay.load_fixture(FIX / name)


def statuses(fx):
    ps = replay.replay_checker(fx, PART, SCOPE)
    return {r.id[3:]: r for r in ps.requirements if r.source == "identity"}


# ---------------------------------------------------------------- the fixtures
def test_fixtures_are_labelled_synthetic_versioned_and_private_free():
    for f in sorted(FIX.glob("*.json")):
        if f.name.endswith(".expected.json"):
            continue
        fx = replay.load_fixture(f)                         # validates schema, provenance, privacy
        assert fx["provenance"]["origin"] == "synthetic"
        assert "SYNTHETIC" in fx["provenance"]["notes"]
        assert fx["provenance"]["solidworks"] == {"version": None, "service_pack": None}


def test_control_and_defect_differ_in_exactly_one_fact():
    a = load("plate_hole_a_dim.control.json")["inputs"]
    b = load("plate_hole_a_dim.on_hole_b.json")["inputs"]
    diffs = []

    def walk(x, y, path):
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                walk(x.get(k), y.get(k), path + [k])
        elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
            for i, (p, q) in enumerate(zip(x, y)):
                walk(p, q, path + [i])
        elif x != y:
            diffs.append((path, x, y))
    walk(a, b, [])
    assert len(diffs) == 1, diffs
    path, before, after = diffs[0]
    assert path[-2:] == ["attached", 0] and before == "hole_A" and after == "hole_B"
    ann = b["observations"]["annotations"][path[2]]
    assert ann["id"] == "D-A-DIA" and ann["display"] == "Ø6" and ann["value_raw"] == 0.006


def test_fixture_without_provenance_or_with_a_path_is_rejected():
    fx = load("plate_hole_a_dim.control.json")
    bad = copy.deepcopy(fx)
    del bad["provenance"]["repo_commit"]
    with pytest.raises(replay.FixtureError):
        replay.validate_fixture(bad)
    bad = copy.deepcopy(fx)
    bad["inputs"]["observations"]["drawing"]["id"] = r"C:\Users\someone\plate.SLDDRW"
    with pytest.raises(replay.FixtureError):
        replay.validate_fixture(bad)
    bad = copy.deepcopy(fx)
    bad["expected"] = {"A_dia": "met"}
    with pytest.raises(replay.FixtureError):
        replay.validate_fixture(bad)


# ---------------------------------------------------------------- the regression
def test_control_passes():
    st = statuses(load("plate_hole_a_dim.control.json"))
    assert set(st) == set(SCOPE)
    assert {k: r.status for k, r in st.items()} == {k: MET for k in SCOPE}


def test_defect_reports_the_requirement_and_the_wrong_entity():
    ctrl = statuses(load("plate_hole_a_dim.control.json"))
    bad = statuses(load("plate_hole_a_dim.on_hole_b.json"))
    want = EXP["fixtures"]["plate_hole_a_dim.on_hole_b.json"]["changed"]
    changed = {k: r for k, r in bad.items() if r.status != ctrl[k].status}
    assert set(changed) == set(want) == {"A_dia"}
    r = bad["A_dia"]
    assert r.status == want["A_dia"]["status"] == FAILED
    assert r.evidence["attached"] == [want["A_dia"]["wrong_entity"]]
    assert r.evidence["expected_entities"] == [want["A_dia"]["approved_entity"]]
    # unrelated requirements keep their results (B_dia may now cite either Ø6 on hole B: both are)
    for k in SCOPE:
        if k != "A_dia":
            assert bad[k].status == ctrl[k].status
            if k != "B_dia":
                assert bad[k].detail == ctrl[k].detail


def test_missing_attachment_evidence_is_unmeasured_not_a_pass():
    ctrl = statuses(load("plate_hole_a_dim.control.json"))
    st = statuses(load("plate_hole_a_dim.no_attachment.json"))
    want = EXP["fixtures"]["plate_hole_a_dim.no_attachment.json"]["changed"]
    assert {k: r.status for k, r in st.items() if r.status != ctrl[k].status} == \
        {k: v["status"] for k, v in want.items()} == {"A_dia": NOT_MEASURED}


def test_a_value_only_match_would_have_passed_the_defect():
    """Sensitivity: the original defect is invisible to value matching. The legacy value-only finder
    (scoring._find) still finds a Ø6 for 'hole A' in the defective drawing, so only the attachment
    identity (the one recorded fact that changed) can catch it."""
    obs = load("plate_hole_a_dim.on_hole_b.json")["inputs"]["observations"]
    legacy = [{"kind": "diameter", "value": a["display"].replace("Ø", "") + "mm"}
              for a in obs["annotations"] if a["kind"] == "diameter"]
    assert _find(legacy, 6.0, "diameter", "mm")
    hist = load("plate_hole_a_dim.on_hole_b.json")["historical_output"]
    assert hist["A_dia"] == "met"                                    # kept for diagnosis only ...
    assert statuses(load("plate_hole_a_dim.on_hole_b.json"))["A_dia"].status == FAILED   # ... never the answer


def test_replay_is_deterministic_and_order_independent():
    fx = load("plate_hole_a_dim.on_hole_b.json")
    first = {k: (r.status, r.detail) for k, r in statuses(fx).items()}
    again = {k: (r.status, r.detail) for k, r in statuses(fx).items()}
    shuffled = copy.deepcopy(fx)
    o = shuffled["inputs"]["observations"]
    o["annotations"].reverse()
    o["views"].reverse()
    o["model"]["features"].reverse()
    third = {k: (r.status, r.detail) for k, r in statuses(shuffled).items()}
    assert first == again == third


def test_replay_scores_the_recorded_check_input():
    """The check_drawing data in the fixture is the checker input actually consumed: a non-final one
    withholds credit exactly as in a live run."""
    fx = load("plate_hole_a_dim.control.json")
    fx["inputs"]["check"]["final"] = False
    ps = replay.replay_checker(fx, PART, SCOPE)
    assert ps.checker_state == "non_final"


# ---------------------------------------------------------------- the adapter boundary
@pytest.fixture
def automation(monkeypatch):
    from solidworks_mcp.automation import SolidWorksAutomation
    monkeypatch.setattr(win32com.client, "VARIANT", Var, raising=False)
    return SolidWorksAutomation()


def test_adapter_replay_reproduces_ordered_selection_attempts(automation, tmp_path):
    fx = load("plate_hole_table.selection.json")
    exp = json.loads((FIX / "plate_hole_table.expected.json").read_text())["fixtures"]["plate_hole_table.selection.json"]
    tmpl = tmp_path / "holes.sldholtbt"
    tmpl.write_text("x")
    fx["inputs"]["request"]["template"] = str(tmpl)       # supplied at replay time, never stored
    out = replay.replay_selection(fx, automation)
    att = out["attempts"]
    assert att[0]["entity"] in exp["first_selection"]["one_of"] and att[0]["append"] is exp["first_selection"]["append"]
    assert not any(a["entity"] in exp["never_selected"] for a in att)
    assert att == fx["recorded_attempts"]                 # same candidates, same order, same returns
    # a recorded selection failure is now reported instead of silently losing a row
    r = out["result"]
    assert r["success"] and r["data"]["selection_failed"] == exp["selection_failed_reported"]
    assert "could not be selected" in r["message"]


def test_import_helpers_anonymize_and_minimize():
    raw = {"drawing": {"id": r"C:\Users\someone\Plate.SLDDRW", "display_units": "mm"},
           "views": [{"id": "Drawing View1", "configuration": "LONG"}],
           "annotations": [{"id": "D1", "attached": ["hole_A"]}, {"id": "D9", "attached": ["fillet_X"]}],
           "tables": [], "model": {"features": [{"id": "hole_A"}, {"id": "fillet_X"}]}}
    anon = replay.anonymize(raw)
    assert anon["drawing"]["id"] == "DOC-1" and not replay.privacy_problems(anon)
    small = replay.minimize(anon, ["hole_A"])
    assert [a["id"] for a in small["annotations"]] == ["D1"]
    assert [f["id"] for f in small["model"]["features"]] == ["hole_A"]
