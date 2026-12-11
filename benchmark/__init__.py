"""
Drawing quality benchmark (no SolidWorks or COM imports).

  registry   one JSON per part: spec, expected drawing facts, tier
  runner     Runner(build, draw).run(parts): build/draw are supplied by the caller
  scoring    requirements met in percent, visible and hidden tracks; fix_loop_view()
  report     markdown report

    from benchmark import load_registry, Runner, score_all, render
    parts = load_registry(tiers=[1])
    runs = Runner(build, draw).run(parts)
    print(render(score_all(parts, runs)))

See benchmark/README.md.
"""

from .registry import Part, PartError, load_part, load_registry, validate
from .report import render
from .rules import CATALOG, CHECK_KINDS, HIDDEN_KINDS, HIDDEN_RULES
from .runner import PartRun, Runner, load_runs, save_runs
from .scoring import PartScore, Requirement, fix_loop_view, score_part, summarize


def score_all(parts, runs):
    """runs: a list of PartRun / run dicts, or {part_id: run dict} (load_runs()['runs']). Parts with
    no run are reported as skipped."""
    from dataclasses import asdict
    if isinstance(runs, dict):
        by_id = runs
    else:
        by_id = {(r.part_id if isinstance(r, PartRun) else r["part_id"]): r for r in runs}
    out = []
    for p in parts:
        r = by_id.get(p.id)
        out.append(score_part(p, asdict(r) if isinstance(r, PartRun) else r))
    return out


__all__ = ["Part", "PartError", "load_part", "load_registry", "validate", "render", "CATALOG", "CHECK_KINDS",
           "HIDDEN_KINDS", "HIDDEN_RULES", "PartRun", "Runner", "load_runs", "save_runs", "PartScore",
           "Requirement", "fix_loop_view", "score_part", "summarize", "score_all"]
