# House drawing style (`solidworks_mcp/drawstyle.py`)

The dimension planner's default style profile (`house`) now comes from the maintainer's own finished part
drawings instead of the report's placeholder defaults. Three sample drawings were studied on
Dec 10, 2026: two small machined plates he drew himself and one larger plate whose title block names
another drafter, so habits seen only on that one were not adopted. The drawings themselves are not
in the repository and no names, part numbers or title-block text from them are recorded here;
only the style is.

Rule of the profile: a habit that agrees with ASME Y14.5-2018 / Y14.1 (and the related Y14.2,
Y14.3, Y14.6, Y14.35) is adopted as seen. Where a habit conflicts, ASME is followed and the table
says why. The same list is `drawstyle.HABITS`; `tests/offline/test_drawstyle.py` checks that every
habit has a verdict, a reason and an existing style key.

## In one paragraph

Inch drawings, two views (plan view of the largest face, thin edge view below it, third-angle),
horizontal text everywhere. Decimal places carry the tolerance: X.XX for overall and general sizes,
X.XXX for hole sizes, hole locations and hole spacing. Faces left at stock size get a reference
dimension in parentheses and the stock size goes in the title block. Features are located from the
mounting face; two holes are dimensioned edge-to-first-hole, then hole-to-hole. Dimensions sit
outside the view, shortest nearest, overall outermost, horizontal ones below the view and
vertical ones on the right, rows 10 mm out and 9 mm apart. Tapped holes read
`2X 1/4-20 UNC-2B ↧ .50 MIN` (no tap drill line), through holes `Ø.080 THRU`.

## Habit by habit

| Habit | Seen on the drawings | ASME | Why | Style key |
|---|---|---|---|---|
| views | Two orthographic views for simple parts: the plan view of the largest face, with the thin edge view directly below it (third-angle, projection symbol in the title block). No isometric, no hidden lines. | Agrees: adopted | Y14.3 asks for the fewest views that show the part fully; hidden lines may be left out when they add nothing. | `edge_view_position` |
| text | All dimension and note text horizontal (unidirectional), vertical dimensions too. | Agrees: adopted | Unidirectional is the Y14.5 preferred reading direction. | `text` |
| units | Inch drawings, stated in the title block; no leading zero (.375, .250). | Agrees: adopted | Y14.5 inch values have no zero before the decimal point. | `unit` |
| decimals | Decimal places carry the tolerance: 2 places for overall and general sizes (3.00, 2.25), 3 places for hole sizes, hole locations and hole spacing (.375, 1.220, 1.500), with an X.X / X.XX / X.XXX / angle tolerance block. | Agrees: adopted | Y14.5 inch practice: the number of places selects the general tolerance. | `inch_decimals` |
| stock_ref | Faces left at stock size are given as reference dimensions in parentheses ((2.00), (.50), (.75)), with the stock size written in the title block; only cut faces get toleranced dimensions. | Agrees with a condition: adopted | A reference dimension controls nothing, so it is only acceptable when the stock size (and with it the mill tolerance) is stated in the title block; the planner keeps the REF only when nothing else is located from that face. | `stock_ref` |
| datums | Features located from the face the part mounts on (bearing height from the base, hole from the bottom face), not from an arbitrary corner. No datum feature symbols or GD&T. | Agrees: adopted | Y14.5 wants features located from functional surfaces; GD&T is optional on simple plus/minus drawings. | - |
| hole_pairs | Two holes: edge to the first hole, then hole to hole (.250 then 1.500). | Agrees: adopted | Hole-to-hole spacing is the functional dimension of a pair; it does not close a chain. | - |
| placement | Dimensions outside the outline, shortest nearest the part, overall dimension outermost; horizontal dimensions below the view, vertical ones mostly on the right. | Agrees: adopted | Y14.5 places dimensions outside the view, smaller inside larger so extension lines do not cross dimension lines. | `sides` |
| spacing | Dimension rows roughly 7-10 mm from the part and about 9 mm apart (measured on the prints). | Conflicts: ASME followed | The 9 mm row gap is kept, but the first row stays at 10 mm: Y14.2 recommends at least 10 mm (.38 in) from the outline, and two of the measured first rows were closer. | `first_row_mm` |
| count_prefix | Repeated features as 2X / 4X with a space before the value. | Agrees: adopted | Same as the Y14.5 'nX' form. | - |
| leaders | Hole callouts on straight inclined leaders with a short horizontal shoulder, arrow on the hole edge, text horizontal. | Agrees: adopted | Y14.2 / Y14.5 leader form. | `leader_angle_deg` |
| thru_all | Through holes called out as THRU ALL (the SolidWorks Hole Wizard wording). | Conflicts: ASME followed | Y14.5 uses the single word THRU; THRU ALL is SolidWorks wording, not a standard term. | `thru_text` |
| thread_class | Tapped holes called out as 1/4-20 UNC with no thread class. | Conflicts: ASME followed | Y14.6 / B1.1 thread designations include the class (1/4-20 UNC-2B); without it the gauge and fit are undefined, so the planner adds it (2B assumed when unknown, with a warning). | `thread_class` |
| tap_drill | Tapped holes give thread and minimum depth only (↧ .50 MIN); no tap drill line. | Agrees: adopted | Y14.6 lets the tap drill be left to the shop; the MIN single limit on depth is a Y14.5 form. | `tap_drill_line` |
| depth_zero | Thread depth written once as 0.50 MIN and once as .5 MIN. | Conflicts: ASME followed | Y14.5 inch values drop the leading zero; the planner always writes .50 (2 places, as the X.XX tolerance applies). | `inch_decimals` |
| fit_tolerance | Press-fit bore with a deviation tolerance: Ø1.125 -.0003/-.0012. | Conflicts: ASME followed | Y14.5 inch plus/minus tolerances have the same number of places as the value, so it must read Ø1.1250 -.0003/-.0012 (fmt_tolerance does this). | - |
| fit_note | Purchased part that fits the bore named in a leader note (bearing and fit). | Agrees: adopted | A local note on a leader is the Y14.5 way to state such a requirement. | - |
| center_marks | Center marks on every hole and center lines through the bore. | Agrees: adopted | Y14.2 asks for center lines / marks on holes and cylinders. | `center_marks` |
| title_scale | Title block has no SCALE field. | Conflicts: ASME followed | Y14.1 lists the scale as a required title-block entry. | - |
| title_dates | Dates written M/D/YYYY. | Conflicts: ASME followed | Y14.1 / Y14.100 use the numeric YYYY-MM-DD form. | - |
| title_tol_wording | Tolerance block headed TOLERANCES UNLESS NOTED. | Conflicts: ASME followed | The Y14.1 wording is UNLESS OTHERWISE SPECIFIED. | - |
| revision | Revision table top right with INITIAL RELEASE; one drawing left the REV cell blank. | Conflicts: ASME followed | Y14.35: the first release still carries a revision letter (A, or '-'), and the title-block REV must match the table. | - |
| title_material | Material and stock size in the title block, units stated (UNITS: INCHES). | Agrees: adopted | Y14.1 title-block content. | - |

## What the planner does with it

| Style key | Effect in `plan_dimensions` |
|---|---|
| `inch_decimals` | Places per role in inch drawings: `overall`, `size`, `location`, `reference`, `depth` = 2; `hole_size`, `hole_location` (holes and slots, incl. hole pitch) = 3. Metric drawings keep the Y14.5 no-trailing-zero form. |
| `stock_ref` + `stock=` | `plan_dimensions(..., stock='1/2" x 2" x 4"')` (or mm numbers, or `{"size": [...], "unit": "inch"}`): an overall dimension equal to an unused stock size becomes `(REF)` with `"stock": true`, but only when one of its ends is a bare envelope face that nothing else is dimensioned to. `plan["title_block"]["stock_size"]` carries the text. Without `stock=` nothing changes. |
| `sides` | Side of the view for horizontal / vertical dimensions, per view role. House: bottom / right everywhere. |
| `edge_view_position` | Each plan view gets `position`; the `above` role view (looks along the main view's vertical axis) is placed `below` the main view. The live adapter uses `position` when it calls `CreateUnfoldedViewAt3`. |
| `first_row_mm`, `row_gap_mm` | 10 mm, 9 mm. |
| `thru_text` | `THRU` (not `THRU ALL`). |
| `thread_class`, `default_thread_class` | The spec's `class` is appended (`M5x0.8-6H`); when it is missing, 2B / 6H for tapped holes and 2A / 6g for external threads, with a warning in `plan["warnings"]`. |
| `tap_drill_line`, `thread_depth_qualifier` | Tapped-hole callout is one line: `2X 1/4-20 UNC-2B ↧ .50 MIN`. |
| spec hole `tol` | Callout diameter with a Y14.5 plus/minus tolerance (`Ø1.1250 +.0005/-.0000`), via `drawstyle.fmt_tolerance`. |
| `title_block` | `plan["title_block"]`: units note, `UNLESS OTHERWISE SPECIFIED` heading, the general tolerance block, required fields (incl. SCALE), `YYYY-MM-DD` dates, third-angle projection, first revision `A`. For `set_title_block`; the planner does not fill the title block itself. |

`style="report_defaults"` gives the old placeholder profile (top-side dimensions, 6 mm rows,
3-place inch values, tap drill line, no thread class) for comparison.

## Helpers

```python
from solidworks_mcp import drawstyle as ds
ds.fmt_tolerance(1.125 * 25.4, -0.0003 * 25.4, -0.0012 * 25.4, "inch")["text"]   # '1.1250 -.0003/-.0012'
ds.parse_stock("11x11x1/4")                                                    # mm, smallest first
ds.thread_text("1/4-20 UNC", None)                                             # ('1/4-20 UNC-2B', 'class 2B assumed ...')
```

## Live wiring (add to the planner steps in DIMENSION_PLANNER.md)

1. Pass `stock=` from the part's custom property or the title block's stock-size field when there is one.
2. Hole Wizard callouts say `THRU ALL` and leave out the thread class: replace them with the plan's
   callout text, or edit the SolidWorks callout so it reads like the plan.
3. A callout or dimension with a tolerance: set SolidWorks' bilateral tolerance with the `upper` /
   `lower` strings from `fmt_tolerance`, and the display precision so the value has the same places.
4. Set the document's dimension precision per role (2 / 3 places) rather than one global setting.

## Not done yet

- "Nearest side" placement (a hole's location dimension on the side of the view nearest the
  hole, as on one sample) needs the sheet direction of each model axis, which the plan views do
  not carry yet.
- Text height and arrow size were only estimated from the prints (about 3 mm, the Y14.2
  minimum); they belong to the drawing template, not the planner.
