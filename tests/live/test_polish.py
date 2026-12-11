"""Batch 4 (polish.py): self test, 3D-print check, mesh comparison."""

import pytest
from conftest import approx
from test_basic_features import make_block

pytestmark = pytest.mark.live


def test_self_test_cleans_up(scratch):
    s = scratch
    make_block(s)                         # our scratch part is the active doc before and after
    before = s.doc.GetTitle
    r = s.a.self_test()
    assert r["success"], r
    assert s.a._sw_app.ActiveDoc.GetTitle == before


def test_printability_overhang(scratch):
    s = scratch
    s.new_part()
    s.do("create_sketch", "Front")
    s.do("draw_rectangle", -10, -10, 10, 10, unit="mm")
    s.do("extrude_sketch", 20, unit="mm")                        # post z 0..20
    s.do("create_sketch_on_face", 0, 0, 20, unit="mm")
    s.do("draw_rectangle", -30, -10, 30, 10, unit="mm")
    s.do("extrude_sketch", 5, unit="mm")                         # T top z 20..25
    r = s.data("check_printability", "+z", 45, bed_mm=[200, 200, 200])
    assert approx(r["overhang_mm2"], 800, rel=1e-3) and approx(r["bed_contact_mm2"], 400, rel=1e-3), r
    assert r["needs_support"] and r["fits_bed"] and approx(r["height_mm"], 25)
    r = s.data("check_printability", "-z", 45)                    # upside down: flat top on the bed
    assert not r["needs_support"] and approx(r["bed_contact_mm2"], 1200, rel=1e-3), r


def test_compare_to_mesh(scratch):
    s = scratch
    make_block(s)                                                # 100 x 50 x 20
    stl = s.path("block.STL")
    s.do("export_file", stl)
    r = s.data("compare_to_mesh", stl)
    assert r["max_deviation_mm"] < 0.01 and abs(r["volume_diff_pct"]) < 0.1, r
    s.do("create_sketch_on_face", 0, 0, 20, unit="mm")
    s.do("draw_rectangle", -10, -10, 10, 10, unit="mm")
    s.do("cut_extrude", 5, unit="mm")                            # 20 x 20 x 5 pocket after the export
    r = s.data("compare_to_mesh", stl)
    assert approx(r["max_deviation_mm"], 5, abs_=0.05), r
    assert approx(r["mesh_volume_mm3"] - r["part_volume_mm3"], 2000, rel=1e-3), r
