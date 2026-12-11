"""Markdown report of a benchmark run."""

from typing import Dict, List, Optional

from .rules import HIDDEN_KINDS, HIDDEN_RULES
from .scoring import PartScore, summarize


def _pct(v):
    return "n/a" if v is None else f"{v:.1f}%"


def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def render(scores: List[PartScore], title="Drawing quality benchmark", meta: Optional[Dict] = None,
           show_hidden_detail=True) -> str:
    """show_hidden_detail=False keeps the per-requirement hidden failures out of the report (totals
    only), for a report that may be shown to the fix loop."""
    s = summarize(scores)
    L = [f"# {title}", ""]
    for k, v in (meta or {}).items():
        L.append(f"- {k}: {v}")
    if meta:
        L.append("")
    a = s["all"]
    L += [f"**{_pct(a['overall'])} of requirements met** over {a['scored']} scored part(s) "
          f"(visible {_pct(a['visible'])}, hidden {_pct(a['hidden'])}). "
          f"{a['failed_runs']} part(s) failed to build or draw; {a['parts'] - a['scored']} skipped.", "",
          "Weights: Error 5, Warning 2, Info 0.5. Hidden rules (never shown to the fix loop): "
          + ", ".join(sorted(HIDDEN_RULES)) + " and the final kinds " + ", ".join(sorted(HIDDEN_KINDS)) + ".", ""]

    L += ["## By tier", "", "| Tier | Parts | Scored | Failed runs | Visible | Hidden | Overall |",
          "|---|---|---|---|---|---|---|"]
    for t, b in s["tiers"].items():
        L.append(f"| {t} | {b['parts']} | {b['scored']} | {b['failed_runs']} | {_pct(b['visible'])} | "
                 f"{_pct(b['hidden'])} | {_pct(b['overall'])} |")
    L.append("")

    L += ["## Parts", "", "| Part | Tier | Status | Visible | Hidden | Overall | Checker score | Failed |",
          "|---|---|---|---|---|---|---|---|"]
    for p in scores:
        L.append(f"| {_cell(p.title)} (`{p.part_id}`) | {p.tier} | {p.status.replace('_', ' ')} | "
                 f"{_pct(p.visible.percent)} | {_pct(p.hidden.percent)} | {_pct(p.overall.percent)} | "
                 f"{'' if p.checker_score is None else p.checker_score} | {len(p.failed())} |")
    L.append("")

    if s["failed_rules"]:
        L += ["## Rules most often failed", "", "| Rule | Title | Track | Parts |", "|---|---|---|---|"]
        for e in s["failed_rules"]:
            L.append(f"| {e['rule']} | {_cell(e['title'])} | {e['track']} | {len(e['parts'])} |")
        L.append("")

    L += ["## Failures by part", ""]
    any_fail = False
    for p in scores:
        if p.status == "skipped":
            continue
        fails = p.failed() if show_hidden_detail else p.failed("visible")
        hidden_n = len(p.failed("hidden"))
        if not fails and not p.error and not (hidden_n and not show_hidden_detail):
            continue
        any_fail = True
        L.append(f"### {p.title} (`{p.part_id}`)")
        if p.error:
            L.append(f"- Run: {p.status.replace('_', ' ')}: {_cell(p.error)}")
        elif fails or hidden_n:
            for r in sorted(fails, key=lambda r: (-r.weight, r.rule, r.id)):
                tag = " (hidden)" if r.track == "hidden" else ""
                L.append(f"- {r.rule}{tag} [{r.weight:g}]: {_cell(r.detail or r.title)}")
            if not show_hidden_detail and hidden_n:
                L.append(f"- {hidden_n} hidden requirement(s) failed (details withheld)")
        L.append("")
    if not any_fail:
        L += ["None.", ""]

    nm = [(p, r) for p in scores if p.status == "ok" for r in p.not_measured()]
    if nm:
        L += ["## Not measured", "", "Left out of the percentages because the run had no data for them.", ""]
        for p, r in nm:
            L.append(f"- `{p.part_id}` {r.rule}: {_cell(r.detail)}")
        L.append("")
    skipped = [p for p in scores if p.status == "skipped"]
    if skipped:
        L += ["## Skipped", ""] + [f"- `{p.part_id}`: {_cell(p.error or 'not run')}" for p in skipped] + [""]
    return "\n".join(L).rstrip() + "\n"
