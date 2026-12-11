"""SketchDefineOperations._apply_intent against a fake SolidWorks sketch (no COM): the planned
actions turn into the right SketchManager / relation / dimension calls, and a dimension that
measures the wrong thing or over-defines the sketch is deleted again."""

import pytest

from solidworks_mcp.automation import sketchdefine
from solidworks_mcp.automation.sketchdefine import SketchDefineOperations

MM = 0.001


@pytest.fixture(autouse=True)
def _no_variant(monkeypatch):
    # the win32com stand-in can lose VARIANT after other tests' monkeypatching; the fakes ignore it
    monkeypatch.setattr(sketchdefine, "_nothing", lambda: None)


class Ent:
    def __init__(self, log, name, x=None, y=None, at=None, axis=None):
        self.log, self.name, self.X, self.Y, self.at, self.axis = log, name, x, y, at, axis

    def Select4(self, append, data):
        self.log.selected = (self.log.selected + [self]) if append else [self]
        return True


class Seg:
    def __init__(self, log, name, p1, p2):
        self.name = name
        self.GetStartPoint2 = Ent(log, name + ".start", *p1)
        self.GetEndPoint2 = Ent(log, name + ".end", *p2)
        self.ConstructionGeometry = True
        self.log = log

    def Select4(self, append, data):
        self.log.selected = (self.log.selected + [self]) if append else [self]
        return True


class Log:
    def __init__(self):
        self.selected = []
        self.calls = []
        self.status = 2          # under defined
        self.rel_count = 0
        self.overdefine_on = set()   # constraint commands that over-define


class RelMgr:
    def __init__(self, log):
        self.log = log

    def GetRelationsCount(self, _):
        return self.log.rel_count

    def GetRelations(self, _):
        return [object()] * self.log.rel_count

    def DeleteRelation(self, r):
        self.log.calls.append(("delete_relation",))
        self.log.rel_count -= 1
        self.log.status = 2


class Sketch:
    def __init__(self, log):
        self.log = log
        self.RelationManager = RelMgr(log)

    @property
    def GetConstrainedStatus(self):
        return self.log.status


class DimVal:
    def __init__(self, v):
        self.SystemValue = v


class Ann:
    def __init__(self, log, dd):
        self.log, self.dd = log, dd

    def Select3(self, append, data):
        self.log.selected = [self.dd]
        return True


class DD:
    def __init__(self, log, value):
        self.value = value
        self.GetAnnotation = Ann(log, self)

    def GetDimension2(self, i):
        return DimVal(self.value)


class SketchMgr:
    def __init__(self, log):
        self.log = log
        self.AddToDB = False

    def CreateCenterLine(self, x1, y1, z1, x2, y2, z2):
        self.log.calls.append(("centerline", round(x1, 6), round(y1, 6), round(x2, 6), round(y2, 6)))
        return Seg(self.log, "CL", (x1, y1), (x2, y2))

    def CreateLine(self, x1, y1, z1, x2, y2, z2):
        self.log.calls.append(("line", x1, y1, x2, y2))
        return Seg(self.log, "L", (x1, y1), (x2, y2))


class Ext:
    def SelectByID2(self, *a):
        return True


def _coord(e, axis):
    if e.at is not None:
        return e.at if e.axis == axis else None
    return e.X if axis == "x" else e.Y


class Doc:
    def __init__(self, log, wrong_dims=False):
        self.log = log
        self.SketchManager = SketchMgr(log)
        self.Extension = Ext()
        self.wrong_dims = wrong_dims

    def ClearSelection2(self, _):
        self.log.selected = []

    def SketchAddConstraints(self, cmd):
        self.log.calls.append(("rel", cmd, tuple(getattr(e, "name", "?") for e in self.log.selected)))
        self.log.rel_count += 1
        if cmd in self.log.overdefine_on:
            self.log.status = 4

    def _dim(self, axis):
        a, b = self.log.selected
        v = abs(_coord(a, axis) - _coord(b, axis))
        self.log.calls.append(("dim", axis, a.name, b.name, round(v, 6)))
        return DD(self.log, v + (0.001 if self.wrong_dims else 0))

    def AddHorizontalDimension2(self, x, y, z):
        return self._dim("x")

    def AddVerticalDimension2(self, x, y, z):
        return self._dim("y")

    def EditDelete(self):
        self.log.calls.append(("delete", [type(e).__name__ for e in self.log.selected]))


def make(items, refs, wrong_dims=False, overdefine_on=()):
    log = Log()
    log.overdefine_on = set(overdefine_on)
    ops = SketchDefineOperations()
    ops._sw_app = None
    iobj = {}
    for it in items:
        if it["kind"] in ("circle", "point"):
            iobj[it["id"]] = {"point": Ent(log, it["id"], it["x"], it["y"])}
        else:
            x0, y0, x1, y1 = it["bbox"]
            iobj[it["id"]] = {"x_lo": Ent(log, it["id"] + ".left", at=x0, axis="x"),
                              "x_hi": Ent(log, it["id"] + ".right", at=x1, axis="x"),
                              "y_lo": Ent(log, it["id"] + ".bottom", at=y0, axis="y"),
                              "y_hi": Ent(log, it["id"] + ".top", at=y1, axis="y")}
    robj = {}
    for r in refs:
        (x1, y1), (x2, _) = r["p1"], r["p2"]
        if abs(x1 - x2) < 1e-12:
            robj[r["id"]] = Ent(log, r["id"], at=x1, axis="x")
        else:
            robj[r["id"]] = Ent(log, r["id"], at=y1, axis="y")
    ops._intent_items = lambda sk, skip=(): (items, iobj)
    ops._intent_refs = lambda doc, sk: (refs, robj)
    doc = Doc(log, wrong_dims)
    return ops, doc, Sketch(log), log


def face(w, h):
    a, b, c, d = 0.0, 0.0, w * MM, h * MM
    return [{"id": "B", "p1": (a, b), "p2": (c, b)}, {"id": "T", "p1": (a, d), "p2": (c, d)},
            {"id": "L", "p1": (a, b), "p2": (a, d)}, {"id": "R", "p1": (c, b), "p2": (c, d)}]


def circ(iid, x, y, r=3):
    return {"id": iid, "kind": "circle", "x": x * MM, "y": y * MM, "size": r * MM}


def test_symmetric_pair_on_face():
    ops, doc, sk, log = make([circ("a", 20, 10), circ("b", 80, 10)], face(100, 60))
    rep = ops._apply_intent(doc, sk)
    assert ("centerline", 0.05, 0.0, 0.05, 0.06) in log.calls
    rels = [c for c in log.calls if c[0] == "rel"]
    assert ("rel", "sgATMIDDLE", ("CL.start", "B")) in rels
    assert ("rel", "sgATMIDDLE", ("CL.end", "T")) in rels
    assert ("rel", "sgSYMMETRIC", ("a", "b", "CL")) in rels
    dims = [c for c in log.calls if c[0] == "dim"]
    assert ("dim", "x", "a", "b", 0.06) in dims          # spacing
    assert ("dim", "y", "a", "B", 0.01) in dims          # height from the bottom edge
    assert rep["applied"] == {"centerline": 1, "symmetric": 1, "spacing": 1, "edge_dist": 1}
    assert "not_applied" not in rep
    assert not [c for c in log.calls if c[0] == "delete"]


def test_wrong_dimension_is_deleted_and_reported():
    ops, doc, sk, log = make([circ("h", 85, 12)], face(100, 60), wrong_dims=True)
    rep = ops._apply_intent(doc, sk)
    assert len([c for c in log.calls if c[0] == "delete"]) == 2
    assert rep["not_applied"] == ["edge_dist", "edge_dist"]


def test_over_defining_relation_is_removed_and_left_to_fully_define():
    ops, doc, sk, log = make([circ("a", 20, 10), circ("b", 80, 10)], face(100, 60),
                             overdefine_on={"sgSYMMETRIC"})
    rep = ops._apply_intent(doc, sk)
    assert ("delete_relation",) in log.calls
    assert "symmetric" in rep["not_applied"]
    assert log.status == 2


def test_failed_centerline_anchor_deletes_the_centerline():
    ops, doc, sk, log = make([circ("c", 50, 30, 5)], face(100, 60), overdefine_on={"sgATMIDDLE"})
    rep = ops._apply_intent(doc, sk)
    assert rep["applied"].get("centerline") is None
    assert any(c[0] == "delete" for c in log.calls)
    # nothing tried to use a centreline that does not exist
    assert not [c for c in log.calls if c[0] == "rel" and c[1] == "sgCOINCIDENT"]


def test_centred_pocket_rectangle():
    pocket = {"id": "p", "kind": "rect", "x": 0.05, "y": 0.045, "bbox": (0.03, 0.04, 0.07, 0.05),
              "size": (0.04, 0.01)}
    ops, doc, sk, log = make([pocket], face(100, 60))
    rep = ops._apply_intent(doc, sk)
    rels = [c for c in log.calls if c[0] == "rel"]
    assert ("rel", "sgSYMMETRIC", ("p.left", "p.right", "CL")) in rels
    assert ("dim", "y", "p.top", "T", 0.01) in log.calls
    assert "not_applied" not in rep


def test_no_items_does_nothing():
    ops, doc, sk, log = make([], face(100, 60))
    assert ops._apply_intent(doc, sk) == {"planned": 0}
    assert log.calls == []


@pytest.mark.parametrize("rep,warns,fully", [
    ({"ok": True, "status": "fully defined", "geometry_moved": False}, False, True),
    ({"ok": True, "status": "fully defined", "added": "nothing needed"}, False, True),
    ({"ok": False, "status": "under defined", "geometry_moved": False}, True, False),
    ({"ok": False, "status": "fully defined", "geometry_moved": True}, True, True),
    ({"ok": False, "why": "no active sketch"}, True, False),
])
def test_take_sketch_definition(rep, warns, fully):
    ops = SketchDefineOperations()
    ops._last_sketch_definition = rep
    warn, info = ops._take_sketch_definition()
    assert bool(warn) is warns
    assert info["fully_defined"] is fully
    assert ops._last_sketch_definition is None
    assert ops._take_sketch_definition() == ("", None)
