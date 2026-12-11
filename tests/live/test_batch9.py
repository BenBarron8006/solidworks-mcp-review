"""Batch 9: crop views, layers, exploded drawing views."""

import pytest
from test_drawings2 import _plate_drawing, _first_ok
from test_batch8 import _asm_with_block

pytestmark = pytest.mark.live


def test_crop_and_layers(scratch):
    s = scratch
    views = _plate_drawing(s)
    r = _first_ok(s, views, "crop_view", [-50, -25, 20], [0, 25, 20], unit="mm")
    assert r["data"]["view"], r
    r = s.data("create_layer", "DIMS", [255, 0, 0])
    assert "DIMS" in [l["name"] for l in r["layers"]] and r["current"] != "DIMS", r
    assert not s.do("create_layer", "DIMS", expect=False)["success"]
    r = s.data("set_layer", "DIMS", "dimensions")
    assert r["moved"] > 0, r
    r = s.data("set_layer", "DIMS", "none", visible=False, color=[0, 0, 255])
    assert r["layer"] == {"name": "DIMS", "color": [0, 0, 255], "visible": False}, r
    lay = {l["name"]: l for l in s.data("list_layers")["layers"]}
    assert lay["DIMS"]["visible"] is False


def test_exploded_drawing_view(scratch):
    s = scratch
    seed = _asm_with_block(s, 0)
    s.do("explode_assembly", [{"components": [seed], "distance": 60, "direction": "z"}], unit="mm")
    s.do("show_exploded", False)
    asm = s.save_as("asm.SLDASM")
    s.do("create_assembly_drawing", asm, exploded=False, balloons=False, pdf=False,
         save_path=s.path("asm.SLDDRW"))
    views = [v["name"] for v in s.data("list_drawing_items")["views"]]
    r = _first_ok(s, views, "set_view_exploded", True)
    assert r["data"]["exploded"] is True, r
    r = s.data("set_view_exploded", False, view=r["data"]["view"])
    assert r["exploded"] is False, r
