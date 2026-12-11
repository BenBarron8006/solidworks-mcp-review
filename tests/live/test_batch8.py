"""Batch 8: full-round fillet, component patterns, mirrored components, exploded views."""

import math
import pytest
from conftest import approx
from test_basic_features import make_block

pytestmark = pytest.mark.live


def _pos(s, name):
    c = [c for c in s.doc.GetComponents(True) if c.Name2 == name][0]
    return [round(v * 1000, 3) for v in list(c.Transform2.ArrayData)[9:12]]


def test_full_round_fillet(scratch):
    s = scratch
    make_block(s)                                    # x -50..50, y -25..25, z 0..20
    v0 = s.volume()
    s.do("full_round_fillet", [40, 0, 0], [50, 0, 10], [40, 0, 20], unit="mm")
    r = 10
    assert approx(s.volume(), v0 - (2 * r * r - math.pi * r * r / 2) * 50, rel=1e-4)


def _asm_with_block(s, x=0):
    make_block(s, 40, 20, 10)
    a = s.save_as("A.SLDPRT")
    s.new_assembly()
    s.do("insert_component", a, x, 0, 0, unit="mm")
    return s.data("list_components")["components"][0]["name"]


def test_component_patterns(scratch):
    s = scratch
    seed = _asm_with_block(s, 0)
    p0 = _pos(s, seed)
    r = s.data("pattern_components", seed, 3, 100, "x", unit="mm")
    assert len(r["new_components"]) == 2, r
    xs = sorted(_pos(s, n)[0] - p0[0] for n in r["new_components"])
    assert xs == pytest.approx([100, 200], abs=1e-3) or xs == pytest.approx([-200, -100], abs=1e-3), xs
    r = s.data("circular_pattern_components", seed, 4, "y")
    assert len(r["new_components"]) == 3, r
    assert len(s.data("list_components")["components"]) == 6


def test_mirror_and_explode(scratch):
    s = scratch
    seed = _asm_with_block(s, 150)
    p0 = _pos(s, seed)
    r = s.data("mirror_components", seed, "Right")
    assert len(r["new_components"]) == 1, r
    p1 = _pos(s, r["new_components"][0])
    assert abs(p1[0] + p0[0]) < 25, (p0, p1)          # other side of the Right plane (x -> -x)
    r = s.data("explode_assembly", [{"components": [seed], "distance": 80, "direction": "z"}], unit="mm")
    assert r["exploded_view"] and len(r["steps"]) == 1, r
    z_ex = _pos(s, seed)[2]
    s.do("show_exploded", False)
    z_col = _pos(s, seed)[2]
    assert z_ex == pytest.approx(p0[2] + 80, abs=1e-3) and z_col == pytest.approx(p0[2], abs=1e-3), (p0, z_ex, z_col)
    s.do("show_exploded", True)
    assert not s.do("show_exploded", True, view="NoSuch", expect=False)["success"]
