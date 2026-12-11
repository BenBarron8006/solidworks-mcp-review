# Dimension planner (`solidworks_mcp/dimplan.py`) and DM rules (`solidworks_mcp/dimrules.py`)

Both modules are pure Python with no COM imports. They implement the Dec 10 auto-dimensioning
report: the planner decides what a part drawing dimensions (functional datums, one size and one
location per feature, baseline / chain / ordinate per stack, hole tables, the view and row of each
dimension), and partdrawing.py only places what was decided. The DM rules (DM1-DM16, listed in
[DRAWING_RULES.md](DRAWING_RULES.md)) score the dimensioning method of a plan or of a finished
drawing.

## Call interface

```python
from solidworks_mcp import dimplan, dimrules

observed = {                       # whole tool results or just their "data"
    "analyze_part": self.analyze_part(model_path, unit="mm"),
    "list_faces": self.list_faces(limit=2000),
    "recognize_holes": self.recognize_holes(),     # optional; used when analyze_part has no holes
    "get_mass_properties": ...,                    # optional; bounding-box fallback
}
plan = dimplan.plan_dimensions(
    observed,
    spec=None,          # part-spec@1 dict: slots, pockets, chamfers, thread designations, feature ids
    features=None,      # extra features in model mm (pockets from _pd_pockets, slots, notches, ...)
    style="house",  # the house style (docs/HOUSE_STYLE.md); "report_defaults"; or a dict of overrides
    stock=None,         # stock size, e.g. '1/2" x 2" x 4"': stock-size faces get REF dimensions
    datums=None,        # overrides: {"A": "-z", "B": "-y", "C": "-x"} or {"B": {"axis": "x", "level_mm": 12}}
    density=None,       # sparse | normal | full
    unit=None,          # mm | inch for the drawing text (default: the part's unit)
)
print(dimplan.plan_to_markdown(plan))   # short listing to show the user
```

`features` entries: `{"id", "type": pocket|slot|notch|boss|groove, "center": [x, y, z],
"axis": "+z" (open side), "size": {"x": 20, "y": 12}, "depth": 4, "corner_radius": 3,
"width": 8, "length_axis": "x"}` (the last two for slots).

The plan (`schema: solidworks-mcp/dim-plan@1`):

| Key | What |
|---|---|
| `part_class` | `turned`, `plate` (thickness under 20 % of the smaller side) or `prismatic` |
| `datums` | A, B, C: `{axis, kind: face|axis, side: "-z", level_mm, area_mm2, source}` |
| `origin_mm` | datum level per model axis (hole-table origin, ordinate zero) |
| `views` | each with `position` (center / above / below / right: where it goes on the sheet); `main` (looks along datum A's normal; turned: profile with the axis horizontal), and when used `above` (looks along main's vertical axis) and `right` (looks along main's horizontal axis). Each has `looks_along`, `sw_view`, `h`, `v` (the model axes shown horizontal / vertical). `CreateUnfoldedViewAt3` above / right of the main view gives exactly these in either projection. |
| `dimensions` | linear, ordinate, diameter and angle dimensions (fields below) |
| `callouts` | hole callouts (Y14.5 symbols), pocket depth, chamfers, radius callouts (`4X R5`, `2X R` for full-R slot ends) with `view`, `at_mm` (model point to attach the leader), `leader_angle_deg` 45 |
| `hole_tables` | `{view, face_axis, origin_mm, columns, rows: [{tag, feature, x, y, size}]}` |
| `notes` | general notes such as `ALL FILLETS AND ROUNDS R3` |
| `title_block` | house-style title-block conventions (units note, tolerance block, stock size, required fields); see HOUSE_STYLE.md |
| `questions` | datum choices within 10 %: ask the user once, then re-plan with `datums=` |
| `warnings` | angled holes, guessed slot directions, omitted chain links |
| `model` | what the DM rules need about the part (levels, features, envelope) |
| `self_check` | `dimrules.check_plan(plan)`: should be empty |

Dimension fields: `id`, `kind` (linear | ordinate | diameter | angle), `purpose` (overall | size |
location | pitch), `feature`, `axis` (model axis measured), `from_mm` / `to_mm` (model levels along
that axis), `from` / `to` (what each end is: "datum C", "P1 wall", "H1 centre"), `value_mm`,
`text` (formatted, `(40)` for REF, `3X 50` for pitch), `reference`, `scheme` (baseline | chain |
direct | ordinate), `count` and `levels` (nX pitch), `ordinate_base` (the 0), `own_size` (a slot's
length / width), `view`, `orientation` (horizontal | vertical on the sheet), `side` (top | bottom |
left | right of the view), `row`, `offset_mm` (sheet mm from the part outline: first_row_mm + row
x row_gap_mm), `stack`, `text_angle_deg` (always 0), `at_mm` (diameter / angle anchor),
`arc_sweep_deg`.

## Checking a finished drawing

```python
res = dimrules.check_dimensions(records, plan["model"], views=[...], hole_tables=[...],
                                style=plan["style"], final=False, with_drawcheck=True)
score = dimrules.score(check_drawing_score, res)       # minus 5 / 2 / 0.5 per error / warning / info
fix_view = dimrules.fix_loop_view(res)                 # without DM16, for fix_drawing
```

`records` have the dimension fields above. From a SolidWorks display dimension a SolidWorks PC needs:
the model axis and the two model levels at its ends (from the attached entities, or by mapping the
extension-line points back through the view transform), `view` (role or name, with `views`
giving `looks_along`), `side` and `offset_mm` (distance of the dimension line from the view
outline in sheet mm), `reference` (`ShowParenthesis`), `text_angle_deg`, `ends_hidden` (attached
to a hidden edge) and, for radius / diameter dimensions, the sweep of the arc. `with_drawcheck=True`
skips DM1 and same-view repeats, which drawcheck's `closed_chain` and `duplicate` already report.

## What the live SolidWorks side wires and tests live

1. In `create_detailed_drawing`, after recognition, build `observed` and call `plan_dimensions`
   (add `features=` from `_pd_pockets`; pass the part spec when one exists). Show
   `plan_to_markdown(plan)`; if `plan["questions"]` is not empty, ask the user once and save the
   answer as `datums=`.
2. Map plan views to real views: main = the view whose direction is `views[0]["looks_along"]`
   (turned: rotate so `h` is horizontal, as today); `above` / `right` via `CreateUnfoldedViewAt3`.
3. Replace the `plan_dims` / `_pd_rows` choice with the plan: for each dimension select the two
   model entities at `from_mm` / `to_mm` along `axis` in its `view` (visible edges or centre
   marks), add it with `AddHorizontalDimension2` / `AddVerticalDimension2` (ordinate:
   `AddOrdinateDimension2`), place it `offset_mm` outside the outline on `side`, set
   `ShowParenthesis` for `reference`, text horizontal. nX pitch: one dimension between the first
   two levels with the `3X ` prefix.
4. Callouts: Hole Wizard holes keep SolidWorks' own callout; other holes use the plan text with
   `Ø` -> `<MOD-DIAM>`, `⌴` -> `<HOLE-SPOT>`, `↧` -> `<HOLE-DEPTH>`, `\n` -> a new line. Check that
   these tokens render in SolidWorks 2026.
5. Hole tables: `InsertHoleTable2` with the origin at `origin_mm` and the plan's holes; check that
   its tags match the plan's A1, B1 order or accept SolidWorks' own.
6. Then `AlignDimensions` (auto arrange) and `fix_drawing`, then compare the DM rules and
   `check_drawing` score against today's output on the benchmark parts.
7. Build `records` from a finished drawing (step above) and run `check_dimensions` inside
   `check_drawing(final=True)`; add the DM kinds to benchmark/rules.py if they should be scored
   there.
8. Live checks that need SolidWorks: real `analyze_part` output includes partial arcs (slot ends,
   pocket corners, concave fillets) as holes; the planner drops them when `list_faces` shows the
   hole faces cover under 90 % of a cylinder, or when the spec / `features` name the slot or
   pocket. Confirm on the NIST and benchmark parts that no real hole is dropped and no arc is kept.

## Limits

- Without a spec or `features`, pockets are not recognised: a pocket floor shows as a step face
  (dimensioned in a side view, where it is hidden: pass `features=` from `_pd_pockets`).
- Symmetric parts are still dimensioned from a corner, not from a centre plane.
- Holes not along x, y or z get a warning and a callout only (no auxiliary view yet).
- Dowel-pair datums (B and C from two holes) need `datums=` until fit classes are readable.
- `house` is now the house style learned from the maintainer's drawings (docs/HOUSE_STYLE.md,
  `solidworks_mcp/drawstyle.py`); `report_defaults` keeps the report's placeholder profile.
