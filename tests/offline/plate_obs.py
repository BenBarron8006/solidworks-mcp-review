"""
SYNTHETIC drawing observations for the plate family (tests/offline/fixtures/plate/). Nothing here
was captured from SolidWorks: these are what a correct drawing adapter would report for a clean
drawing of configuration LONG, built by hand from the plate's geometry (not from the answer key).

Two valid drawing schemes:
  "dims"   linear dimensions from datum edges B (left) and C (front), Ø callouts per hole
  "table"  a hole table with its origin at the B/C corner, plus overall and notch dimensions

and two display units: "mm" and "inch" (the same drawing, every number converted).
"""

import copy

MM = 25.4

# geometry of configuration LONG, mm (the plate's brief)
HOLES = {"hole_A": (19.05, 38.1, 6.0), "hole_B": (44.45, 19.05, 6.0),
         "P1": (63.5, 25.4, 5.0), "P2": (101.6, 25.4, 5.0), "P3": (63.5, 50.8, 5.0), "P4": (101.6, 50.8, 5.0)}
SIZES = {"body_length": 127.0, "body_width": 76.2, "body_thickness": 9.525, "notch_w": 19.05, "notch_d": 12.7}


def fmt(mm: float, units: str) -> str:
    """Display text as the drawing shows it: mm to 2 places without trailing zeros, inch to 3."""
    if units == "inch":
        return f"{mm / MM:.3f}".lstrip("0") if mm < MM else f"{mm / MM:.3f}"
    return f"{mm:.2f}".rstrip("0").rstrip(".")


def _raw(mm: float):
    return {"value_raw": round(mm / 1000.0, 9), "raw_units": "m"}


def clean(scheme: str = "dims", units: str = "mm") -> dict:
    obs = {
        "drawing": {"id": "DRW-PLATE", "units": "mm", "display_units": units, "sheet": "SHEET-1"},
        "views": [{"id": "V-TOP", "orientation": "top", "scale": 1.0, "configuration": "LONG"},
                  {"id": "V-FRONT", "orientation": "front", "scale": 1.0, "configuration": "LONG"}],
        "model": {"configuration": "LONG", "units": "mm", "features": [
            {"id": "body", "type": "block"},
            {"id": "hole_A", "type": "hole", "diameter": 6.0, "center": [19.05, 38.1, 9.525], "axis": [0, 0, 1]},
            {"id": "hole_B", "type": "hole", "diameter": 6.0, "center": [44.45, 19.05, 9.525], "axis": [0, 0, 1]},
            {"id": "pattern_P", "type": "hole_pattern", "count": 4, "members": ["P1", "P2", "P3", "P4"],
             "diameter": 5.0},
            {"id": "notch", "type": "corner_notch"},
        ]},
        "annotations": [],
        "tables": [],
    }
    anns = obs["annotations"]

    def lin(aid, ents, mm, view="V-TOP"):
        anns.append({"id": aid, "kind": "linear", "view": view, "attached": list(ents), "attach_state": "ok",
                     **_raw(mm), "display": fmt(mm, units)})

    lin("D-LEN", ["body_length"], SIZES["body_length"])
    lin("D-WID", ["body_width"], SIZES["body_width"])
    lin("D-THK", ["body_thickness"], SIZES["body_thickness"], view="V-FRONT")
    lin("D-NW", ["notch_w"], SIZES["notch_w"])
    lin("D-ND", ["notch_d"], SIZES["notch_d"])
    if scheme == "dims":
        for h in ("hole_A", "hole_B"):
            x, y, d = HOLES[h]
            tag = h[-1]
            anns.append({"id": f"D-{tag}-DIA", "kind": "diameter", "view": "V-TOP", "attached": [h],
                         "attach_state": "ok", **_raw(d), "display": "Ø" + fmt(d, units)})
            lin(f"D-{tag}-X", [h, "edge_left"], x)
            lin(f"D-{tag}-Y", [h, "edge_front"], y)
        anns.append({"id": "D-P-DIA", "kind": "diameter", "view": "V-TOP", "attached": ["P1"], "attach_state": "ok",
                     **_raw(5.0), "display": "4X Ø" + fmt(5.0, units)})
        for p in ("P1", "P2", "P3", "P4"):
            x, y, _ = HOLES[p]
            lin(f"D-{p}-X", [p, "edge_left"], x)
            lin(f"D-{p}-Y", [p, "edge_front"], y)
    elif scheme == "table":
        rows = []
        for i, h in enumerate(("hole_A", "hole_B", "P1", "P2", "P3", "P4")):
            x, y, d = HOLES[h]
            rows.append({"tag": f"A{i + 1}", "feature": h, "x_text": fmt(x, units), "y_text": fmt(y, units),
                         "size_text": "Ø" + fmt(d, units) + " THRU"})
        obs["tables"].append({"id": "HT-1", "kind": "hole_table", "view": "V-TOP", "units": units,
                              "origin": {"x": "edge_left", "y": "edge_front"}, "rows": rows})
    else:
        raise ValueError(scheme)
    return obs


def variant(obs: dict, fn) -> dict:
    """A deep copy of obs with fn(copy) applied: one fact changed per case."""
    o = copy.deepcopy(obs)
    fn(o)
    return o


def ann(obs: dict, aid: str) -> dict:
    return next(a for a in obs["annotations"] if a["id"] == aid)
