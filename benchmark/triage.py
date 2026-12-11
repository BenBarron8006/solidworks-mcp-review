"""
Triage: turn a scored drawing into an ordered list of findings, and say what kind of repair each
one calls for, before anyone touches the model.

Order matters. A view that references the wrong configuration makes every downstream number look
wrong; repairing geometry to match it would damage a correct model. So:

  1. checker results that are missing, malformed, not final, or partly skipped (nothing below is
     fully trustworthy until the check is re-run);
  2. configuration mismatches (fix the view's configuration, then re-check; geometry repairs are
     withheld while one is open);
  3. everything else, each with a repair class from resolve():

     spec    model   drawing   ->
     Ø6      Ø6      Ø8           annotation_repair   (the drawing misreports a correct model)
     Ø6      Ø8      Ø8           model_defect        (the drawing faithfully shows a wrong model)
     Ø6      Ø8      Ø6           model_defect + annotation_repair (shows the spec, not the model)
     ambiguous / missing spec     design_decision     (ask; do not guess)

Pure Python. Proposals are text for a person or Claude to act on; nothing here edits a document.
"""

from typing import Dict, List, Optional

from .scoring import FAILED, NOT_MEASURED, PartScore

CONSISTENT = "consistent"
ANNOTATION_REPAIR = "annotation_repair"
MODEL_DEFECT = "model_defect"
MODEL_AND_ANNOTATION = "model_defect_and_annotation_repair"
DESIGN_DECISION = "design_decision"


def resolve(spec: Optional[float], model: Optional[float], drawing: Optional[float], tol: float = 1e-6,
            ambiguous: bool = False) -> str:
    """Repair class from the approved spec, the selected model configuration and the drawing."""
    if ambiguous or spec is None:
        return DESIGN_DECISION
    if model is None or drawing is None:
        return DESIGN_DECISION if model is None and drawing is None else (
            MODEL_DEFECT if model is not None and abs(model - spec) > tol else ANNOTATION_REPAIR)
    model_ok, drawing_matches_model = abs(model - spec) <= tol, abs(drawing - model) <= tol
    if model_ok and drawing_matches_model:
        return CONSISTENT
    if model_ok:
        return ANNOTATION_REPAIR
    if drawing_matches_model:
        return MODEL_DEFECT
    return MODEL_AND_ANNOTATION


def diagnose(ps: PartScore) -> List[Dict]:
    """Ordered findings for one scored part: [{'order', 'kind', 'requirement', 'detail', 'action'}]."""
    out = []

    def add(kind, req, detail, action, **extra):
        out.append({"order": len(out) + 1, "kind": kind, "requirement": req, "detail": detail,
                    "action": action, **extra})

    if ps.checker_state and ps.checker_state != "final":
        add("checker_" + ps.checker_state, None,
            f"check_drawing result is {ps.checker_state.replace('_', ' ')}: requirements that depend on it are "
            f"not measured", "re-run check_drawing(final=True) and score again")

    failed = [r for r in ps.requirements if r.status == FAILED]
    config = [r for r in failed if r.source == "identity" and r.evidence.get("referenced")]
    for r in config:
        ev = r.evidence
        add("configuration_mismatch", r.id, r.detail,
            f"set view {ev.get('view')} to configuration '{ev.get('expected')}' and re-check; no geometry repair "
            f"until then")
    rest = [r for r in failed if r not in config]
    for r in rest:
        ev = r.evidence
        if config:
            add("blocked_by_configuration", r.id, r.detail, "none until the configuration is fixed")
        elif "model" in ev and "shown" in ev:          # a count: drawing vs model vs spec
            cls = resolve(ev.get("expected"), ev.get("model"), ev.get("shown"))
            add(cls, r.id, r.detail, {
                MODEL_DEFECT: "the model differs from the spec: fix the model (with approval), then the drawing",
                ANNOTATION_REPAIR: "correct the callout to match the model",
                MODEL_AND_ANNOTATION: "the callout shows the spec but the model differs: fix the model "
                                      "(with approval); do not edit the callout to hide it",
            }.get(cls, "ask which value is intended"))
        elif ev.get("attached") or ev.get("measured_from"):
            add(ANNOTATION_REPAIR, r.id, r.detail, "re-attach the annotation to the intended feature / datum")
        elif ev.get("expected_text"):
            add(ANNOTATION_REPAIR, r.id, r.detail, f"display {ev['expected_text']} (units or conversion)")
        else:
            add("missing_or_wrong", r.id, r.detail, "add or correct the annotation; compare with the model first")
    for r in ps.requirements:
        if r.status == NOT_MEASURED and r.source == "identity":
            add("unmeasured", r.id, r.detail, "capture the missing evidence (attachment, configuration, count)")
    return out
