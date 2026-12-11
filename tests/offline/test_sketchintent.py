"""Design-intent planner for sketch locations (solidworks_mcp/sketchintent.py), no SolidWorks."""

import pytest

from solidworks_mcp import sketchintent as si

MM = 0.001


def face(w, h, x0=0.0, y0=0.0):
    """Edges of a w x h rectangular face (mm), lower-left at (x0, y0)."""
    a, b = x0 * MM, y0 * MM
    c, d = (x0 + w) * MM, (y0 + h) * MM
    return [{"id": "B", "p1": (a, b), "p2": (c, b)}, {"id": "T", "p1": (a, d), "p2": (c, d)},
            {"id": "L", "p1": (a, b), "p2": (a, d)}, {"id": "R", "p1": (c, b), "p2": (c, d)}]


def circle(iid, x, y, r=3):
    return {"id": iid, "kind": "circle", "x": x * MM, "y": y * MM, "size": r * MM}


def point(iid, x, y):
    return {"id": iid, "kind": "point", "x": x * MM, "y": y * MM}


def rect(iid, x0, y0, x1, y1):
    return {"id": iid, "kind": "rect", "bbox": (x0 * MM, y0 * MM, x1 * MM, y1 * MM),
            "size": ((x1 - x0) * MM, (y1 - y0) * MM)}


def ops(plan, op):
    return [a for a in plan["actions"] if a["op"] == op]


def test_centred_hole_goes_on_both_face_centrelines():
    plan = si.plan_intent([circle("h", 50, 30, 5)], face(100, 60))
    on = ops(plan, "on_line")
    assert {a["line"] for a in on} == {"CLx", "CLy"}
    cl = {c["id"]: c for c in ops(plan, "centerline")}
    assert cl["CLx"]["anchors"] == ["B", "T"] and cl["CLy"]["anchors"] == ["L", "R"]
    assert cl["CLx"]["at"] == pytest.approx(0.05)
    assert plan["located"]["h"] == {"x": "centred on face", "y": "centred on face"}
    assert not ops(plan, "edge_dist")


def test_mirrored_pair_symmetric_with_one_spacing_and_one_height():
    plan = si.plan_intent([circle("a", 20, 10), circle("b", 80, 10)], face(100, 60))
    sym = ops(plan, "symmetric")
    assert sym == [{"op": "symmetric", "items": ["a", "b"], "line": "CLx"}]
    sp = ops(plan, "spacing")
    assert len(sp) == 1 and sp[0]["value"] == pytest.approx(0.06) and sp[0]["axis"] == "x"
    ed = ops(plan, "edge_dist")
    assert len(ed) == 1 and ed[0]["item"] == "a" and ed[0]["axis"] == "y" and ed[0]["ref"] == "B"
    assert ed[0]["value"] == pytest.approx(0.01)
    # the unused y centreline is not created
    assert [c["id"] for c in ops(plan, "centerline")] == ["CLx"]


def test_different_sizes_are_not_paired():
    plan = si.plan_intent([circle("a", 20, 10, 3), circle("b", 80, 10, 4)], face(100, 60))
    assert not ops(plan, "symmetric")


def test_off_centre_hole_located_from_nearest_outer_edges():
    plan = si.plan_intent([circle("h", 85, 12)], face(100, 60))
    ed = {a["axis"]: a for a in ops(plan, "edge_dist")}
    assert ed["x"]["ref"] == "R" and ed["x"]["value"] == pytest.approx(0.015)
    assert ed["y"]["ref"] == "B" and ed["y"]["value"] == pytest.approx(0.012)
    assert not ops(plan, "centerline")


def test_face_not_at_origin():
    plan = si.plan_intent([circle("h", 30, 25)], face(40, 30, x0=10, y0=10))
    assert {a["line"] for a in ops(plan, "on_line")} == {"CLx", "CLy"}


def test_row_gets_in_line_and_pitch_and_lead_hole_from_edges():
    items = [circle(f"h{i}", 10 + 20 * i, 15) for i in range(4)]    # 10, 30, 50, 70 on a 100 wide face
    plan = si.plan_intent(items, face(100, 60))
    assert len(ops(plan, "in_line")) == 3
    assert [a["value"] for a in ops(plan, "spacing")] == pytest.approx([0.02] * 3)
    ed = ops(plan, "edge_dist")
    assert {(a["item"], a["axis"]) for a in ed} == {("h0", "x"), ("h0", "y")}
    for i in range(1, 4):
        assert plan["located"][f"h{i}"] == {"y": "in line", "x": "spacing"}


def test_centred_rectangle_pocket_symmetric_sides_and_edge_distance():
    plan = si.plan_intent([rect("p", 30, 40, 70, 50)], face(100, 60))
    on = ops(plan, "on_line")
    assert on == [{"op": "on_line", "item": "p", "line": "CLx"}]
    ed = ops(plan, "edge_dist")
    assert len(ed) == 1 and ed[0]["axis"] == "y" and ed[0]["ref"] == "T" and ed[0]["side"] == "hi"
    assert ed[0]["value"] == pytest.approx(0.01)


def test_rect_side_on_face_edge_becomes_relation_not_zero_dimension():
    plan = si.plan_intent([rect("p", 0, 20, 30, 40)], face(100, 60))
    oe = ops(plan, "on_edge")
    assert oe and oe[0]["ref"] == "L" and oe[0]["side"] == "lo" and "value" not in oe[0]
    assert all(a.get("value", 1) > 0 for a in ops(plan, "edge_dist"))


def test_no_face_pair_through_origin_uses_origin_midpoint():
    plan = si.plan_intent([circle("a", -25, 0), circle("b", 25, 0)], [])
    assert ops(plan, "origin_mid") == [{"op": "origin_mid", "items": ["a", "b"]}]
    assert ops(plan, "in_line")[0]["axis"] == "y"
    assert ops(plan, "spacing")[0]["value"] == pytest.approx(0.05)
    assert plan["located"]["a"] == {"x": "symmetric pair", "y": "through origin"}


def test_no_face_off_axis_items_left_to_fully_define():
    plan = si.plan_intent([circle("a", 12, 7)], [])
    assert plan["actions"] == []
    assert plan["located"]["a"] == {}


def test_hole_wizard_points_located_from_edges():
    plan = si.plan_intent([point("p1", 10, 10), point("p2", 90, 10)], face(100, 60))
    assert ops(plan, "symmetric")                 # points pair like circles
    assert ops(plan, "edge_dist")[0]["item"] == "p1"


def test_every_action_references_known_ids():
    items = [circle("a", 20, 10), circle("b", 80, 10), circle("c", 50, 30, 5), point("p", 93, 52),
             rect("r", 30, 40, 70, 50)]
    refs = face(100, 60)
    plan = si.plan_intent(items, refs)
    item_ids = {i["id"] for i in items}
    ref_ids = {r["id"] for r in refs}
    lines = {c["id"] for c in ops(plan, "centerline")}
    for a in plan["actions"]:
        for k in ("item",):
            if k in a:
                assert a[k] in item_ids
        for i in a.get("items", []):
            assert i in item_ids
        if "ref" in a:
            assert a["ref"] in ref_ids
        if "line" in a:
            assert a["line"] in lines
    # centrelines come before anything that uses them
    first_use = min(i for i, a in enumerate(plan["actions"]) if a.get("line"))
    assert all(plan["actions"][i]["op"] == "centerline" for i in range(first_use) if
               plan["actions"][i]["op"] == "centerline")
    assert all(i < first_use for i, a in enumerate(plan["actions"]) if a["op"] == "centerline")


def test_every_coordinate_is_located_once_on_a_face():
    items = [circle("a", 20, 10), circle("b", 80, 10), circle("c", 50, 30, 5), point("p", 93, 52),
             rect("r", 30, 40, 70, 50)] + [circle(f"q{i}", 10 + 10 * i, 50, 1) for i in range(3)]
    plan = si.plan_intent(items, face(100, 60))
    for iid, loc in plan["located"].items():
        assert set(loc) == {"x", "y"}, (iid, loc)


def test_model_to_sketch_identity_and_offset():
    ident = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert si.model_to_sketch(ident, (1, 2, 3)) == (1, 2, 3)
    # sketch on the top face (z = 0.01) of a part: plane normal +z, sketch origin at z = 0.01
    T = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, -0.01, 1]
    x, y, z = si.model_to_sketch(T, (0.02, 0.03, 0.01))
    assert (x, y) == pytest.approx((0.02, 0.03)) and z == pytest.approx(0)
    # rotated: sketch x = model y, sketch y = model z (row-vector convention: column 0 -> x')
    R = [0, 0, 1, 1, 0, 0, 0, 1, 0]
    assert si.model_to_sketch(R + [0, 0, 0, 1], (1, 2, 3)) == pytest.approx((2, 3, 1))


def test_standalone_points():
    pts = [(0, 0), (0.01, 0), (0.05, 0.02)]
    used = [(0, 0), (0.01, 0)]
    assert si.standalone_points(pts, used) == [2]


def test_summarize():
    plan = si.plan_intent([circle("a", 20, 10), circle("b", 80, 10)], face(100, 60))
    s = si.summarize(plan)
    assert s["symmetric"] == 1 and s["spacing"] == 1 and s["centerline"] == 1
