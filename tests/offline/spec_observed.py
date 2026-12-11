"""Hand-written observed dicts (shaped like the read-only tools' output) for the spec tests.

The plate matches docs/spec_examples/mounting_plate.json: 100 x 60 x 12 mm, model origin at the
centre of the bottom face, so bbox_min is (-50, -30, 0) and spec positions (from bbox_min) are
shifted by (+50, +30).
"""

import copy
import math


def _result(data):
    return {"success": True, "message": "ok", "error_code": 0, "error_name": "swSuccess", "data": data}


def plate_analyze_part():
    return {
        "unit": "mm",
        "size": [100.0, 60.0, 12.0],
        "bbox_min": [-50.0, -30.0, 0.0], "bbox_max": [50.0, 30.0, 12.0],
        "outer_diameter": None,
        "hole_groups": [
            {"count": 4, "diameter": 6.6, "thru": True, "depth": 12.0, "cbore_diameter": 11.0, "cbore_depth": 6.5,
             "axis": [0.0, 0.0, 1.0], "bolt_circle_diameter": None, "equally_spaced": None,
             "centers": [[-40.0, -20.0, 12.0], [40.0, -20.0, 12.0], [-40.0, 20.0, 12.0], [40.0, 20.0, 12.0]],
             "callout": "4X Ø6.6 THRU"},
            {"count": 2, "diameter": 4.2, "thru": False, "depth": 10.0, "cbore_diameter": None, "cbore_depth": None,
             "axis": [0.0, 0.0, 1.0], "bolt_circle_diameter": None, "equally_spaced": None,
             "centers": [[0.0, -20.0, 12.0], [0.0, 20.0, 12.0]], "callout": "2X Ø4.2 10"},
            # slot end arcs (partial cylinders show up as holes)
            {"count": 2, "diameter": 8.0, "thru": True, "depth": 12.0, "cbore_diameter": None, "cbore_depth": None,
             "axis": [0.0, 0.0, 1.0], "bolt_circle_diameter": None, "equally_spaced": None,
             "centers": [[-11.0, 0.0, 12.0], [11.0, 0.0, 12.0]], "callout": ""},
            # pocket corner arcs, pocket centre (-25, 0), 20 x 12, R3
            {"count": 4, "diameter": 6.0, "thru": True, "depth": 4.0, "cbore_diameter": None, "cbore_depth": None,
             "axis": [0.0, 0.0, 1.0], "bolt_circle_diameter": None, "equally_spaced": None,
             "centers": [[-32.0, -3.0, 12.0], [-18.0, -3.0, 12.0], [-32.0, 3.0, 12.0], [-18.0, 3.0, 12.0]],
             "callout": ""},
        ],
    }


def plate_list_faces():
    faces = [
        {"index": 0, "kind": "plane", "area_mm2": 5000.0, "point_mm": [0.0, 0.0, 12.0], "normal": [0, 0, 1]},
        {"index": 1, "kind": "plane", "area_mm2": 5600.0, "point_mm": [0.0, 0.0, 0.0], "normal": [0, 0, -1]},
        # pocket floor
        {"index": 2, "kind": "plane", "area_mm2": round(240 - (4 - math.pi) * 9, 3), "point_mm": [-25.0, 0.0, 8.0],
         "normal": [0, 0, 1]},
        # counterbore floors face +z too, at z = 5.5
        {"index": 3, "kind": "plane", "area_mm2": 60.8, "point_mm": [-40.0, -16.0, 5.5], "normal": [0, 0, 1]},
    ]
    for i, (x, y) in enumerate([(-45, -25), (45, -25), (-45, 25), (45, 25)]):   # R5 vertical corners
        faces.append({"index": 10 + i, "kind": "cylinder", "area_mm2": 94.2, "point_mm": [x - 3.5, y - 3.5, 6.0],
                      "diameter_mm": 10.0, "axis": [0, 0, 1], "center_mm": [x, y, 0.0], "length_mm": 12.0})
    for i, (x, y) in enumerate([(-40, -20), (40, -20), (-40, 20), (40, 20)]):
        faces.append({"index": 20 + i, "kind": "hole", "area_mm2": 113.0, "point_mm": [x + 3.3, y, 3.0],
                      "diameter_mm": 6.6, "axis": [0, 0, 1], "center_mm": [x, y, 0.0], "length_mm": 5.5})
    return {"faces": faces}


def plate_list_features():
    return {"features": [
        {"name": "Sensors", "type": "SensorFolder"},
        {"name": "Boss-Extrude1", "type": "Extrusion"},
        {"name": "CBORE for M6", "type": "HoleWzd"},
        {"name": "M5x0.8 Tapped Hole1", "type": "HoleWzd"},
        {"name": "Cosmetic Thread1", "type": "CosmeticThread"},
        {"name": "Cut-Extrude1", "type": "Cut"},
        {"name": "Cut-Extrude2", "type": "Cut"},
        {"name": "Fillet1", "type": "Fillet"},
        {"name": "Chamfer1", "type": "Chamfer"},
    ], "count": 9}


def plate_mass_properties():
    return {"unit": "mm", "volume": 63120.5, "volume_unit": "mm^3", "surface_area": 18000.0, "area_unit": "mm^2",
            "mass_g": 170.425, "mass_kg": 0.170425, "density_kg_m3": 2700.0, "center_of_mass": [0.4, 0.0, 6.1],
            "bounding_box": {"min": [-50.0, -30.0, 0.0], "max": [50.0, 30.0, 12.0], "size": [100.0, 60.0, 12.0]},
            "material": "6061-T6 (SS)"}


def plate_observed(wrapped=True):
    parts = {"analyze_part": plate_analyze_part(), "list_faces": plate_list_faces(),
             "list_features": plate_list_features(), "get_mass_properties": plate_mass_properties()}
    return {k: _result(v) for k, v in parts.items()} if wrapped else parts


def plate_recognize_holes():
    """recognize_holes for the same plate (mm, one entry per axis line and diameter)."""
    holes = []
    for x, y in [(-40, -20), (40, -20), (-40, 20), (40, 20)]:
        holes.append({"diameter_mm": 6.6, "axis": [0, 0, 1], "center_mm": [x, y, 0.0], "depth_mm": 5.5, "faces": 1})
        holes.append({"diameter_mm": 11.0, "axis": [0, 0, 1], "center_mm": [x, y, 0.0], "depth_mm": 6.5, "faces": 1})
    for y in (-20, 20):
        holes.append({"diameter_mm": 4.2, "axis": [0, 0, 1], "center_mm": [0.0, y, 0.0], "depth_mm": 10.0, "faces": 1})
    for x in (-11, 11):
        holes.append({"diameter_mm": 8.0, "axis": [0, 0, 1], "center_mm": [x, 0.0, 0.0], "depth_mm": 12.0, "faces": 1})
    for x, y in [(-32, -3), (-18, -3), (-32, 3), (-18, 3)]:
        holes.append({"diameter_mm": 6.0, "axis": [0, 0, 1], "center_mm": [x, y, 0.0], "depth_mm": 4.0, "faces": 1})
    sizes = {}
    for h in holes:
        sizes[h["diameter_mm"]] = sizes.get(h["diameter_mm"], 0) + 1
    return {"holes": holes, "sizes": [{"diameter_mm": d, "count": n} for d, n in sorted(sizes.items())]}


# ------------------------------------------------------------------ turned shaft (axis X)
def shaft_observed():
    """Matches docs/spec_examples/stepped_shaft.json; shaft from x = 0 to 120."""
    ap = {"unit": "mm", "size": [120.0, 25.0, 25.0], "bbox_min": [0.0, -12.5, -12.5], "bbox_max": [120.0, 12.5, 12.5],
          "outer_diameter": 25.0,
          "hole_groups": [{"count": 1, "diameter": 3.15, "thru": False, "depth": 8.0, "cbore_diameter": None,
                           "cbore_depth": None, "axis": [-1.0, 0.0, 0.0], "bolt_circle_diameter": None,
                           "equally_spaced": None, "centers": [[0.0, 0.0, 0.0]], "callout": "Ø3.15 8"}]}
    faces = {"faces": [
        {"index": 0, "kind": "cylinder", "area_mm2": 4712.0, "point_mm": [30.0, 12.5, 0.0], "diameter_mm": 25.0,
         "axis": [1, 0, 0], "center_mm": [0.0, 0.0, 0.0], "length_mm": 60.0},
        {"index": 1, "kind": "cylinder", "area_mm2": 2199.0, "point_mm": [77.5, 10.0, 0.0], "diameter_mm": 19.994,
         "axis": [1, 0, 0], "center_mm": [0.0, 0.0, 0.0], "length_mm": 35.0},
        {"index": 2, "kind": "cylinder", "area_mm2": 942.0, "point_mm": [107.5, 6.0, 0.0], "diameter_mm": 11.97,
         "axis": [-1, 0, 0], "center_mm": [0.0, 0.0, 0.0], "length_mm": 25.0},
        {"index": 3, "kind": "cone", "area_mm2": 70.0, "point_mm": [0.5, 12.0, 0.0]},
        {"index": 4, "kind": "plane", "area_mm2": 490.0, "point_mm": [0.0, 0.0, 5.0], "normal": [-1, 0, 0]},
    ]}
    feats = {"features": [{"name": "Revolve1", "type": "Revolution"},
                          {"name": "Chamfer1", "type": "Chamfer"},
                          {"name": "Cosmetic Thread1", "type": "CosmeticThread"},
                          {"name": "Cut-Extrude1", "type": "Cut"}], "count": 4}
    mp = {"unit": "mm", "volume": 50400.0, "mass_g": 395.6, "mass_kg": 0.3956, "density_kg_m3": 7850.0,
          "center_of_mass": [50.0, 0.0, 0.0],
          "bounding_box": {"min": [0.0, -12.5, -12.5], "max": [120.0, 12.5, 12.5], "size": [120.0, 25.0, 25.0]},
          "material": "AISI 1045 Steel, cold drawn"}
    return {"analyze_part": _result(ap), "list_faces": _result(faces), "list_features": _result(feats),
            "get_mass_properties": _result(mp)}


def deep(d):
    return copy.deepcopy(d)
