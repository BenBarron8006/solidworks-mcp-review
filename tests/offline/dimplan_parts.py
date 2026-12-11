"""Hand-written observed dicts (shaped like analyze_part / list_faces / recognize_holes output) for
the dimension planner tests. All mm unless a test says otherwise."""


def _res(data):
    return {"success": True, "message": "ok", "error_code": 0, "error_name": "swSuccess", "data": data}


def group(dia, centers, axis=(0, 0, 1), thru=True, depth=None, cbore=None, bc=None, equal=None, unit_k=1.0):
    return {"count": len(centers), "diameter": dia, "thru": thru, "depth": depth if depth is not None else 0.0,
            "cbore_diameter": cbore[0] if cbore else None, "cbore_depth": cbore[1] if cbore else None,
            "axis": list(axis), "bolt_circle_diameter": bc, "equally_spaced": equal,
            "centers": [list(c) for c in centers], "callout": ""}


def analyze(lo, hi, groups=(), od=None, unit="mm"):
    return {"unit": unit, "size": [hi[i] - lo[i] for i in range(3)], "bbox_min": list(lo), "bbox_max": list(hi),
            "outer_diameter": od, "hole_groups": list(groups)}


def box_faces(lo, hi, extra=()):
    """The six envelope faces of a block (outward normals)."""
    sx, sy, sz = (hi[i] - lo[i] for i in range(3))
    mid = [(lo[i] + hi[i]) / 2 for i in range(3)]
    faces = []
    for i, area in ((0, sy * sz), (1, sx * sz), (2, sx * sy)):
        for s, lv in ((-1, lo[i]), (1, hi[i])):
            n = [0, 0, 0]
            n[i] = s
            p = list(mid)
            p[i] = lv
            faces.append({"kind": "plane", "area_mm2": area, "point_mm": p, "normal": n})
    faces += list(extra)
    for k, f in enumerate(faces):
        f["index"] = k
    return {"faces": faces}


def grid_plate():
    """200 x 150 x 6 plate, 12 x Ø6.6 thru on a 4 x 3 grid (pitch 50 x 40) from (25, 35)."""
    lo, hi = [0, 0, 0], [200, 150, 6]
    cs = [(25 + 50 * i, 35 + 40 * j, 6) for i in range(4) for j in range(3)]
    return {"analyze_part": _res(analyze(lo, hi, [group(6.6, cs, depth=6)])), "list_faces": _res(box_faces(lo, hi))}


def ordinate_plate():
    """240 x 100 x 5 plate, 7 x Ø5 thru at irregular x along y = 50."""
    lo, hi = [0, 0, 0], [240, 100, 5]
    xs = [12, 30, 61, 95, 130, 171, 220]
    return {"analyze_part": _res(analyze(lo, hi, [group(5, [(x, 50, 5) for x in xs], depth=5)])),
            "list_faces": _res(box_faces(lo, hi))}


def table_plate():
    """120 x 80 x 10 plate, 6 holes in 3 sizes -> hole table."""
    lo, hi = [0, 0, 0], [120, 80, 10]
    gs = [group(10, [(20, 20, 10), (100, 60, 10)], depth=10),
          group(6, [(60, 20, 10), (60, 60, 10)], depth=10),
          group(4, [(20, 60, 10), (100, 20, 10)], depth=10)]
    return {"analyze_part": _res(analyze(lo, hi, gs)), "list_faces": _res(box_faces(lo, hi))}


def side_hole_block():
    """60 x 40 x 30 block: 2 x Ø8 thru from the top (z) and one Ø5 blind hole into the +x face."""
    lo, hi = [0, 0, 0], [60, 40, 30]
    gs = [group(8, [(15, 20, 30), (45, 20, 30)], depth=30),
          group(5, [(60, 20, 12)], axis=(1, 0, 0), thru=False, depth=15)]
    return {"analyze_part": _res(analyze(lo, hi, gs)), "list_faces": _res(box_faces(lo, hi))}


def stepped_block():
    """80 x 50 x 30 block with a step face at z = 18 on one side (an L profile)."""
    lo, hi = [0, 0, 0], [80, 50, 30]
    step = {"kind": "plane", "area_mm2": 30 * 50, "point_mm": [65, 25, 18], "normal": [0, 0, 1]}
    wall = {"kind": "plane", "area_mm2": 12 * 50, "point_mm": [50, 25, 24], "normal": [1, 0, 0]}
    return {"analyze_part": _res(analyze(lo, hi, [])), "list_faces": _res(box_faces(lo, hi, [step, wall]))}


def flange():
    """Turned flange Ø100 x 12 along z: centre bore Ø30, 6 x Ø9 on a Ø80 bolt circle, first hole at 30°."""
    import math
    lo, hi = [-50, -50, 0], [50, 50, 12]
    cs = [(40 * math.cos(math.radians(30 + 60 * k)), 40 * math.sin(math.radians(30 + 60 * k)), 12) for k in range(6)]
    gs = [group(9, cs, depth=12, bc=80, equal=True), group(30, [(0, 0, 12)], depth=12)]
    faces = [{"kind": "cylinder", "area_mm2": 3770, "point_mm": [50, 0, 6], "diameter_mm": 100, "axis": [0, 0, 1],
              "center_mm": [0, 0, 0], "length_mm": 12},
             {"kind": "plane", "area_mm2": 7000, "point_mm": [45, 0, 0], "normal": [0, 0, -1]},
             {"kind": "plane", "area_mm2": 6700, "point_mm": [45, 0, 12], "normal": [0, 0, 1]}]
    return {"analyze_part": _res(analyze(lo, hi, gs, od=100)), "list_faces": _res({"faces": faces})}


def cube():
    """A 50 mm cube with no holes: every face scores the same."""
    lo, hi = [0, 0, 0], [50, 50, 50]
    return {"analyze_part": _res(analyze(lo, hi, [])), "list_faces": _res(box_faces(lo, hi))}


def inch_plate():
    """4.0 x 2.0 x 0.25 in plate, 2 x Ø.257 holes; analyze_part reports inches."""
    lo, hi = [0, 0, 0], [4.0, 2.0, 0.25]
    return {"analyze_part": _res(analyze(lo, hi, [group(0.257, [(0.5, 1.0, 0.25), (3.5, 1.0, 0.25)], depth=0.25)],
                                         unit="inch"))}


def recognize_only_plate():
    """100 x 60 x 12 plate seen only through recognize_holes and get_mass_properties: 2 counterbored holes."""
    holes = []
    for x in (-30, 30):
        holes.append({"diameter_mm": 6.6, "axis": [0, 0, 1], "center_mm": [x, 0, 0], "depth_mm": 5.5, "faces": 1})
        holes.append({"diameter_mm": 11.0, "axis": [0, 0, 1], "center_mm": [x, 0, 0], "depth_mm": 6.5, "faces": 1})
    mp = {"unit": "mm", "bounding_box": {"min": [-50, -30, 0], "max": [50, 30, 12], "size": [100, 60, 12]}}
    return {"recognize_holes": _res({"holes": holes}), "get_mass_properties": _res(mp)}
