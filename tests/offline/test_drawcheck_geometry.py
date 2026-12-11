"""Pure-geometry helpers of the drawing rule check (solidworks_mcp/automation/drawcheck.py)."""

import math
import random

import pytest

from solidworks_mcp.automation import drawcheck as dc

BOX = (0.0, 0.0, 1.0, 1.0)


# ---------------------------------------------------------------- reference implementations
def _sampled_inside(p, q, box, n=20001):
    """Length of p-q inside box, by sampling (slow, obviously right)."""
    L = math.dist(p, q)
    inside = 0
    for i in range(n):
        t = i / (n - 1)
        x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
            inside += 1
    return L * inside / n


def _rand_seg(rng):
    return ((rng.uniform(-1, 2), rng.uniform(-1, 2)), (rng.uniform(-1, 2), rng.uniform(-1, 2)))


# ---------------------------------------------------------------- _seg_hits_box
@pytest.mark.parametrize("p,q,expected", [
    ((-1, 0.5), (2, 0.5), True),        # straight through
    ((0.2, 0.2), (0.8, 0.8), True),     # wholly inside
    ((0.5, 0.5), (0.5, 0.5), True),     # a point inside
    ((-1, 2), (2, 2), False),           # above
    ((2, -1), (2, 2), False),           # to the right, vertical
    ((-1, 1.0), (2, 1.0), False),       # runs along the top edge: touching does not count
    ((1.0, -1), (1.0, 2), False),       # runs along the right edge
    ((-1, 0.5), (0.0, 0.5), False),     # ends on the left edge
    ((-0.5, 0.6), (0.6, -0.5), True),   # clips the bottom-left corner (0.1 deep)
    ((-0.5, 0.4), (0.4, -0.5), False),  # misses the bottom-left corner
])
def test_seg_hits_box_cases(p, q, expected):
    assert dc._seg_hits_box(p, q, BOX) is expected
    assert dc._seg_hits_box(q, p, BOX) is expected      # direction does not matter


def test_seg_hits_box_degenerate_box():
    # a box smaller than twice the shrink margin can't be hit
    assert dc._seg_hits_box((-1, 0), (1, 0), (0, -0.0002, 0.0004, 0.0002)) is False


def test_seg_hits_box_matches_sampling():
    rng = random.Random(1)
    for _ in range(400):
        p, q = _rand_seg(rng)
        shrunk = (0.0003, 0.0003, 1 - 0.0003, 1 - 0.0003)
        ref = _sampled_inside(p, q, shrunk, 4001)
        if 0 < ref < 2e-3:
            continue      # grazing: sampling can't decide
        assert dc._seg_hits_box(p, q, BOX) is (ref > 0), (p, q, ref)


# ---------------------------------------------------------------- _inside_len
@pytest.mark.parametrize("p,q,expected", [
    ((-1, 0.5), (2, 0.5), 1.0),
    ((0, 0), (2, 2), math.sqrt(2)),
    ((0.25, 0.25), (0.75, 0.25), 0.5),
    ((2, 0), (3, 5), 0.0),
    ((0.5, 2), (0.5, 3), 0.0),
    ((-0.5, 0.4), (0.4, -0.5), 0.0),
])
def test_inside_len_cases(p, q, expected):
    assert dc._inside_len(p, q, BOX) == pytest.approx(expected, abs=1e-12)


def test_inside_len_matches_sampling():
    rng = random.Random(2)
    for _ in range(300):
        p, q = _rand_seg(rng)
        ref = _sampled_inside(p, q, BOX)
        assert dc._inside_len(p, q, BOX) == pytest.approx(ref, abs=2e-3 * max(1, math.dist(p, q))), (p, q)


def test_extent_along():
    box = (0, 0, 0.3, 0.1)
    assert dc._extent_along((0, 0), (1, 0.2), box) == pytest.approx(0.3)   # mostly horizontal
    assert dc._extent_along((0, 0), (0.2, 1), box) == pytest.approx(0.1)   # mostly vertical


# ---------------------------------------------------------------- _seg_cross
def test_seg_cross_x():
    assert dc._seg_cross((0, 0), (1, 1), (0, 1), (1, 0)) is True


def test_seg_cross_parallel_and_collinear():
    assert dc._seg_cross((0, 0), (1, 0), (0, 1), (1, 1)) is False
    assert dc._seg_cross((0, 0), (1, 0), (0.5, 0), (2, 0)) is False


def test_seg_cross_apart():
    assert dc._seg_cross((0, 0), (1, 0), (2, -1), (2, 1)) is False       # beyond p-q's end
    assert dc._seg_cross((0, 0), (1, 0), (0.5, 0.1), (0.5, 1)) is False  # a-b stops short


def test_seg_cross_ignores_crossings_at_pq_ends():
    # extension lines start on the part, so a crossing within end_gap of p or q does not count
    p, q = (0, 0), (0.1, 0)
    assert dc._seg_cross(p, q, (0.0005, -1), (0.0005, 1)) is False
    assert dc._seg_cross(p, q, (0.0995, -1), (0.0995, 1)) is False
    assert dc._seg_cross(p, q, (0.002, -1), (0.002, 1)) is True


def test_seg_cross_zero_length():
    assert dc._seg_cross((0, 0), (0, 0), (-1, -1), (1, 1)) is False


# ---------------------------------------------------------------- _box_crosses_circle
@pytest.mark.parametrize("circle,expected", [
    ((0.5, 0.5, 0.1), True),      # small circle drawn inside the text box crosses the text
    ((0.5, 0.5, 5.0), False),     # box wholly inside the circle
    ((3.0, 3.0, 0.5), False),     # wholly outside
    ((1.5, 0.5, 0.7), True),      # edge of circle cuts the right side
    ((1.5, 0.5, 0.4), False),     # stops short of the right side
])
def test_box_crosses_circle(circle, expected):
    assert dc._box_crosses_circle(BOX, circle) is expected


def test_box_crosses_circle_degenerate_box():
    assert dc._box_crosses_circle((0, 0, 0.0004, 0.0004), (0, 0, 0.0002)) is False


# ---------------------------------------------------------------- small helpers
def test_box_overlap_gap():
    a, b = (0, 0, 1, 1), (0.9, 0.9, 2, 2)
    assert dc._box_overlap(a, b)
    assert not dc._box_overlap(a, b, gap=0.2)     # overlap of 0.1 is within a 0.2 allowance
    assert not dc._box_overlap(a, (1, 0, 2, 1))   # touching only


@pytest.mark.parametrize("sc,text", [(1, "1:1"), (2, "2:1"), (0.5, "1:2"), (0.25, "1:4"),
                                      (1 / 3, "1:3"), (1.5, "1.5:1"), (0.0625, "1:16")])
def test_ratio(sc, text):
    assert dc._ratio(sc) == text


@pytest.mark.parametrize("raw,plain", [("<MOD-DIAM>6.5 THRU", "#6.5 THRU"), ("", ""), (None, ""),
                                        ("25", "25"), ("<FONT size=3>R<FONT>2", "#R#2")])
def test_plain(raw, plain):
    assert dc._plain(raw) == plain


def test_mm():
    assert dc._mm((0.0123456, 0, 0.1, -0.0002)) == [12.3, 0.0, 100.0, -0.2]


def test_v_calls_methods_and_reads_properties():
    class Obj:
        prop = 7

        def meth(self, a=1):
            return a * 2
    o = Obj()
    assert dc._v(o, "prop") == 7
    assert dc._v(o, "meth") == 2
    assert dc._v(o, "meth", 5) == 10
