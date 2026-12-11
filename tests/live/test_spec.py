"""plan_part / verify_against_spec on a scratch plate."""
import pytest

from test_basic_features import make_block

pytestmark = pytest.mark.live

SPEC = {
    "schema": "solidworks-mcp/part-spec@1",
    "name": "spec-plate",
    "units": "mm",
    "datum": "bbox_center",
    "envelope": {"size": [100, 60, 8], "tol": 0.1},
    "features": [
        {"id": "H1", "type": "hole", "diameter": 5.5, "depth": "thru", "axis": "z",
         "positions": [[-30, 0], [30, 0]], "tol": 0.3, "position_tol": 0.2,
         "cbore": {"diameter": 10, "depth": 5}},
    ],
}


def test_plan_and_verify(scratch):
    s = scratch
    make_block(s, 100, 60, 8)
    p = s.data("plan_part", spec=SPEC)
    assert [st["feature"] for st in p["build_order"] if "feature" in st] == ["H1"]
    assert "analyze_part" in p["observations"]

    bad = s.do("plan_part", spec={"schema": "solidworks-mcp/part-spec@1", "units": "mm", "features": []},
               expect=False)
    assert not bad["success"] and "name" in bad["message"]

    v1 = s.data("verify_against_spec")              # the plan_part spec is kept
    print("V1", v1["score_pct"], [(r["id"], r["status"]) for r in v1["requirements"]])
    assert not v1["passed"]                          # no holes yet
    assert any(r["feature"] == "H1" and r["status"] == "missed" for r in v1["requirements"])
    env = [r for r in v1["requirements"] if r["feature"] in (None, "", "envelope") or "envelope" in r["id"]]
    assert env and all(r["status"] == "met" for r in env), env

    s.do("hole_wizard", "counterbore", "M5", [[-30, 0, 8], [30, 0, 8]], end="through")
    v2 = s.data("verify_against_spec")
    print("V2", v2["score_pct"], [(r["id"], r["status"], r.get("observed")) for r in v2["requirements"]])
    assert v2["passed"], [r for r in v2["requirements"] if r["status"] != "met"]
    ch = v2["changes_since_last_verify"]
    assert ch["changed"] and ch["holes"]["added"], ch
