"""
Part registry: one JSON file per benchmark part under benchmark/parts/tier<N>/.

Each file holds
  id, tier, title, description   who the part is and the request in plain words
  spec                           what to build, as a part spec (solidworks-mcp/part-spec@1,
                                 docs/SPEC_SCHEMA.md); the answer key for the model
  build                          origin / datum convention, and extra_features: the body shape and
                                 any feature the spec schema cannot express yet (keyway, groove,
                                 rib, sheet metal, angled cut)
  expected                       facts the finished drawing must show (dimensions, notes, views,
                                 hole counts) and rules that do not apply to the part

build(part) can hand part.spec straight to solidworks_mcp.spec (validate_spec / compare) and
build the rest from part.build. Validation here only checks what the benchmark itself relies on.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .rules import CATALOG

PARTS_DIR = Path(__file__).resolve().parent / "parts"

SPEC_SCHEMA = "solidworks-mcp/part-spec@1"
SPEC_FEATURE_TYPES = ("hole", "slot", "pocket", "step", "chamfer", "fillet", "thread")
UNITS = {"mm", "inch"}
DIM_KINDS = {"linear", "diameter", "radius", "angle", "chamfer", "thread"}
DIM_ROLES = {"size", "location"}
VIEW_TYPES = {"front", "top", "right", "left", "bottom", "back", "iso", "section", "auxiliary", "detail",
              "flat_pattern"}


class PartError(ValueError):
    pass


@dataclass
class Part:
    id: str
    tier: int
    title: str
    description: str
    spec: Dict
    expected: Dict
    build: Dict = field(default_factory=dict)
    path: Optional[Path] = None
    raw: Dict = field(default_factory=dict, repr=False)

    @property
    def units(self) -> str:
        return self.spec.get("units", "mm")

    @property
    def not_applicable(self) -> List[str]:
        """Rules that cannot apply to this part: the file's list plus the other unit system's format rule."""
        na = list(self.expected.get("not_applicable", []))
        na.append("D11" if self.units == "mm" else "D10")
        return sorted(set(na))

    def feature(self, fid: str) -> Optional[Dict]:
        """A spec feature or a build.extra_features entry by id."""
        feats = self.spec.get("features", []) + self.build.get("extra_features", [])
        return next((f for f in feats if f.get("id") == fid), None)

    def to_dict(self) -> Dict:
        return dict(self.raw)


def _need(cond, path, msg):
    if not cond:
        raise PartError(f"{path}: {msg}")


def validate(data: Dict, where="part") -> None:
    """Raise PartError if the part file is missing something the benchmark relies on. The spec block
    is only checked for what the benchmark reads; solidworks_mcp.spec.validate_spec is the full check
    (tests/offline/test_benchmark.py runs it when that module is present)."""
    for k in ("id", "tier", "title", "spec", "expected"):
        _need(k in data, where, f"missing '{k}'")
    _need(isinstance(data["tier"], int) and data["tier"] >= 1, where, "tier must be an integer >= 1")
    spec, exp, build = data["spec"], data["expected"], data.get("build", {})
    _need(spec.get("schema", SPEC_SCHEMA) == SPEC_SCHEMA, where, f"spec.schema must be {SPEC_SCHEMA}")
    _need(spec.get("units") in UNITS, where, f"spec.units must be one of {sorted(UNITS)}")
    _need(bool(spec.get("material")), where, "spec.material is required (S9)")
    size = (spec.get("envelope") or {}).get("size")
    _need(isinstance(size, list) and len(size) == 3 and all(isinstance(v, (int, float)) and v > 0 for v in size),
          where, "spec.envelope.size needs three positive numbers")
    feats = list(spec.get("features", []))
    for f in feats:
        _need(f.get("type") in SPEC_FEATURE_TYPES, where,
              f"spec feature {f.get('id')} type {f.get('type')!r}: use one of {SPEC_FEATURE_TYPES}, or put it "
              "in build.extra_features")
    extra = list(build.get("extra_features", []))
    ids = [f.get("id") for f in feats + extra]
    _need(all(ids), where, "every feature needs an id")
    _need(len(ids) == len(set(ids)), where, f"duplicate feature ids: {sorted({i for i in ids if ids.count(i) > 1})}")
    for f in extra:
        _need(f.get("type"), where, f"extra feature {f.get('id')} has no type")
    ids = set(ids)

    dims = exp.get("dimensions", [])
    _need(dims or exp.get("requirements"), where, "expected.dimensions and expected.requirements are both empty")
    if exp.get("requirements"):
        from .identity import validate_key
        errs = validate_key(exp, ids, where)
        _need(not errs, where, "; ".join(errs))
    dids = [d.get("id") for d in dims]
    _need(all(dids) and len(dids) == len(set(dids)), where, "expected dimension ids must be present and unique")
    for d in dims:
        w = f"{where}: dimension {d.get('id')}"
        _need(isinstance(d.get("value"), (int, float)) and d["value"] > 0, w, "value must be a positive number")
        _need(d.get("kind", "linear") in DIM_KINDS, w, f"kind must be one of {sorted(DIM_KINDS)}")
        _need(d.get("role", "size") in DIM_ROLES, w, f"role must be one of {sorted(DIM_ROLES)}")
        _need(d.get("feature") in ids, w, f"feature '{d.get('feature')}' is not in spec.features")
        c = d.get("count", 1)
        _need(isinstance(c, int) and c >= 1, w, "count must be an integer >= 1")
        for a in d.get("alt_values", []):
            _need(isinstance(a, (int, float)) and a > 0, w, "alt_values must be positive numbers")
    cids = [c.get("id") for c in exp.get("callouts", [])]
    _need(all(cids) and len(cids) == len(set(cids)), where, "callout ids must be present and unique")
    for c in exp.get("callouts", []):
        _need(c.get("rule") in CATALOG, where, f"callout {c.get('id')} rule {c.get('rule')!r} not in the catalog")
        _need(c.get("feature") in ids, where, f"callout {c.get('id')} feature '{c.get('feature')}' not in spec")
        try:
            re.compile(c.get("regex") or "")
        except re.error as e:
            raise PartError(f"{where}: callout {c.get('id')} regex: {e}") from e
        _need(c.get("regex"), where, f"callout {c.get('id')} has no regex")
    for n in exp.get("notes", []):
        _need(isinstance(n, dict) and n.get("text") and n.get("rule") in CATALOG, where,
              f"note {n!r} needs text and a catalog rule")
    views = exp.get("views", {})
    for v in views.get("required", []):
        _need(v.get("type") in VIEW_TYPES, where, f"view type {v.get('type')!r} not in {sorted(VIEW_TYPES)}")
        _need(v.get("rule", "V3") in CATALOG, where, f"view rule {v.get('rule')!r} not in the catalog")
    for r in exp.get("not_applicable", []):
        _need(r in CATALOG, where, f"not_applicable rule {r!r} not in the catalog")
    hc = exp.get("hole_count")
    _need(hc is None or (isinstance(hc, int) and hc >= 0), where, "hole_count must be a non-negative integer")


def load_part(path) -> Part:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PartError(f"{path}: not valid JSON ({e})") from e
    validate(data, str(path))
    return Part(id=data["id"], tier=data["tier"], title=data["title"], description=data.get("description", ""),
                spec=data["spec"], expected=data["expected"], build=data.get("build", {}), path=path, raw=data)


def load_registry(root=PARTS_DIR, tiers=None, ids=None) -> List[Part]:
    """All parts under root (sorted by tier, then id). tiers / ids narrow the set."""
    parts = [load_part(p) for p in sorted(Path(root).rglob("*.json"))]
    seen = {}
    for p in parts:
        if p.id in seen:
            raise PartError(f"part id {p.id} is used by both {seen[p.id]} and {p.path}")
        seen[p.id] = p.path
    if tiers is not None:
        parts = [p for p in parts if p.tier in set(tiers)]
    if ids is not None:
        want = set(ids)
        missing = want - {p.id for p in parts}
        if missing:
            raise PartError(f"unknown part id(s): {sorted(missing)}")
        parts = [p for p in parts if p.id in want]
    return sorted(parts, key=lambda p: (p.tier, p.id))
