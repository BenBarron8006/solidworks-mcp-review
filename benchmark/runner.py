"""
Runner: drives build(part) and draw(part) over the registry and records what came back. The two
callables are supplied by the caller, so this module never touches SolidWorks. The live SolidWorks side
wires them to the live MCP tools; tests pass fakes.

  build(part)  -> truthy, or an MCP-style result {'success': bool, 'message': str, ...}
  draw(part)   -> {'check': check_drawing(final=True) result or data,
                   'items': list_drawing_items result or data,       (optional; facts need it)
                   'fix_scores': [...], 'image': path, ...}          (optional extras, kept as-is)

Both may raise; the error is recorded against the part and the run moves on. should_stop() is
asked before each part (e.g. SolidWorks memory over 10 GB); when it returns a reason, the remaining
parts are marked skipped with that reason.

Hand the fix loop scoring.fix_loop_view(check) only; the full check (with the hidden track) is
for the runner's record.
"""

import json
import time
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

from .registry import Part
from .scoring import unwrap

RUN_FORMAT = 1


@dataclass
class PartRun:
    part_id: str
    tier: int
    status: str = "skipped"           # ok, build_failed, draw_failed, skipped
    error: str = ""
    seconds: float = 0.0
    check: Optional[Dict] = None
    items: Optional[Dict] = None
    extra: Dict = field(default_factory=dict)


def _failed(result) -> Optional[str]:
    """Error text if a build/draw result says it failed, else None."""
    if result is None or result is False:
        return "returned nothing"
    if isinstance(result, dict) and result.get("success") is False:
        return str(result.get("message") or "failed")
    return None


class Runner:
    def __init__(self, build: Callable[[Part], object], draw: Callable[[Part], Dict],
                 should_stop: Optional[Callable[[], Optional[str]]] = None,
                 on_result: Optional[Callable[[PartRun], None]] = None, clock=time.monotonic):
        self.build, self.draw = build, draw
        self.should_stop, self.on_result, self.clock = should_stop, on_result, clock

    def run_part(self, part: Part) -> PartRun:
        r = PartRun(part_id=part.id, tier=part.tier)
        t0 = self.clock()
        try:
            try:
                err = _failed(self.build(part))
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
                r.extra["traceback"] = traceback.format_exc(limit=5)
            if err:
                r.status, r.error = "build_failed", err
                return r
            try:
                out = self.draw(part)
                err = _failed(out)
            except Exception as e:
                out, err = None, f"{type(e).__name__}: {e}"
                r.extra["traceback"] = traceback.format_exc(limit=5)
            if err:
                r.status, r.error = "draw_failed", err
                return r
            check = unwrap(out.get("check")) if isinstance(out, dict) else None
            if check is None:
                r.status, r.error = "draw_failed", "draw() gave no check_drawing output"
                return r
            r.status, r.check = "ok", check
            r.items = unwrap(out.get("items"))
            r.extra.update({k: v for k, v in out.items() if k not in ("check", "items")})
            return r
        finally:
            r.seconds = round(self.clock() - t0, 2)

    def run(self, parts: Iterable[Part]) -> List[PartRun]:
        runs, stop = [], None
        for part in parts:
            if stop is None and self.should_stop:
                stop = self.should_stop()
            if stop:
                r = PartRun(part_id=part.id, tier=part.tier, status="skipped", error=f"stopped: {stop}")
            else:
                r = self.run_part(part)
            runs.append(r)
            if self.on_result:
                self.on_result(r)
        return runs


# ---------------------------------------------------------------- saving and loading runs
def save_runs(path, runs: List[PartRun], meta: Optional[Dict] = None) -> Path:
    path = Path(path)
    doc = {"format": RUN_FORMAT, "saved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "meta": meta or {}, "runs": [asdict(r) for r in runs]}
    path.write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")
    return path


def load_runs(path) -> Dict:
    """{'meta': {...}, 'runs': {part_id: run dict}}"""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if doc.get("format") != RUN_FORMAT:
        raise ValueError(f"{path}: run format {doc.get('format')} is not {RUN_FORMAT}")
    return {"meta": doc.get("meta", {}), "saved": doc.get("saved"),
            "runs": {r["part_id"]: r for r in doc.get("runs", [])}}
