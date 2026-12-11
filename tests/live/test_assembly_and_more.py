"""Assemblies (insert, mate, interference, distance), tube frames and DFM on scratch files."""

import math
import pytest
from conftest import approx, _val
from test_basic_features import make_block

pytestmark = pytest.mark.live


def _saved_block(s, name, w=100, h=50, d=20):
    make_block(s, w, h, d)
    return s.save_as(name)


def test_assembly_mate_and_interference(scratch):
    s = scratch
    a = _saved_block(s, "A.SLDPRT")
    b = _saved_block(s, "B.SLDPRT", 40, 40, 10)
    asm = s.new_assembly()
    s.do("insert_component", a, 0, 0, 0, unit="mm")
    s.do("insert_component", b, 0, 0, 60, unit="mm")
    comps = s.data("list_components")["components"]
    assert len(comps) == 2
    # component order from SolidWorks is not guaranteed: pick A and B by name
    names = sorted((c["name"] for c in comps), key=lambda n: not n.endswith("_A-1"))
    assert names[0].endswith("_A-1") and names[1].endswith("_B-1"), names
    # B's bottom face (z=0 in B) onto A's top face (z=20 in A)
    s.do("add_mate", "coincident", names[0], 0, 0, 20, names[1], 0, 0, 0, unit="mm")
    d = s.data("measure_distance", names[0], names[1])
    assert approx(d["min_distance_mm"], 0, abs_=1e-3), d
    r = s.data("check_interference")
    assert not r.get("interferences"), r
    # a third copy of A overlapping the first by 10 mm in z
    s.do("insert_component", a, 0, 0, 10, unit="mm")
    r = s.data("check_interference")
    inter = r.get("interferences") or r.get("pairs") or []
    assert inter, r
    by_pair = {tuple(sorted(c.rsplit("_", 1)[-1] for c in i["components"])): i["volume_mm3"] for i in inter}
    # A-2 spans z 10..30: overlaps A-1 (z 0..20) by 100x50x10 and B (z 20..30) by 40x40x10
    assert approx(by_pair[("A-1", "A-2")], 100 * 50 * 10, rel=1e-3), inter
    assert approx(by_pair[("A-2", "B-1")], 40 * 40 * 10, rel=1e-3), inter


def test_tube_frame_cut_list(scratch):
    s = scratch
    s.new_part()
    seg = [[[0, 0, 0], [500, 0, 0]], [[500, 0, 0], [500, 300, 0]], [[500, 300, 0], [0, 300, 0]],
           [[0, 300, 0], [0, 0, 0]]]
    s.do("create_tube_frame", seg, profile="round", size="25 x 2 mm", unit="mm", new_part=False)
    cl = s.data("get_cut_list")
    items = cl.get("items") or cl.get("cut_list") or []
    assert sum(int(i.get("quantity", i.get("qty", 1))) for i in items) == 4, cl
    # mitered corners: volume = centre-line length x tube section
    area = math.pi / 4 * (25 ** 2 - 21 ** 2)
    assert approx(s.volume(), 1600 * area, rel=0.01)


def test_dfm_mill_flags_deep_small_hole(scratch):
    s = scratch
    make_block(s, d=60)
    s.do("add_hole", 0, 20, 60, 0, 0, 2, through_all=True, unit="mm")  # 2 mm x 60 mm: 30xD
    r = s.do("dfm_check", process="mill", highlight=False)
    issues = r["data"]["processes"]["mill"]["issues"]
    assert any("hole" in str(i).lower() for i in issues), issues
