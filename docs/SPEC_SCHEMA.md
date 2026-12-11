# Part spec schema (`solidworks-mcp/part-spec@1`)

A part spec is a JSON file that says what a finished part must be: units, material, overall size
and a list of features, each with an `id` and a tolerance. `solidworks_mcp/spec.py` reads it
(no SolidWorks needed):

| Function | What it does |
|---|---|
| `validate_spec(spec)` | Errors, warnings and a normalized copy with every default filled in. |
| `observations_needed(spec)` | Which read-only tools to run before `compare`. |
| `compare(spec, observed)` | Each requirement met / missed / unverified, a percent score, per-feature diffs. |
| `diff_state(before, after)` | What a modeling call changed, from two observed snapshots. |
| `parse_thread(designation)` | `"M6x1"`, `"1/4-20 UNC"`, `"#10-32"` to major diameter and pitch (mm). |

`SPEC_JSON_SCHEMA` in the same module is the formal JSON Schema (draft 2020-12). It checks shape
only; `validate_spec` also checks the cross-field rules below (unique ids, `on` references, 2D
positions need an axis, counterbore bigger than the hole, and so on). Examples that validate are in
[`docs/spec_examples/`](spec_examples/).

## Top level

```json
{
  "schema": "solidworks-mcp/part-spec@1",
  "name": "bracket-01",
  "description": "free text",
  "units": "mm",
  "datum": "origin",
  "tolerance": {"linear": 0.1, "position": 0.2, "angular": 0.5},
  "material": "6061-T6 (SS)",
  "envelope": {"size": [100, 60, 12], "tol": 0.1},
  "mass": {"value_g": 190, "tol_pct": 3},
  "volume": {"value": 70000, "tol_pct": 2},
  "strict": false,
  "features": [ ... ]
}
```

| Key | Required | Meaning |
|---|---|---|
| `schema` | no (recommended) | Always `solidworks-mcp/part-spec@1`. |
| `name` | yes | Short name of the part. |
| `units` | yes | `mm` or `inch`. Every length in the spec is in these units; `volume` in units³. |
| `datum` | no | Where `positions` are measured from: `origin` (model origin, default), `bbox_min` (min corner of the part's bounding box) or `bbox_center`. |
| `tolerance` | no | Defaults for features that give none. `linear` defaults to 0.1 mm or 0.005 in. `position` is a **diameter** zone (ASME Y14.5 style) and defaults to 2 × `linear`. `angular` is in degrees, default 0.5. |
| `material` | no | A string, or `{"name": "...", "aliases": ["..."]}`. Matched case- and punctuation-insensitively against the SolidWorks material name; either may contain the other. |
| `envelope` | no (recommended) | `size: [x, y, z]` of the bounding box in model axes, `tol`, `any_orientation` (compare sorted sizes, default false), and `outer_diameter` for turned parts. |
| `mass` | no | `value_g` and `tol_pct` (default 5). Needs a material. |
| `volume` | no | `value` in units³ and `tol_pct` (default 2). |
| `strict` | no | When true, holes in the model that no feature accounts for are a missed requirement. Default false (they are only listed). |
| `features` | yes | List of features, may be empty. |

## Tolerances

Every feature may carry:

- `tol`: a number for ± that value, or `{"plus": 0.05, "minus": 0.0}`. Applies to every length of
  the feature (diameter, depth, width, length, radius, size). Falls back to `tolerance.linear`.
- `position_tol`: diameter of the position zone for `positions`. Falls back to `tolerance.position`.
  A position is met when 2 × (distance from the spec point to the observed axis or centre) ≤ `position_tol`.

## Common feature keys

| Key | Meaning |
|---|---|
| `id` | Required, unique, letters/digits/`_.-` (e.g. `H1`, `slot-a`). Requirement ids are `<id>.<check>`. |
| `type` | `hole`, `slot`, `pocket`, `step`, `chamfer`, `fillet` or `thread`. |
| `count` | Number of instances (default 1, or the number of `positions`). |
| `positions` | List of points, one per instance. `[x, y, z]` in model coordinates from the `datum`, or `[a, b]` in the plane normal to `axis`: axis `z` → `[x, y]`, `y` → `[x, z]`, `x` → `[y, z]`. 2D positions need a principal `axis`. |
| `axis` | `x`, `y`, `z`, `+x` … `-z`, or a vector `[vx, vy, vz]`. For holes, slots, steps and threads only the line matters (sign ignored). For pockets the sign is the open side. |
| `tol`, `position_tol` | See above. |
| `note` | Free text, ignored by the checker. |

## Feature types

### `hole`
| Key | Required | Meaning |
|---|---|---|
| `diameter` | yes | Drilled diameter. For a tapped hole this is the tap-drill or minor diameter; add a `thread` feature with `on` pointing at the hole. |
| `depth` | yes | Number (full-diameter depth) or `"thru"`. |
| `cbore` | no | `{"diameter": 11, "depth": 6.4}` counterbore. |
| `csink` | no | `{"diameter": 12, "angle": 90}`. Reported unverified (cones are not read yet). |
| `bolt_circle` | no | `{"diameter": 80}`; checked from the matched hole centres (needs 3+ holes). |

Checks: `diameter`, `count`, `depth`, `position[i]`, `cbore.diameter`, `cbore.depth`, `bolt_circle`.

### `slot`
Straight slot with full round ends. `width`, `length` (end to end, overall), `depth` (number or
`"thru"`) required; `axis` is the cutting direction. Checked from the two end arcs: same diameter as
the width, centres `length - width` apart. `positions` are slot midpoints.
Checks: `width`, `length`, `count`, `depth`, `position[i]`.

### `pocket`
Rectangular pocket. `length`, `width`, `depth` (number or `"thru"`) required; `corner_radius`
(default 0), `axis` = open side (default `+z`), optional `top` = level of the face it is cut from
along `axis` (default: the bounding-box face on that side). `positions` are pocket centres.
Checks: `depth` and `floor_area` (from the floor face), `corner_radius`, `length` and `width`
(from the four corner arcs, so only when `corner_radius` > 0), `count`, `position[i]`.
Length and width are compared as a pair (longer to longer).

### `step`
A turned diameter (shoulder, boss, pin). `diameter` and `length` (axial length of that diameter)
required; `axis` recommended. Checks: `diameter`, `length`, `count`.

### `chamfer`
`size` required (leg length), `angle` (default 45), `count` (edges). SolidWorks does not report
chamfer size through the read-only tools, so the checks are `present` (a Chamfer feature in the
tree) and `size` (unverified, with a note). A chamfer drawn in a revolve sketch shows as cone faces;
that is reported as unverified, not missed.

### `fillet`
`radius` required, `count` = number of filleted edges (default 1). Checks: `radius` and `count` from
cylindrical faces of that radius (at least `count` of them), plus a note when the tree has no Fillet
feature (sketch fillets are fine).

### `thread`
| Key | Required | Meaning |
|---|---|---|
| `designation` | yes | `M6x1`, `M8` (coarse pitch assumed), `1/4-20 UNC`, `#10-32 UNF`, `3/8-24`. Numbered sizes need the `#`. |
| `depth` | yes | Thread length, number or `"thru"`. |
| `internal` | no | Default true (tapped hole). False for an external thread on a `step`. |
| `on` | no | Id of the `hole` (internal) or `step` (external) it is cut in; `count` then defaults to that feature's count. Without it, holes of a fitting diameter are matched by `count` / `positions` (they may also belong to a plain `hole` feature). |
| `class` | no | Informational, e.g. `6H`, `2B`. |

Checks: `present` (a thread or cosmetic-thread feature in the tree; a Hole Wizard feature alone is
unverified because its tapped type is not readable), `diameter_fit` (internal: hole diameter between
D − 1.25P and D − 0.75P, i.e. tap drill to minor diameter; external: D − 0.25P to D), `count`,
`position[i]`, `depth` (unverified: thread length is not readable).

## Observed data

`compare` and `diff_state` take a dict keyed by tool name. Each value is the tool's whole result
(`{"success": ..., "data": {...}}`) or just its `data`:

```json
{
  "analyze_part": {...},        "recognize_holes": {...},
  "list_features": {...},       "get_mass_properties": {...},
  "list_faces": {...},          "import_step": {...}
}
```

| Source | Used for |
|---|---|
| `analyze_part` | Envelope, bbox (datum), outer diameter, holes with thru / counterbore / bolt circle (preferred). Values are in its `unit`. |
| `recognize_holes` | Holes, slot end arcs, pocket corner arcs (mm). Used for holes when `analyze_part` is absent. |
| `list_faces` | Pocket floors, step cylinders, fillet faces (mm). |
| `list_features` | Chamfer / fillet / thread feature presence; feature diffs. |
| `get_mass_properties` | Material, mass, volume, bounding box. |
| `import_step` | Envelope and holes for imported (featureless) parts. |

A check with no data to decide it is `unverified`, never `missed`. `missing_observations` in the
result lists the tools that would decide them.

## Score

`score_pct = 100 × met / (met + missed)` (unverified left out); `coverage_pct = 100 × (met + missed) / total`.
`passed` is true when nothing is missed; `complete` when nothing is missed or unverified.

## Result of `compare`

```json
{
  "valid": true, "score_pct": 91.7, "coverage_pct": 85.7, "passed": false, "complete": false,
  "met": 11, "missed": 1, "unverified": 2, "total": 14,
  "requirements": [
    {"id": "H1.diameter", "feature": "H1", "check": "diameter", "status": "met",
     "expected": 6.6, "observed": 6.6, "deviation": 0.0, "tol": [-0.1, 0.1], "source": "analyze_part"}
  ],
  "features": {"H1": {"status": "met", "met": 4, "missed": 0, "unverified": 0, "diffs": []}},
  "unexpected_holes": [], "missing_observations": ["list_faces"], "errors": [], "warnings": []
}
```

Feature status: `met` (all met), `partial` (some met, some missed), `missed` (none met),
`unverified` (nothing decided). `diffs` holds the missed and unverified requirements.

## Result of `diff_state`

`changed`, `summary` (one line per change), `features.added/removed` (name and type),
`envelope` (before, after, delta), `volume`, `mass_g`, `holes.added/removed`, `faces` (count by
kind) and `material`.
