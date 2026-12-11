"""compare(spec, observed) on hand-written observed dicts (no SolidWorks)."""

import json
from pathlib import Path

import pytest

import spec_observed as so
from solidworks_mcp.spec import SCHEMA_ID, compare

DOCS = Path(__file__).resolve().parents[2] / "docs" / "spec_examples"


def load(name):
    return json.loads((DOCS / f"{name}.json").read_text())


def req(res, rid):
    hits = [r for r in res["requirements"] if r["id"] == rid]
    assert hits, f"no requirement {rid}: {[r['id'] for r in res['requirements']]}"
    return hits[0]


def statuses(res):
    return {r["id"]: r["status"] for r in res["requirements"]}


# ------------------------------------------------------------------ the good plate
def test_plate_matches_its_spec():
    res = compare(load("mounting_plate"), so.plate_observed())
    missed = [r for r in res["requirements"] if r["status"] == "missed"]
    assert not missed, missed
    assert res["valid"] and res["passed"] and res["score_pct"] == 100.0
    # chamfer size and thread length can't be read: honest unverified, not met
    unv = {r["id"] for r in res["requirements"] if r["status"] == "unverified"}
    assert unv == {"C1.size", "T1.depth"}
    assert res["complete"] is False
    assert res["coverage_pct"] == pytest.approx(100.0 * (res["total"] - 2) / res["total"], abs=0.1)
    assert res["unexpected_holes"] == []
    assert res["missing_observations"] == []


def test_plate_requirements_cover_every_feature():
    res = compare(load("mounting_plate"), so.plate_observed())
    st = statuses(res)
    for rid in ["envelope.x", "envelope.y", "envelope.z", "part.material",
                "H1.diameter", "H1.count", "H1.depth", "H1.cbore.diameter", "H1.cbore.depth",
                "H1.position[0]", "H1.position[3]", "H2.depth", "T1.present", "T1.diameter_fit", "T1.count",
                "S1.width", "S1.length", "S1.depth", "S1.position[0]",
                "P1.depth", "P1.floor_area", "P1.corner_radius", "P1.length", "P1.width", "P1.position[0]",
                "F1.radius", "F1.count", "C1.present"]:
        assert st.get(rid) == "met", (rid, st.get(rid))
    assert res["features"]["H1"]["status"] == "met"
    assert res["features"]["C1"]["status"] == "partial"     # present met, size unverified
    assert req(res, "H1.position[2]")["observed"] == [10.0, 50.0]   # reported in the spec's datum frame
    assert req(res, "S1.length")["observed"] == pytest.approx(30.0)
    assert req(res, "P1.length")["observed"] == pytest.approx(20.0)
    assert req(res, "P1.width")["observed"] == pytest.approx(12.0)
    assert req(res, "T1.count")["observed"] == 2      # count follows H2


def test_thread_without_on_matches_by_diameter():
    spec = load("mounting_plate")
    t = spec["features"][2]
    del t["on"]
    t.update(axis="z", positions=[[50, 10], [50, 50]])
    res = compare(spec, so.plate_observed())
    st = statuses(res)
    assert st["T1.diameter_fit"] == st["T1.count"] == st["T1.position[0]"] == st["T1.position[1]"] == "met"
    assert st["H2.count"] == "met"                     # the hole feature still owns the drilled holes


def test_unwrapped_tool_data_works_too():
    a = compare(load("mounting_plate"), so.plate_observed(wrapped=True))
    b = compare(load("mounting_plate"), so.plate_observed(wrapped=False))
    assert statuses(a) == statuses(b)


def test_failed_tool_result_is_ignored():
    obs = so.plate_observed()
    obs["list_faces"] = {"success": False, "message": "Error: no part", "error_code": 1}
    res = compare(load("mounting_plate"), obs)
    assert req(res, "F1.radius")["status"] == "unverified"
    assert "list_faces" in res["missing_observations"]
    assert "list_faces" not in res["sources"]


# ------------------------------------------------------------------ misses
def test_hole_out_of_position():
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["hole_groups"][0]["centers"][1] = [40.3, -20.0, 12.0]   # 0.3 off
    res = compare(load("mounting_plate"), obs)
    r = req(res, "H1.position[1]")
    assert r["status"] == "missed"
    assert r["deviation"] == pytest.approx(0.6)       # zone diameter
    assert r["tol"] == [0, 0.2]
    assert req(res, "H1.count")["status"] == "met"     # the hole is there, just in the wrong place
    assert res["features"]["H1"]["status"] == "partial"
    assert not res["passed"] and res["score_pct"] < 100


def test_wrong_diameter_reports_nearest():
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["hole_groups"][1]["diameter"] = 5.0
    res = compare(load("mounting_plate"), obs)
    r = req(res, "H2.diameter")
    assert r["status"] == "missed" and r["observed"] == 5.0
    assert req(res, "H2.count")["status"] == "missed"
    # the thread in H2 can't be checked when H2 isn't found
    assert req(res, "T1.diameter_fit")["status"] == "missed"
    assert res["features"]["H2"]["status"] == "missed"


def test_blind_hole_where_thru_wanted():
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["hole_groups"][0]["thru"] = False
    obs["analyze_part"]["data"]["hole_groups"][0]["depth"] = 10.0
    res = compare(load("mounting_plate"), obs)
    assert req(res, "H1.depth")["status"] == "missed"


def test_depth_tolerance_band():
    spec = load("mounting_plate")
    spec["features"][1]["tol"] = {"plus": 0.0, "minus": 0.2}
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["hole_groups"][1]["depth"] = 10.05
    assert req(compare(spec, obs), "H2.depth")["status"] == "missed"
    obs["analyze_part"]["data"]["hole_groups"][1]["depth"] = 9.85
    r = req(compare(spec, obs), "H2.depth")
    assert r["status"] == "met" and r["deviation"] == pytest.approx(-0.15) and r["tol"] == [-0.2, 0.0]


def test_missing_counterbore_and_unwanted_counterbore():
    obs = so.plate_observed()
    g = obs["analyze_part"]["data"]["hole_groups"][0]
    g["cbore_diameter"] = g["cbore_depth"] = None
    res = compare(load("mounting_plate"), obs)
    assert req(res, "H1.cbore.diameter")["status"] == "missed"
    spec = load("mounting_plate")
    del spec["features"][0]["cbore"]
    res = compare(spec, so.plate_observed())
    assert req(res, "H1.cbore")["status"] == "missed"


def test_envelope_and_material_misses():
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["size"] = [100.0, 60.0, 12.5]
    obs["get_mass_properties"]["data"]["material"] = "<not specified>"
    res = compare(load("mounting_plate"), obs)
    assert req(res, "envelope.z")["status"] == "missed"
    assert req(res, "envelope.z")["deviation"] == pytest.approx(0.5)
    assert req(res, "part.material")["status"] == "missed"


def test_material_aliases():
    obs = so.plate_observed()
    obs["get_mass_properties"]["data"]["material"] = "6061 Alloy"
    assert req(compare(load("mounting_plate"), obs), "part.material")["status"] == "met"
    obs["get_mass_properties"]["data"]["material"] = "AISI 304"
    assert req(compare(load("mounting_plate"), obs), "part.material")["status"] == "missed"


def test_slot_too_long():
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["hole_groups"][2]["centers"] = [[-12.0, 0.0, 12.0], [12.0, 0.0, 12.0]]
    res = compare(load("mounting_plate"), obs)
    assert req(res, "S1.length")["status"] == "missed"
    assert "not the right distance" in req(res, "S1.width")["note"]
    # the unmatched end arcs are left over
    assert {h["diameter"] for h in res["unexpected_holes"]} == {8.0}


def test_pocket_too_shallow_and_missing_corner():
    obs = so.plate_observed()
    obs["list_faces"]["data"]["faces"][2]["point_mm"] = [-25.0, 0.0, 8.5]
    obs["analyze_part"]["data"]["hole_groups"][3]["centers"].pop()
    res = compare(load("mounting_plate"), obs)
    assert req(res, "P1.depth")["status"] == "missed"
    assert req(res, "P1.depth")["observed"] == pytest.approx(3.5)
    r = req(res, "P1.corner_radius")
    assert r["status"] == "missed" and "3 of 4" in r["note"]


def test_missing_fillets_and_chamfer_feature():
    obs = so.plate_observed()
    faces = obs["list_faces"]["data"]["faces"]
    obs["list_faces"]["data"]["faces"] = [f for f in faces if f.get("diameter_mm") != 10.0]
    obs["list_features"]["data"]["features"] = [f for f in obs["list_features"]["data"]["features"]
                                                if f["type"] != "Chamfer"]
    res = compare(load("mounting_plate"), obs)
    assert req(res, "F1.radius")["status"] == "missed"
    assert req(res, "C1.present")["status"] == "missed"


def test_too_few_fillets():
    obs = so.plate_observed()
    obs["list_faces"]["data"]["faces"] = [f for f in obs["list_faces"]["data"]["faces"] if f["index"] != 13]
    res = compare(load("mounting_plate"), obs)
    assert req(res, "F1.radius")["status"] == "met"
    assert req(res, "F1.count")["status"] == "missed" and req(res, "F1.count")["observed"] == 3


def test_thread_without_thread_feature():
    obs = so.plate_observed()
    obs["list_features"]["data"]["features"] = [f for f in obs["list_features"]["data"]["features"]
                                                if f["type"] != "CosmeticThread"]
    r = req(compare(load("mounting_plate"), obs), "T1.present")
    assert r["status"] == "unverified" and "Hole Wizard" in r["note"]


def test_thread_hole_too_big():
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["hole_groups"][1]["diameter"] = 5.0     # drilled at major diameter
    spec = load("mounting_plate")
    spec["features"][1]["diameter"] = 5.0
    r = req(compare(spec, obs), "T1.diameter_fit")
    assert r["status"] == "missed" and r["observed"] == 5.0


# ------------------------------------------------------------------ partial observations, score
def test_only_analyze_part():
    obs = {"analyze_part": so.plate_observed()["analyze_part"]}
    res = compare(load("mounting_plate"), obs)
    st = statuses(res)
    assert st["H1.position[0]"] == "met"
    for rid in ("F1.radius", "C1.present", "part.material", "T1.present", "P1.depth"):
        assert st[rid] == "unverified", rid
    assert res["score_pct"] == 100.0 and res["passed"] and not res["complete"]
    assert set(res["missing_observations"]) == {"list_features", "get_mass_properties", "list_faces"}


def test_nothing_observed():
    res = compare(load("mounting_plate"), {})
    assert res["met"] == res["missed"] == 0
    assert res["score_pct"] is None and res["coverage_pct"] == 0.0
    assert all(f["status"] == "unverified" for f in res["features"].values())
    assert "analyze_part" in res["missing_observations"]


def test_score_counts_met_over_decided():
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["size"] = [100.0, 61.0, 12.0]
    res = compare(load("mounting_plate"), obs)
    assert res["missed"] == 1
    assert res["score_pct"] == pytest.approx(round(100.0 * res["met"] / (res["met"] + 1), 1))
    assert res["features"]["envelope"]["status"] == "partial"
    assert res["features"]["envelope"]["diffs"][0]["id"] == "envelope.y"


def test_invalid_spec():
    res = compare({"name": "x"}, so.plate_observed())
    assert res["valid"] is False and res["errors"] and res["score_pct"] is None


# ------------------------------------------------------------------ recognize_holes fallback
def test_recognize_holes_fallback():
    obs = so.plate_observed()
    del obs["analyze_part"]
    obs["recognize_holes"] = so.plate_recognize_holes()
    res = compare(load("mounting_plate"), obs)
    st = statuses(res)
    # bbox (datum) and envelope still come from get_mass_properties
    assert st["envelope.x"] == "met" and st["H1.position[0]"] == "met"
    assert st["H1.cbore.diameter"] == "met" and st["H1.cbore.depth"] == "met"
    assert st["H1.depth"] == "met"          # 5.5 + 6.5 = 12 = part thickness -> thru
    assert st["H2.depth"] == "met"
    assert st["S1.length"] == "met" and st["P1.corner_radius"] == "met"
    assert not [r for r in res["requirements"] if r["status"] == "missed"]


def test_import_step_source():
    spec = {"schema": SCHEMA_ID, "name": "imp", "units": "mm", "envelope": {"size": [100, 60, 12]},
            "features": [{"id": "H", "type": "hole", "diameter": 4.2, "depth": 10, "count": 2}]}
    obs = {"import_step": {"title": "x", "bodies": 1, "volume_mm3": 1.0, "size_mm": [100.0, 60.0, 12.0],
                           "holes": so.plate_recognize_holes()["holes"]}}
    res = compare(spec, obs)
    assert statuses(res) == {"envelope.x": "met", "envelope.y": "met", "envelope.z": "met",
                             "H.diameter": "met", "H.count": "met", "H.depth": "met"}
    assert len(res["unexpected_holes"]) == 10    # the rest of the plate's arcs and holes


# ------------------------------------------------------------------ datums, units, strict, bolt circle
def test_origin_datum():
    spec = {"schema": SCHEMA_ID, "name": "o", "units": "mm",
            "features": [{"id": "H", "type": "hole", "diameter": 6.6, "depth": "thru", "axis": "z",
                          "positions": [[-40, -20], [40, -20], [-40, 20], [40, 20]],
                          "cbore": {"diameter": 11, "depth": 6.5}}]}
    res = compare(spec, so.plate_observed())
    assert all(r["status"] == "met" for r in res["requirements"])
    spec["datum"] = "bbox_center"
    assert compare(spec, so.plate_observed())["passed"]     # bbox centre is (0, 0, 6): same lines
    spec["datum"] = "bbox_min"
    assert not compare(spec, so.plate_observed())["passed"]


def test_3d_positions():
    spec = {"schema": SCHEMA_ID, "name": "o", "units": "mm",
            "features": [{"id": "H", "type": "hole", "diameter": 4.2, "depth": 10,
                          "positions": [[0, -20, 3], [0, 20, 99]]}]}
    assert compare(spec, so.plate_observed())["passed"]    # height along the axis does not matter


def test_inch_spec_against_mm_tools():
    spec = {"schema": SCHEMA_ID, "name": "in", "units": "inch", "datum": "bbox_min",
            "envelope": {"size": [3.937, 2.362, 0.4724], "tol": 0.001},
            "features": [{"id": "H", "type": "hole", "diameter": 0.2598, "depth": "thru", "axis": "z",
                          "tol": 0.001, "position_tol": 0.004,
                          "positions": [[0.3937, 0.3937], [3.5433, 0.3937], [0.3937, 1.9685], [3.5433, 1.9685]],
                          "cbore": {"diameter": 0.4331, "depth": 0.2559}}]}
    res = compare(spec, so.plate_observed())
    assert res["passed"], [r for r in res["requirements"] if r["status"] != "met"]
    assert req(res, "H.diameter")["observed"] == pytest.approx(6.6 / 25.4, abs=1e-4)


def test_analyze_part_in_inches():
    obs = so.plate_observed()
    ap = obs["analyze_part"]["data"]
    ap["unit"] = "inch"
    ap["size"] = [v / 25.4 for v in ap["size"]]
    ap["bbox_min"] = [v / 25.4 for v in ap["bbox_min"]]
    ap["bbox_max"] = [v / 25.4 for v in ap["bbox_max"]]
    for g in ap["hole_groups"]:
        for k in ("diameter", "depth", "cbore_diameter", "cbore_depth"):
            if g[k]:
                g[k] /= 25.4
        g["centers"] = [[v / 25.4 for v in c] for c in g["centers"]]
    res = compare(load("mounting_plate"), obs)
    assert not [r for r in res["requirements"] if r["status"] == "missed"]


def test_strict_flags_extra_holes():
    spec = load("mounting_plate")
    spec["strict"] = True
    assert req(compare(spec, so.plate_observed()), "part.no_extra_holes")["status"] == "met"
    obs = so.plate_observed()
    obs["analyze_part"]["data"]["hole_groups"].append(
        {"count": 1, "diameter": 3.0, "thru": True, "depth": 12.0, "cbore_diameter": None, "cbore_depth": None,
         "axis": [0, 0, 1], "centers": [[30.0, 0.0, 12.0]]})
    res = compare(spec, obs)
    assert req(res, "part.no_extra_holes")["status"] == "missed"
    assert res["unexpected_holes"] == [{"diameter": 3.0, "axis": [0.0, 0.0, 1.0], "point": [30.0, 0.0, 12.0],
                                        "depth": 12.0}]


def test_bolt_circle_and_count_only_holes():
    pts = [[30 * c, 30 * s, 10.0] for c, s in ((1, 0), (0, 1), (-1, 0), (0, -1))]
    obs = {"analyze_part": {"unit": "mm", "size": [80.0, 80.0, 10.0], "bbox_min": [-40.0, -40.0, 0.0],
                            "bbox_max": [40.0, 40.0, 10.0], "outer_diameter": 80.0,
                            "hole_groups": [{"count": 4, "diameter": 5.5, "thru": True, "depth": 10.0,
                                             "cbore_diameter": None, "cbore_depth": None, "axis": [0, 0, 1],
                                             "bolt_circle_diameter": 60.0, "equally_spaced": True,
                                             "centers": pts}]}}
    spec = {"schema": SCHEMA_ID, "name": "flange", "units": "mm",
            "envelope": {"size": [80, 80, 10], "outer_diameter": 80},
            "features": [{"id": "B", "type": "hole", "diameter": 5.5, "depth": "thru", "count": 4,
                          "bolt_circle": {"diameter": 60}}]}
    res = compare(spec, obs)
    assert res["passed"] and req(res, "B.bolt_circle")["observed"] == pytest.approx(60.0)
    assert req(res, "envelope.outer_diameter")["status"] == "met"
    spec["features"][0]["count"] = 6
    res = compare(spec, obs)
    assert req(res, "B.count")["status"] == "missed" and req(res, "B.count")["observed"] == 4


def test_two_hole_features_same_diameter_split_by_position():
    spec = {"schema": SCHEMA_ID, "name": "split", "units": "mm", "datum": "bbox_min",
            "features": [
                {"id": "A", "type": "hole", "diameter": 6.6, "depth": "thru", "count": 2},
                {"id": "B", "type": "hole", "diameter": 6.6, "depth": "thru", "axis": "z",
                 "positions": [[90, 10], [90, 50]]}]}
    res = compare(spec, so.plate_observed())
    st = statuses(res)
    assert st["B.position[0]"] == "met" and st["B.position[1]"] == "met"
    assert st["A.count"] == "met"          # the positioned feature claimed its holes first


# ------------------------------------------------------------------ turned part
def test_shaft_matches_its_spec():
    res = compare(load("stepped_shaft"), so.shaft_observed())
    missed = [r for r in res["requirements"] if r["status"] == "missed"]
    assert not missed, missed
    st = statuses(res)
    for rid in ("D1.diameter", "D1.length", "D2.diameter", "D2.length", "D3.length", "T1.diameter_fit",
                "T1.present", "envelope.outer_diameter", "part.mass", "part.material", "CH.depth"):
        assert st[rid] == "met", rid


def test_shaft_bearing_seat_oversize():
    obs = so.shaft_observed()
    obs["list_faces"]["data"]["faces"][1]["diameter_mm"] = 20.002     # tol is +0 / -0.013
    res = compare(load("stepped_shaft"), obs)
    r = req(res, "D2.diameter")
    assert r["status"] == "missed" and r["deviation"] == pytest.approx(0.002) and r["tol"] == [-0.013, 0.0]


def test_shaft_external_thread_undersize():
    obs = so.shaft_observed()
    obs["list_faces"]["data"]["faces"][2]["diameter_mm"] = 11.0
    spec = load("stepped_shaft")
    spec["features"][2]["diameter"] = 11.0
    r = req(compare(spec, obs), "T1.diameter_fit")
    assert r["status"] == "missed" and r["observed"] == 11.0


def test_shaft_mass_out_of_tolerance():
    obs = so.shaft_observed()
    obs["get_mass_properties"]["data"]["mass_g"] = 420.0
    r = req(compare(load("stepped_shaft"), obs), "part.mass")
    assert r["status"] == "missed" and r["note"] == "±3%"


def test_step_from_outer_diameter_only():
    obs = {"analyze_part": so.shaft_observed()["analyze_part"]}
    res = compare(load("stepped_shaft"), obs)
    assert req(res, "D1.diameter")["status"] == "met"
    assert req(res, "D1.length")["status"] == "unverified"
    assert req(res, "D2.diameter")["status"] == "unverified"
