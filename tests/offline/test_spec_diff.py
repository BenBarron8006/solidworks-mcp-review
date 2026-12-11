"""diff_state(before, after): what a modeling call changed (no SolidWorks)."""

import pytest

import spec_observed as so
from solidworks_mcp.spec import diff_state


def test_no_change():
    d = diff_state(so.plate_observed(), so.plate_observed())
    assert d["changed"] is False
    assert d["summary"] == ["no change seen"]
    assert d["features"]["added"] == [] and d["holes"]["added"] == []
    assert d["envelope"]["delta"] == [0.0, 0.0, 0.0]
    assert set(d["compared"]) == {"analyze_part", "list_faces", "list_features", "get_mass_properties"}


def test_nothing_in_common():
    d = diff_state({"analyze_part": so.plate_analyze_part()}, {"list_features": so.plate_list_features()})
    assert d["changed"] is False and "nothing to compare" in d["summary"][0]


def test_added_hole_feature():
    before = so.plate_observed()
    after = so.plate_observed()
    after["list_features"]["data"]["features"].append({"name": "Hole1", "type": "HoleWzd"})
    after["analyze_part"]["data"]["hole_groups"].append(
        {"count": 2, "diameter": 3.0, "thru": True, "depth": 12.0, "cbore_diameter": None, "cbore_depth": None,
         "axis": [0, 0, -1], "centers": [[30.0, 0.0, 12.0], [-30.0, 10.0, 12.0]]})
    after["get_mass_properties"]["data"]["volume"] -= 2 * 12 * 3.14159 * 1.5 ** 2
    d = diff_state(before, after)
    assert d["changed"]
    assert d["features"]["added"] == [{"name": "Hole1", "type": "HoleWzd"}]
    assert d["features"]["count_after"] == d["features"]["count_before"] + 1
    assert len(d["holes"]["added"]) == 2 and d["holes"]["removed"] == []
    assert d["holes"]["added"][0]["diameter"] == 3.0
    assert d["volume"]["delta"] == pytest.approx(-169.646, abs=1e-3)
    assert any("2 hole(s) added: Ø3.0" in line for line in d["summary"])
    assert any(line.startswith("added feature Hole1") for line in d["summary"])


def test_hole_axis_sign_is_ignored():
    after = so.plate_observed()
    for g in after["analyze_part"]["data"]["hole_groups"]:
        g["axis"] = [0.0, 0.0, -1.0]
    d = diff_state(so.plate_observed(), after)
    assert d["holes"]["added"] == [] and d["holes"]["removed"] == []


def test_removed_feature_size_and_material_change():
    before = so.plate_observed()
    after = so.plate_observed()
    after["list_features"]["data"]["features"] = [f for f in after["list_features"]["data"]["features"]
                                                  if f["name"] != "Fillet1"]
    after["analyze_part"]["data"]["size"] = [100.0, 60.0, 15.0]
    after["get_mass_properties"]["data"]["material"] = "AISI 304"
    after["get_mass_properties"]["data"]["mass_g"] = 500.0
    d = diff_state(before, after)
    assert d["features"]["removed"] == [{"name": "Fillet1", "type": "Fillet"}]
    assert d["envelope"]["delta"] == [0.0, 0.0, 3.0]
    assert d["material"] == {"before": "6061-T6 (SS)", "after": "AISI 304"}
    assert d["mass_g"]["delta"] == pytest.approx(500.0 - 170.425)
    text = " | ".join(d["summary"])
    assert "size 100 x 60 x 12 -> 100 x 60 x 15 mm" in text and "material 6061-T6 (SS) -> AISI 304" in text


def test_face_kinds_and_retyped_feature():
    before = so.plate_observed()
    after = so.plate_observed()
    after["list_faces"]["data"]["faces"].append({"index": 99, "kind": "cone", "area_mm2": 5.0,
                                                 "point_mm": [0, 0, 12]})
    after["list_features"]["data"]["features"][-1]["type"] = "Fillet"     # Chamfer1 became a fillet
    d = diff_state(before, after)
    assert d["faces"]["delta"] == {"cone": 1}
    assert d["features"]["retyped"] == [{"name": "Chamfer1", "before": "Chamfer", "after": "Fillet"}]
    assert "faces cone +1" in d["summary"]


def test_units_inch():
    after = so.plate_observed()
    after["analyze_part"]["data"]["size"] = [100.0, 60.0, 37.4]
    d = diff_state(so.plate_observed(), after, units="inch")
    assert d["units"] == "inch"
    assert d["envelope"]["delta"][2] == pytest.approx(1.0, abs=1e-4)
