"""Batch 3 (geometry.py): faces/edges by description, persistent ids, hole recognition, STEP import."""

import math
import pytest
from conftest import approx
from test_basic_features import make_block

pytestmark = pytest.mark.live


def _plate(s):
    make_block(s)                                    # x +-50, y +-25, z 0..20 (Front plane, +Z up)
    s.do("add_hole", -30, 0, 20, -30, 0, 8, through_all=True, unit="mm")
    s.do("add_hole", 30, 0, 20, 30, 0, 12, through_all=True, unit="mm")


def test_find_faces_by_description(scratch):
    s = scratch
    _plate(s)
    top = s.data("find_face", "front")              # +Z face, the one with the holes
    assert top["kind"] == "plane" and approx(top["point_mm"][2], 20)
    assert approx(top["area_mm2"], 5000 - math.pi * (16 + 36), rel=1e-4), top
    assert top["selected"]
    side = s.data("find_face", "+x")
    assert approx(side["area_mm2"], 50 * 20) and approx(side["point_mm"][0], 50)
    big = s.data("find_face", "largest_hole")
    assert big["kind"] == "hole" and approx(big["diameter_mm"], 12) and approx(big["length_mm"], 20)
    small = s.data("find_face", "hole:8")
    assert approx(small["center_mm"][0], -30)
    assert not s.do("find_face", "hole:5", expect=False)["success"]
    faces = s.data("list_faces")["faces"]
    assert sum(1 for f in faces if f["kind"] == "plane") == 6
    assert sum(1 for f in faces if f["kind"] == "hole") >= 2
    circles = s.data("list_edges", kind="circle")["edges"]
    assert sorted({round(e["diameter_mm"], 3) for e in circles}) == [8.0, 12.0]


def test_ids_survive_later_features(scratch):
    s = scratch
    _plate(s)
    hole = s.data("find_face", "largest_hole", select=False)
    side = s.data("find_face", "+x", select=False)
    s.do("add_hole", 0, 15, 20, 0, 15, 5, through_all=True, unit="mm")   # a later feature
    r = s.data("select_by_id", hole["id"])
    assert r["selected"] and approx(r["diameter_mm"], 12), r
    r = s.data("select_by_id", side["id"], append=True)
    assert r["selected"] and approx(r["point_mm"][0], 50), r


def test_recognize_holes_and_step_import(scratch):
    s = scratch
    _plate(s)
    r = s.data("recognize_holes")
    assert r["sizes"] == [{"diameter_mm": 8.0, "count": 1}, {"diameter_mm": 12.0, "count": 1}], r
    assert all(approx(h["depth_mm"], 20) for h in r["holes"]), r
    vol = s.volume()
    step = s.path("plate.STEP")
    s.do("export_file", step)
    r = s.a.import_step(step)
    s._note_new_docs()
    assert r["success"], r
    d = r["data"]
    assert approx(d["volume_mm3"], vol, rel=1e-4), d
    assert sorted(d["size_mm"]) == sorted([100.0, 50.0, 20.0]) or \
        all(approx(a, b, abs_=0.01) for a, b in zip(sorted(d["size_mm"]), [20, 50, 100])), d
    assert d["hole_sizes"] == [{"diameter_mm": 8.0, "count": 1}, {"diameter_mm": 12.0, "count": 1}], d
