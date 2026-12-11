"""validate_spec, the JSON Schema, parse_thread and observations_needed (no SolidWorks)."""

import json
from pathlib import Path

import pytest

from solidworks_mcp.spec import (SCHEMA_ID, SPEC_JSON_SCHEMA, observations_needed, parse_thread,
                                 validate_spec)

EXAMPLES = sorted((Path(__file__).resolve().parents[2] / "docs" / "spec_examples").glob("*.json"))


def minimal(**kw):
    s = {"schema": SCHEMA_ID, "name": "p", "units": "mm", "features": []}
    s.update(kw)
    return s


def errors_of(spec):
    return validate_spec(spec)["errors"]


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.stem for p in EXAMPLES])
def test_examples_are_valid(path):
    v = validate_spec(json.loads(path.read_text()))
    assert v["valid"], v["errors"]
    assert v["warnings"] == []


def test_examples_exist():
    assert len(EXAMPLES) >= 2


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.stem for p in EXAMPLES])
def test_examples_match_json_schema(path):
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.Draft202012Validator.check_schema(SPEC_JSON_SCHEMA)
    jsonschema.validate(json.loads(path.read_text()), SPEC_JSON_SCHEMA)


def test_json_schema_is_plain_json():
    assert json.loads(json.dumps(SPEC_JSON_SCHEMA))["$id"] == SCHEMA_ID


def test_minimal_spec_and_defaults():
    v = validate_spec(minimal(features=[{"id": "H1", "type": "hole", "diameter": 5, "depth": "thru"}]))
    assert v["valid"]
    s = v["spec"]
    assert s["tolerance"] == {"linear": 0.1, "position": 0.2, "angular": 0.5}
    assert s["datum"] == "origin" and s["strict"] is False
    f = s["features"][0]
    assert f["tol"] == [0.1, 0.1] and f["position_tol"] == 0.2 and f["count"] == 1
    assert "no envelope" in v["warnings"][0]


def test_inch_default_tolerance_and_unit_alias():
    s = validate_spec(minimal(units="in"))["spec"]
    assert s["units"] == "inch" and s["tolerance"]["linear"] == 0.005


def test_input_is_not_modified():
    spec = minimal(features=[{"id": "H1", "type": "hole", "diameter": 5, "depth": 3}])
    before = json.dumps(spec, sort_keys=True)
    validate_spec(spec)
    assert json.dumps(spec, sort_keys=True) == before


def test_count_from_positions_and_asymmetric_tol():
    f = {"id": "H", "type": "hole", "diameter": 5, "depth": 3, "axis": "z", "positions": [[0, 0], [10, 0]],
         "tol": {"plus": 0.02, "minus": 0}}
    s = validate_spec(minimal(features=[f]))["spec"]
    assert s["features"][0]["count"] == 2
    assert s["features"][0]["tol"] == [0.0, 0.02]


@pytest.mark.parametrize("spec, fragment", [
    ("not a dict", "JSON object"),
    ({"name": "p", "features": []}, "units"),
    (minimal(units="furlong"), "units"),
    (minimal(name=""), "name"),
    (minimal(features="x"), "features"),
    (minimal(datum="corner"), "datum"),
    (minimal(envelope={"size": [1, 2]}), "envelope.size"),
    (minimal(envelope={}), "size and/or outer_diameter"),
    (minimal(envelope={"size": [1, 2, 3], "tol": -1}), "envelope.tol"),
    (minimal(mass={"value_g": -3}), "mass"),
    (minimal(material=""), "material"),
    (minimal(features=[{"type": "hole", "diameter": 5, "depth": 3}]), ".id"),
    (minimal(features=[{"id": "a b", "type": "hole", "diameter": 5, "depth": 3}]), ".id"),
    (minimal(features=[{"id": "H", "type": "boss"}]), "type"),
    (minimal(features=[{"id": "H", "type": "hole", "depth": 3}]), "'diameter' is required"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": "blind"}]), "depth"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": -5, "depth": 3}]), "diameter"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "count": 0}]), "count"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "axis": "w"}]), "axis"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "positions": [[1, 2]]}]),
     "2D positions need axis"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "axis": "z",
                        "positions": [[1, 2]], "count": 3}]), "count 3 but 1 positions"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "cbore": {"diameter": 4, "depth": 1}}]),
     "bigger than the hole"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "cbore": {"diameter": 9}}]),
     "cbore.depth"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "bolt_circle": {"diameter": 50}}]),
     "count >= 3"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3, "tol": {"plus": "a"}}]), "tol"),
    (minimal(features=[{"id": "S", "type": "slot", "width": 8, "length": 8, "depth": 2}]), "greater than width"),
    (minimal(features=[{"id": "P", "type": "pocket", "length": 10, "width": 6, "depth": 2, "corner_radius": 4}]),
     "corner_radius"),
    (minimal(features=[{"id": "C", "type": "chamfer", "size": 1, "angle": 90}]), "angle"),
    (minimal(features=[{"id": "F", "type": "fillet", "radius": 2, "axis": "z", "positions": [[0, 0]]}]),
     "not supported"),
    (minimal(features=[{"id": "T", "type": "thread", "designation": "M6", "depth": 10, "on": "H9"}]),
     "not a feature id"),
    (minimal(features=[{"id": "S", "type": "step", "diameter": 10, "length": 5},
                       {"id": "T", "type": "thread", "designation": "M6", "depth": 10, "on": "S"}]),
     "must be on a hole"),
    (minimal(features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3},
                       {"id": "H", "type": "hole", "diameter": 6, "depth": 3}]), "duplicate"),
])
def test_invalid_specs(spec, fragment):
    v = validate_spec(spec)
    assert not v["valid"] and v["spec"] is None
    assert any(fragment in e for e in v["errors"]), v["errors"]


def test_unknown_keys_warn_but_stay_valid():
    v = validate_spec(minimal(colour="red", features=[{"id": "H", "type": "hole", "diameter": 5, "depth": 3,
                                                       "diamter": 6}]))
    assert v["valid"]
    assert any("colour" in w for w in v["warnings"]) and any("diamter" in w for w in v["warnings"])


def test_unknown_thread_designation_warns():
    v = validate_spec(minimal(features=[{"id": "T", "type": "thread", "designation": "1/4 NPT", "depth": 10}]))
    assert v["valid"] and any("not understood" in w for w in v["warnings"])


def test_mass_without_material_warns():
    v = validate_spec(minimal(mass={"value_g": 10}))
    assert v["valid"] and v["spec"]["mass"]["tol_pct"] == 5.0
    assert any("material" in w for w in v["warnings"])


@pytest.mark.parametrize("text, major, pitch", [
    ("M6x1", 6.0, 1.0), ("M6", 6.0, 1.0), ("M8x1.25", 8.0, 1.25), ("m10 x 1.0", 10.0, 1.0), ("M12", 12.0, 1.75),
    ("M5x0.8-6H", 5.0, 0.8), ("M1.6", 1.6, 0.35),
    ("1/4-20 UNC", 6.35, 1.27), ("1/4-28", 6.35, 25.4 / 28), ("#10-32 UNF", 4.826, 25.4 / 32),
    ("#4-40", 2.845, 0.635), ("3/8-16 UNC-2B", 9.525, 1.5875), ("1 1/2-6 UNC", 38.1, 25.4 / 6), ("1-8", 25.4, 3.175),
])
def test_parse_thread(text, major, pitch):
    t = parse_thread(text)
    assert t is not None
    assert t["major_mm"] == pytest.approx(major, abs=1e-3)
    assert t["pitch_mm"] == pytest.approx(pitch, abs=1e-4)


@pytest.mark.parametrize("text", ["1/4 NPT", "M7.3", "Tr20x4", "", None, "ACME 1-5"])
def test_parse_thread_unknown(text):
    assert parse_thread(text) is None


def test_observations_needed():
    assert observations_needed(minimal()) == ["analyze_part", "list_features", "get_mass_properties"]
    need = observations_needed(minimal(features=[{"id": "P", "type": "pocket"}, {"id": "F", "type": "fillet"}]))
    assert "recognize_holes" in need and "list_faces" in need
