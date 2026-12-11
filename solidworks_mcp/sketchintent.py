"""
Design intent for sketch locations (pure Python, no COM)
--------------------------------------------------------
Decides HOW each feature in a sketch is located, the way an engineer would, before SolidWorks'
Fully Define Sketch fills in whatever is left (which would otherwise measure everything from the
origin):

* a feature centred on the face it sits on goes on a construction centreline whose ends are at the
  midpoints of two opposite model edges (it stays centred when the face grows);
* two equal features mirrored about that centreline get a Symmetric relation and one spacing
  dimension;
* without a face (sketch on a plane), a pair mirrored through the origin gets a construction line
  with its midpoint on the origin;
* features in a row get "in line" relations and spacing (pitch) dimensions;
* anything else is located from the nearest outer edge of the face in each direction, not from
  the origin.

Input is plain data in sketch coordinates (metres):

    items: [{"id", "kind": "circle" | "point" | "rect", "x", "y", "size": r | (w, h),
             "bbox": (x0, y0, x1, y1)  # rect only}]
    refs:  [{"id", "p1": (x, y), "p2": (x, y)}]   model edges lying in the sketch plane

Output: {"centerlines": [...], "actions": [...], "located": {item_id: {"x": how, "y": how}}}.
Action ops (applied in order by sketchdefine.SketchDefineOperations._apply_intent):

    centerline  {"id", "axis": "x"|"y", "at", "anchors": [ref_a, ref_b], "p1", "p2"}
                a construction line, end points at the midpoints of the two anchor edges.
                axis "x" = the line is vertical at x = at (it centres things in x).
    on_line     {"item", "line"}                     circle/point centre on it; rect: its two sides
                                                     symmetric about it
    symmetric   {"items": [a, b], "line"}            centres symmetric about a centreline
    origin_mid  {"items": [a, b]}                    construction line a-b, midpoint on the origin
                                                     (followed by in_line to keep the pair level)
    spacing     {"items": [a, b], "axis", "value"}   distance between the two centres along axis
    in_line     {"items": [a, b], "axis"}            same coordinate along axis (horizontal /
                                                     vertical points)
    edge_dist   {"item", "axis", "ref", "side": "lo"|"hi"|"center", "value"}
                distance from the item (its centre, or its rect side 'lo' = left/bottom,
                'hi' = right/top) to a model edge
    on_edge     {"item", "axis", "ref", "side"}      the same, when the distance is zero: rect side
                                                     collinear with the edge, centre/point
                                                     coincident with it
"""

from typing import Dict, List, Optional, Tuple

TOL = 1e-6          # 1 micron: tool-drawn coordinates are exact
_AX = {"x": 0, "y": 1}


def _other(axis: str) -> str:
    return "y" if axis == "x" else "x"


def _close(a: float, b: float, tol: float = TOL) -> bool:
    return abs(a - b) <= tol


def _axis_refs(refs: List[Dict], tol: float = TOL) -> Dict[str, List[Dict]]:
    """Split model edges into those that fix an x position (vertical lines) and a y position
    (horizontal lines). Each entry: {"id", "at", "lo", "hi", "mid"} (mid = the midpoint)."""
    out = {"x": [], "y": []}
    for r in refs or []:
        (x1, y1), (x2, y2) = r["p1"], r["p2"]
        if _close(x1, x2, tol) and not _close(y1, y2, tol):
            out["x"].append({"id": r["id"], "at": (x1 + x2) / 2, "lo": min(y1, y2), "hi": max(y1, y2),
                             "mid": ((x1 + x2) / 2, (y1 + y2) / 2)})
        elif _close(y1, y2, tol) and not _close(x1, x2, tol):
            out["y"].append({"id": r["id"], "at": (y1 + y2) / 2, "lo": min(x1, x2), "hi": max(x1, x2),
                             "mid": ((x1 + x2) / 2, (y1 + y2) / 2)})
    return out


def _bounds(ax_refs: List[Dict]) -> Optional[Tuple[float, float]]:
    if not ax_refs:
        return None
    lo, hi = min(r["at"] for r in ax_refs), max(r["at"] for r in ax_refs)
    return (lo, hi) if hi - lo > TOL else None


def _centerline(axis: str, ar: Dict[str, List[Dict]], tol: float) -> Optional[Dict]:
    """Construction centreline that centres along `axis`: for axis x, a vertical line at the middle
    of the outer vertical edges, anchored on the midpoints of the outermost horizontal edges whose
    midpoints are on that middle (a rectangular face's top and bottom edges)."""
    b = _bounds(ar[axis])
    if b is None:
        return None
    c = (b[0] + b[1]) / 2
    k = _AX[axis]
    cross = [r for r in ar[_other(axis)] if _close(r["mid"][k], c, tol)]
    if len(cross) < 2:
        return None
    lo = min(cross, key=lambda r: r["at"])
    hi = max(cross, key=lambda r: r["at"])
    if _close(lo["at"], hi["at"], tol):
        return None
    return {"op": "centerline", "id": f"CL{axis}", "axis": axis, "at": c,
            "anchors": [lo["id"], hi["id"]], "p1": lo["mid"], "p2": hi["mid"]}


def _same_size(a: Dict, b: Dict, tol: float) -> bool:
    if a["kind"] != b["kind"]:
        return False
    if a["kind"] == "point":
        return True
    sa, sb = a.get("size"), b.get("size")
    if isinstance(sa, (tuple, list)):
        return all(_close(p, q, tol) for p, q in zip(sa, sb))
    return sa is not None and sb is not None and _close(sa, sb, tol)


def plan_intent(items: List[Dict], refs: List[Dict] = None, tol: float = TOL) -> Dict:
    """Plan how to locate each item (see module docstring)."""
    items = [dict(it) for it in (items or [])]
    for it in items:
        if it["kind"] == "rect" and ("x" not in it or "y" not in it):
            x0, y0, x1, y1 = it["bbox"]
            it["x"], it["y"] = (x0 + x1) / 2, (y0 + y1) / 2
    ar = _axis_refs(refs or [], tol)
    has_face = bool(ar["x"] or ar["y"])
    centerlines = {ax: _centerline(ax, ar, tol) for ax in ("x", "y")}
    actions: List[Dict] = [c for c in (centerlines["x"], centerlines["y"]) if c]
    used_lines = set()
    located: Dict[str, Dict[str, str]] = {it["id"]: {} for it in items}

    def done(iid, axis, how):
        located[iid].setdefault(axis, how)

    in_row = set()

    def rows(min_len):
        """Same-size circles / points sharing a coordinate: in line + spacing (pitch)."""
        for axis in ("x", "y"):
            o = _other(axis)
            groups: List[List[Dict]] = []
            for it in sorted(pairable, key=lambda t: t[axis]):
                if it["id"] in paired or it["id"] in in_row or axis in located[it["id"]]:
                    continue
                for g in groups:
                    if _same_size(g[0], it, tol) and _close(g[0][o], it[o], tol):
                        g.append(it)
                        break
                else:
                    groups.append([it])
            for g in groups:
                if len(g) < min_len:
                    continue
                g.sort(key=lambda t: t[axis])
                for a, b in zip(g, g[1:]):
                    actions.append({"op": "in_line", "items": [a["id"], b["id"]], "axis": o})
                    actions.append({"op": "spacing", "items": [a["id"], b["id"]], "axis": axis,
                                    "value": abs(b[axis] - a[axis])})
                    done(b["id"], o, "in line")
                    done(b["id"], axis, "spacing")
                in_row.update(t["id"] for t in g)

    # ---- 1. rows of three or more (a pattern is stronger intent than one mirrored pair in it)
    pairable = [it for it in items if it["kind"] in ("circle", "point")]
    paired = set()
    rows(3)

    # ---- 2. mirrored pairs (circles / points of one size) not in a row
    for axis in ("x", "y"):
        cl = centerlines[axis]
        k, o = _AX[axis], _AX[_other(axis)]
        for i, a in enumerate(pairable):
            for b in pairable[i + 1:]:
                if a["id"] in paired or b["id"] in paired or a["id"] in in_row or b["id"] in in_row \
                        or not _same_size(a, b, tol):
                    continue
                pa, pb = (a["x"], a["y"]), (b["x"], b["y"])
                if not _close(pa[o], pb[o], tol) or _close(pa[k], pb[k], tol):
                    continue
                mid = (pa[k] + pb[k]) / 2
                if cl is not None and _close(mid, cl["at"], tol):
                    actions.append({"op": "symmetric", "items": [a["id"], b["id"]], "line": cl["id"]})
                    used_lines.add(cl["id"])
                elif not has_face and _close(mid, 0.0, tol) and _close(pa[o], 0.0, tol):
                    # midpoint on the origin alone leaves the pair free to tilt: keep it level too
                    actions.append({"op": "origin_mid", "items": [a["id"], b["id"]]})
                    actions.append({"op": "in_line", "items": [a["id"], b["id"]], "axis": _other(axis)})
                else:
                    continue
                actions.append({"op": "spacing", "items": [a["id"], b["id"]], "axis": axis,
                                "value": abs(pa[k] - pb[k])})
                paired.update((a["id"], b["id"]))
                done(a["id"], axis, "symmetric pair")
                done(b["id"], axis, "symmetric pair")
                # b's other coordinate follows from the relation (symmetric keeps it level;
                # origin_mid puts the pair through the origin)
                done(b["id"], _other(axis), "symmetric pair")
                if not has_face:
                    done(a["id"], _other(axis), "through origin")

    # ---- 3. two of a kind side by side
    rows(2)

    # ---- 4. each remaining coordinate: centreline, nearest outer edge, or left to Fully Define
    for it in items:
        for axis in ("x", "y"):
            if axis in located[it["id"]]:
                continue
            k = _AX[axis]
            pos = it[axis]
            cl = centerlines[axis]
            if cl is not None and _close(pos, cl["at"], tol):
                actions.append({"op": "on_line", "item": it["id"], "line": cl["id"]})
                used_lines.add(cl["id"])
                done(it["id"], axis, "centred on face")
                continue
            b = _bounds(ar[axis])
            edges = ar[axis]
            if edges:
                lo_e = min(edges, key=lambda r: r["at"])
                hi_e = max(edges, key=lambda r: r["at"])
                if it["kind"] == "rect":
                    x0, y0, x1, y1 = it["bbox"]
                    s_lo, s_hi = (x0, x1) if axis == "x" else (y0, y1)
                    d_lo, d_hi = abs(s_lo - lo_e["at"]), abs(hi_e["at"] - s_hi)
                    if b is None or d_lo <= d_hi + tol:
                        actions.append({"op": "edge_dist", "item": it["id"], "axis": axis, "ref": lo_e["id"],
                                        "side": "lo", "value": d_lo})
                    else:
                        actions.append({"op": "edge_dist", "item": it["id"], "axis": axis, "ref": hi_e["id"],
                                        "side": "hi", "value": d_hi})
                else:
                    d_lo, d_hi = abs(pos - lo_e["at"]), abs(hi_e["at"] - pos)
                    ref = lo_e if (b is None or d_lo <= d_hi + tol) else hi_e
                    actions.append({"op": "edge_dist", "item": it["id"], "axis": axis, "ref": ref["id"],
                                    "side": "center", "value": abs(pos - ref["at"])})
                last = actions[-1]
                if last["value"] <= tol:
                    # on the edge itself: a relation, never a zero dimension
                    last["op"] = "on_edge"
                    del last["value"]
                    done(it["id"], axis, "on edge")
                else:
                    done(it["id"], axis, "from edge")
            # no model edge along this axis: Fully Define Sketch locates it from the origin

    # drop centrelines nothing uses (they would only add under-defined clutter)
    actions = [a for a in actions if a["op"] != "centerline" or a["id"] in used_lines]
    return {"centerlines": [c for c in centerlines.values() if c and c["id"] in used_lines],
            "actions": actions, "located": located}


def summarize(plan: Dict) -> Dict[str, int]:
    """Counts of each action kind (for tool results)."""
    out: Dict[str, int] = {}
    for a in plan.get("actions", []):
        out[a["op"]] = out.get(a["op"], 0) + 1
    return out


def model_to_sketch(T, p) -> Tuple[float, float, float]:
    """Apply a SolidWorks MathTransform ArrayData (ISketch.ModelToSketchTransform) to a model point.
    Same row-vector convention partdrawing._pd_sketch_xy uses (checked live there for view
    sketches): p' = scale * (p . R) + t, with R = ArrayData[0:9] row-major, t = [9:12],
    scale = [12]. A result whose z is not ~0 is not in the sketch plane."""
    R, t, k = list(T[0:9]), list(T[9:12]), T[12]
    x, y, z = p
    return (k * (x * R[0] + y * R[3] + z * R[6]) + t[0],
            k * (x * R[1] + y * R[4] + z * R[7]) + t[1],
            k * (x * R[2] + y * R[5] + z * R[8]) + t[2])


def standalone_points(points: List[Tuple[float, float]], used: List[Tuple[float, float]],
                      tol: float = 1e-9) -> List[int]:
    """Indexes of `points` that are not an end or centre point of any segment (`used`): the
    position points a Hole Wizard sketch or sketch_point makes."""
    out = []
    for i, p in enumerate(points):
        if not any(abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol for q in used):
            out.append(i)
    return out
