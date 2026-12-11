"""extrude_sketch / cut_extrude end conditions (no SolidWorks): name checking, the swconst values,
and picking the face / vertex / plane the feature ends at."""

import pytest

from solidworks_mcp.constants import SwEndConditions
from solidworks_mcp.automation.features import FeatureOperations, resolve_end_condition
from solidworks_mcp.automation import features
from solidworks_mcp.utils.units import UnitConverter


@pytest.fixture(autouse=True)
def _no_variant(monkeypatch):
    monkeypatch.setattr(features, "_nothing_disp", lambda: None)


def test_swconst_values():
    # swEndConditions_e (swconst): 2 is Up To Next, which tests/live found in cut_extrude
    assert SwEndConditions.swEndCondBlind == 0
    assert SwEndConditions.swEndCondThroughAll == 1
    assert SwEndConditions.swEndCondThroughNext == 2
    assert SwEndConditions.swEndCondUpToVertex == 3
    assert SwEndConditions.swEndCondUpToSurface == 4
    assert SwEndConditions.swEndCondOffsetFromSurface == 5
    assert SwEndConditions.swEndCondMidPlane == 6


@pytest.mark.parametrize("kw,name,value", [
    ({}, "blind", 0),
    ({"both_directions": True}, "mid_plane", 6),
    ({"through_all": True}, "through_all", 1),
    ({"end_condition": "Up To Next"}, "up_to_next", 2),
    ({"end_condition": "up-to-surface", "up_to": [0, 0, 10]}, "up_to_surface", 4),
    ({"end_condition": "up_to_face", "up_to": "Plane1"}, "up_to_surface", 4),
    ({"end_condition": "offset_from_surface", "up_to": [0, 0, 10], "offset": 2}, "offset_from_surface", 5),
    ({"end_condition": "up_to_vertex", "up_to": [5, 5, 5]}, "up_to_vertex", 3),
    ({"end_condition": "midplane"}, "mid_plane", 6),
])
def test_resolve(kw, name, value):
    n, v, ref, err = resolve_end_condition(**kw)
    assert err is None and n == name and v == value


@pytest.mark.parametrize("kw,needle", [
    ({"end_condition": "sideways"}, "must be one of"),
    ({"end_condition": "up_to_surface"}, "needs up_to"),
    ({"end_condition": "offset_from_surface", "up_to": [0, 0, 1]}, "needs offset"),
    ({"end_condition": "up_to_vertex", "up_to": "Plane1"}, "not a name"),
])
def test_resolve_errors(kw, needle):
    *_, err = resolve_end_condition(**kw)
    assert err and needle in err


class Pt:
    def __init__(self, p):
        self.GetPoint = p
        self.selected = None

    def Select4(self, append, data):
        self.selected = (append, data.Mark)
        return True


class Edge:
    def __init__(self, a, b):
        self.GetStartVertex, self.GetEndVertex = Pt(a), Pt(b)


class Face:
    def __init__(self, z):
        self.z = z
        self.selected = None

    def GetClosestPointOn(self, x, y, zz):
        return (x, y, self.z)

    def Select4(self, append, data):
        self.selected = (append, data.Mark)
        return True


class Body:
    def __init__(self, faces, edges):
        self.faces, self.edges = faces, edges

    def GetFaces(self):
        return self.faces

    def GetEdges(self):
        return self.edges


class SD:
    Mark = 0


class SelMgr:
    @property
    def CreateSelectData(self):
        return SD()


class Ext:
    def __init__(self):
        self.calls = []

    def SelectByID2(self, name, typ, *a):
        self.calls.append((name, typ, a[3], a[4]))     # append, mark
        return name == "Plane1" and typ == "PLANE"


class Doc:
    def __init__(self, bodies):
        self.bodies = bodies
        self.SelectionManager = SelMgr()
        self.Extension = Ext()

    def GetBodies2(self, t, visible):
        return self.bodies


def ops():
    o = FeatureOperations.__new__(FeatureOperations)
    o._units = UnitConverter()
    return o


def test_select_face_by_point_with_mark_1():
    top, bottom = Face(0.010), Face(0.0)
    doc = Doc([Body([bottom, top], [])])
    assert ops()._select_end_reference(doc, "surface", [5, 5, 10], "mm") is None
    assert top.selected == (True, 1) and bottom.selected is None


def test_face_too_far_is_refused():
    doc = Doc([Body([Face(0.0)], [])])
    err = ops()._select_end_reference(doc, "surface", [5, 5, 10], "mm")
    assert err and "within 1 mm" in err


def test_select_vertex_by_point():
    e = Edge((0, 0, 0), (0.02, 0.0, 0.01))
    doc = Doc([Body([], [e])])
    assert ops()._select_end_reference(doc, "vertex", [20, 0, 10], "mm") is None
    assert e.GetEndVertex.selected == (True, 1) and e.GetStartVertex.selected is None


def test_select_plane_by_name():
    doc = Doc([])
    assert ops()._select_end_reference(doc, "surface", "Plane1", "mm") is None
    assert doc.Extension.calls[0] == ("Plane1", "PLANE", True, 1)
    assert "No plane" in ops()._select_end_reference(doc, "surface", "Nope", "mm")
