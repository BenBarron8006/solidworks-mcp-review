"""
Offline replay: reproduce one drawing decision after SolidWorks has closed, from a small versioned
JSON fixture, by running the same production code that made the decision.

Two replay boundaries, chosen by where the bad decision happened (docs/REPLAY.md):

  checker            the inputs the scorer/checker actually consumed: the check_drawing data and the
                     drawing observations (attachments, display text, raw values, configurations,
                     tables, model counts). Replayed through benchmark.scoring.score_part.
  adapter_selection  the candidate entities a drawing adapter chose from and its ordered selection
                     attempts with their return values. Replayed by building a fake view from the
                     candidates and calling the production adapter method (e.g. add_hole_table).

A fixture never carries the expected answer. That lives in a separate expected-results record
derived from the approved spec, a reference drawing or a human-confirmed diagnosis; the historical
checker output kept in a fixture is for diagnosis only.

Pure Python. Nothing here talks to SolidWorks.
"""

import copy
import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional

FIXTURE_SCHEMA = "solidworks-mcp/replay@1"
EXPECTED_SCHEMA = "solidworks-mcp/replay-expected@1"
BOUNDARIES = ("checker", "adapter_selection")
ORIGINS = ("synthetic", "recorded")

# things that must never be in a committed fixture
_PRIVATE = [re.compile(p, re.I) for p in (r"(?<![a-z])[a-z]:[\\/]", r"/home/", r"/users/", r"\\users\\",
                                          r"\.sldprt\b", r"\.sldasm\b", r"\.slddrw\b", r"@[a-z0-9-]+\.[a-z]{2,}")]


class FixtureError(ValueError):
    pass


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def privacy_problems(data) -> List[str]:
    """Strings that look like absolute paths, native CAD file names or e-mail addresses."""
    out = []
    for s in _strings(data):
        for p in _PRIVATE:
            if p.search(s):
                out.append(s)
                break
    return out


def validate_fixture(fx: Dict, where="fixture") -> None:
    def need(cond, msg):
        if not cond:
            raise FixtureError(f"{where}: {msg}")
    need(fx.get("schema") == FIXTURE_SCHEMA, f"schema must be {FIXTURE_SCHEMA}")
    need(fx.get("boundary") in BOUNDARIES, f"boundary must be one of {BOUNDARIES}")
    prov = fx.get("provenance") or {}
    need(prov.get("origin") in ORIGINS, f"provenance.origin must be one of {ORIGINS}")
    for k in ("repo_commit", "operation"):
        need(prov.get(k), f"provenance.{k} is required")
    need("solidworks" in prov, "provenance.solidworks is required (null values when unknown)")
    need("expected" not in fx and "answer" not in fx, "a fixture must not carry the expected answer")
    inputs = fx.get("inputs") or {}
    if fx["boundary"] == "checker":
        need(isinstance(inputs.get("observations"), dict), "checker fixtures need inputs.observations")
        need("check" in inputs, "checker fixtures need inputs.check (what the checker consumed; may be null)")
    else:
        need(isinstance(inputs.get("candidates"), list) and inputs["candidates"], "adapter fixtures need candidates")
        need(isinstance(inputs.get("request"), dict), "adapter fixtures need the request (arguments)")
        need(isinstance(fx.get("recorded_attempts"), list), "adapter fixtures need recorded_attempts")
    bad = privacy_problems(fx)
    need(not bad, f"private or native-file strings: {bad[:3]}")


def load_fixture(path) -> Dict:
    fx = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_fixture(fx, str(path))
    return fx


def load_expected(path) -> Dict:
    ex = json.loads(Path(path).read_text(encoding="utf-8"))
    if ex.get("schema") != EXPECTED_SCHEMA:
        raise FixtureError(f"{path}: schema must be {EXPECTED_SCHEMA}")
    if not ex.get("derived_from"):
        raise FixtureError(f"{path}: say what the expected outcome was derived from (never the checker)")
    return ex


# ---------------------------------------------------------------- checker boundary
def scoped_part(part, requirement_ids: Optional[Iterable[str]]):
    """The part with its identity answer key narrowed to the requirements a replay is about."""
    if not requirement_ids:
        return part
    keep = set(requirement_ids)
    p = copy.copy(part)
    p.expected = dict(part.expected, requirements=[r for r in part.expected.get("requirements", [])
                                                   if r["id"] in keep])
    return p


def replay_checker(fx: Dict, part, requirement_ids: Optional[Iterable[str]] = None):
    """Score the recorded inputs with the production scorer. Returns a PartScore."""
    from .scoring import score_part
    if fx["boundary"] != "checker":
        raise FixtureError("not a checker fixture")
    inp = fx["inputs"]
    run = {"status": "ok", "check": copy.deepcopy(inp.get("check")),
           "items": {"observations": copy.deepcopy(inp["observations"])}}
    return score_part(scoped_part(part, requirement_ids), run)


# ---------------------------------------------------------------- adapter boundary
class _Curve:
    def __init__(self, c):
        self.IsCircle, self.IsLine = c["type"] == "circle", c["type"] == "line"
        if self.IsCircle:
            self.CircleParams = (*c["center"], *c.get("axis", (0.0, 0.0, 1.0)), c["r"])
        self.line = c.get("line")


class _Edge:
    def __init__(self, c):
        self.id, self.GetCurve = c["id"], _Curve(c)

    def GetClosestPointOn(self, x, y, z):
        cv = self.GetCurve
        if cv.IsCircle:
            return tuple(cv.CircleParams[0:3])
        (x0, y0), (x1, y1) = cv.line
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / ((dx * dx + dy * dy) or 1.0)))
        return (x0 + t * dx, y0 + t * dy, z)


class ReplayView:
    """A drawing view rebuilt from recorded candidates. SelectEntity returns what was recorded for that
    entity (so a recorded selection failure replays as a failure) and logs every attempt in order."""

    def __init__(self, fx: Dict):
        inp = fx["inputs"]
        self.edges = [_Edge(c) for c in inp["candidates"]]
        self.Name = (inp.get("view") or {}).get("id", "V-REPLAY")
        T = (inp.get("view") or {}).get("model_to_view", [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1.0])
        self.ModelToViewTransform = type("T", (), {"ArrayData": T})()
        self._returns = {c["id"]: c.get("select_returns", True) for c in inp["candidates"]}
        self.attempts: List[Dict] = []
        self.table_rows = inp.get("table_rows") or [["TAG", "X", "Y", "SIZE"]]

    def GetVisibleEntities2(self, comp, kind):
        return list(self.edges)

    def SelectEntity(self, e, append):
        eid = getattr(e, "id", None)
        ok = bool(self._returns.get(eid, False))
        self.attempts.append({"entity": eid, "append": bool(append), "returned": ok})
        return ok

    def InsertHoleTable3(self, *a):
        rows = self.table_rows

        class _T:
            RowCount, ColumnCount = len(rows), len(rows[0])

            def Text(self, r, c):
                return rows[r][c]
        return _T()


class _ReplayDrawing:
    def __init__(self, view):
        self.view = view
        self.SelectionManager = type("SM", (), {"SetSelectedObjectMark": lambda *a: True})()

    def ActivateView(self, name):
        return True

    def ClearSelection2(self, *a):
        return True


def replay_selection(fx: Dict, automation) -> Dict:
    """Run the production adapter operation named in the fixture against a ReplayView. Returns
    {'result': tool result, 'attempts': ordered SelectEntity attempts}."""
    if fx["boundary"] != "adapter_selection":
        raise FixtureError("not an adapter fixture")
    op = fx["provenance"]["operation"]
    view = ReplayView(fx)
    drw = _ReplayDrawing(view)
    automation._d2_view = lambda name: (drw, view, None)
    req = dict(fx["inputs"]["request"])
    if op != "add_hole_table":
        raise FixtureError(f"no adapter replay for {op!r} yet")
    result = automation.add_hole_table(**req)
    return {"result": result, "attempts": view.attempts}


# ---------------------------------------------------------------- import from a future authorized run
def anonymize(observations: Dict, names: Optional[Dict[str, str]] = None) -> Dict:
    """Copy of observations with document ids, titles and any path-like strings replaced by stable
    placeholders (DOC-1, DOC-2, ...). names maps known real strings to chosen ids first."""
    names = dict(names or {})
    counter = [len(names)]

    def sub(s):
        if s in names:
            return names[s]
        if any(p.search(s) for p in _PRIVATE):
            counter[0] += 1
            names[s] = f"DOC-{counter[0]}"
            return names[s]
        return s

    def walk(x):
        if isinstance(x, str):
            return sub(x)
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x
    return walk(copy.deepcopy(observations))


def minimize(observations: Dict, entities: Iterable[str]) -> Dict:
    """Keep only annotations, table rows and model features that touch `entities` (plus the drawing
    and view context). Run the regression after minimizing: it must still fail the same way."""
    ents = set(entities)
    o = copy.deepcopy(observations)
    o["annotations"] = [a for a in o.get("annotations", []) if set(a.get("attached") or []) & ents]
    for t in o.get("tables", []):
        t["rows"] = [r for r in t.get("rows", []) if r.get("feature") in ents]
    o["tables"] = [t for t in o.get("tables", []) if t["rows"]]
    if "model" in o:
        o["model"]["features"] = [f for f in o["model"].get("features", [])
                                  if f.get("id") in ents or set(f.get("members") or []) & ents]
    return o


def capture_checker_fixture(observations: Dict, check: Optional[Dict], *, origin: str, repo_commit: str,
                            operation: str, options: Optional[Dict] = None, solidworks: Optional[Dict] = None,
                            historical_output: Optional[Dict] = None, notes: str = "") -> Dict:
    """Build a checker fixture from observations a run already produced (never from a live session
    here). Raw values stay next to display text, so a unit-conversion bug survives the capture."""
    fx = {"schema": FIXTURE_SCHEMA, "boundary": "checker",
          "provenance": {"origin": origin, "repo_commit": repo_commit, "operation": operation,
                         "options": options or {}, "solidworks": solidworks or {"version": None, "service_pack": None},
                         "notes": notes},
          "inputs": {"check": check, "observations": observations}}
    if historical_output is not None:
        fx["historical_output"] = historical_output
    validate_fixture(fx)
    return fx
