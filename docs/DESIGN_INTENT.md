# Design intent in sketches, end conditions, and drawing associativity

Follows the Dec 10 audit ("Are the dimensions and relations real?"). This branch changes the
modeling side. The drawing side (partdrawing.py, drawcheck.py, drawing.py) belongs to the live
SolidWorks side; its design is in section 4, with the API calls and what still needs a live check.

Items marked **LIVE** have not run against SolidWorks yet. No COM signature here was probed with
dummy arguments.

## 1. Sketch locations by design intent (`sketchintent.py`, `sketchdefine.py`)

Before, a tool-made sketch got its sizes (rectangle width/height, one diameter per size + Equal,
arc radii) and then SolidWorks' Fully Define Sketch located everything from the origin. Now a
design-intent step runs between the two, in `_define_active_sketch` (so it runs before every
extrude / cut / revolve, on Hole Wizard position sketches, and in `fully_define_sketch`):

| Situation (sketch on a face) | What is added |
|---|---|
| Feature on the face's centre line | Construction centreline with its ends at the midpoints of two opposite face edges (`sgATMIDDLE` to the model edges); circle / point centre coincident with it, rectangle sides symmetric about it |
| Two equal circles / points mirrored about that centre line | `sgSYMMETRIC` about the centreline + one spacing dimension |
| Three or more equal circles / points in a row | `in_line` (`sgHORIZONTALPOINTS2D` / `sgVERTICALPOINTS2D`) + spacing (pitch) dimensions; the first one located like any other feature |
| Anything else | Horizontal / vertical dimension from the nearest outer model edge (not the origin); a side lying on the edge gets Collinear / Coincident instead of a 0 dimension |
| No model edges in the plane (sketch on a plane) | A pair mirrored through the origin gets a construction line with its midpoint on the origin; everything else is left to Fully Define Sketch, as before |

The planner (`sketchintent.plan_intent`) is pure Python and tested offline
(`tests/offline/test_sketchintent.py`). The COM side (`_apply_intent`) is tested against a fake
sketch (`tests/offline/test_sketch_intent_apply.py`). Every step is checked as it is applied:

* a relation that over-defines the sketch is deleted again (existing `_add_rel_safe`);
* a dimension is deleted again if the sketch goes over-defined or the dimension does not measure
  the planned distance (wrong entity picked);
* a centreline whose ends cannot be anchored is deleted;
* whatever is not applied is reported under `added.intent.not_applied` and left to Fully Define.

Model edges are found by mapping every straight body edge into sketch coordinates with
`ISketch.ModelToSketchTransform` (same row-vector convention partdrawing uses for view sketches)
and keeping the ones with z = 0. **LIVE:** confirm on sketches on a top face, a side face
(normal +X) and an offset plane.

Switch off with `automation.sketch_intent = False` (class attribute on `SketchDefineOperations`).

## 2. Sketch definition is reported

`extrude_sketch`, `cut_extrude`, `revolve_sketch` and `hole_wizard` now return
`sketch_definition` (`status`, `fully_defined`, `geometry_moved`, `added`) and add a WARNING to the
message when the sketch is not fully defined or its geometry moved. Before, the report was stored
in `_last_sketch_definition` and never shown.

## 3. End conditions (`extrude_sketch`, `cut_extrude`)

New arguments: `end_condition` (blind, mid_plane, through_all, up_to_next, up_to_surface,
offset_from_surface, up_to_vertex), `up_to` (a model point [x, y, z] on the face or at the vertex,
or a reference plane name), `offset`, `reverse`, `flip_offset`. The old arguments still work.

The reference is selected with mark 1 after the sketch (mark 0), per the
`IFeatureManager.FeatureExtrusion3` remarks ("end condition reference entity: mark 1"). Faces are
found by `GetClosestPointOn` within 1 mm, vertices by distance within 1 mm. The offset goes in D1;
`OffsetReverse1` takes `flip_offset`.

`constants.SwEndConditions` had wrong values (ThroughAllBoth = 2, UpToSurface = 5, ...). Fixed to
the swconst enumeration: Blind 0, ThroughAll 1, UpToNext 2, UpToVertex 3, UpToSurface 4,
OffsetFromSurface 5, MidPlane 6. Nothing used the old values (the features code used literals).

**LIVE:** each end condition on a scratch part, then move the reference face and check the feature
follows (live test L3 below).

## 4. Drawing side: design for the live SolidWorks side (no code here)

Goal: nothing on a drawing that carries a model number should be typed text, and every dimension
should attach to model geometry.

### 4.1 Hole callouts for holes not made with Hole Wizard

Today `partdrawing.create_detailed_drawing` calls `AddHoleCallout2` only for `kind == "hw"` and
writes plain holes with `InsertNote(_callout_text(...))`.

Change: use the same path for `kind == "hole"`: select the circular edge already found
(`_pd_hole_edge`, `v.SelectEntity(e, False)`), then `hc = drw.AddHoleCallout2(cx, y - 0.0045, 0)`.
SolidWorks fills the diameter, depth or THRU, and the instance count from the model.
Keep the note only as a fallback when `hc` is None, and then add a warning
`typed hole callout` to the result so the checker and the user see it.

**LIVE:** SolidWorks' documentation says hole callouts work on Hole Wizard, Hole and circular
cut-extrude holes; confirm `AddHoleCallout2` returns a callout for a cut-extrude hole on SW 2026,
and what text it shows for a counterbore made from two cuts (probably two separate callouts).

Bolt circles: keep "EQ SP" as text (no number in it). The bolt-circle diameter is now dimensioned
on a circle drawn in the drawing sketch, which does not follow the model. Options, in order:
(a) circular centre-mark pattern with a connection line (`InsertCenterMark3` with the circular
style on the pattern), dimensioned with `AddDiameterDimension2`; (b) a hole table
(`add_hole_table`) for bolt patterns; (c) keep the sketch circle but mark its diameter REF.
**LIVE** for (a): whether a centre-mark connection circle can carry a diameter dimension.

### 4.2 Pocket depth and chamfer callouts

* Pocket depth: a real vertical dimension in the side view between the face edge and the floor
  edge seen edge-on (`_pd_depth_levels` already finds these levels), or in a section view when the
  floor is hidden. Delete the `"4 DEEP"` note.
* Chamfer: `drw.AddChamferDim(x, y, z)` with two selections: the chamfer edge, then the adjacent
  lead edge (as a recorded macro does). A 2009 forum post reports this call crashing SolidWorks
  from VB.NET, so try it first on a scratch drawing only. **LIVE.** Fallback: keep the note but
  register it as typed (4.4).
* Counts typed into prefixes ("4X R5"): keep, but the checker verifies the count against the model
  (4.4), because a radial dimension has no instance-count token the way a hole callout has.

### 4.3 Hole centres not seen as circles

Today a drawing sketch point (`SketchManager.CreatePoint`) is dropped at the computed centre and
dimensioned. Change, in order:

1. Dimension hole locations only in the view where the hole is seen end-on as a full circle edge
   (the PR 7 planner already assigns each hole a view). For a hidden hole in that view, show hidden
   edges in that view and select the hidden circle. **LIVE:** whether `SelectEntity` takes an
   edge that `GetVisibleEntities2` does not list.
2. Otherwise insert a centre mark on the hole edge (`v.SelectEntity(edge)` then
   `drw.InsertCenterMark3(2, False, False)`, as `add_center_marks` does) and dimension to it.
   **LIVE:** how to select a centre mark's centre for `AddHorizontalDimension2`.
3. Only then the sketch point, with a warning `dimension to drawing sketch point`.

First measure how often the sketch-point path fires on the 18 benchmark parts (log it).

### 4.4 Checker rules for typed or detached values (drawcheck.py)

New kinds, both in the hidden final set alongside `text_mismatch`:

| Kind | Severity | Rule |
|---|---|---|
| `typed_value` | error if the number disagrees with the model, warning otherwise | A note whose leader attaches to model geometry and whose text holds a number (Ø, R, X, DEEP, X 45°, nX count) is typed. Compare each number with the attached entity (hole diameter and depth, radius, chamfer distance, instance count from `recognize_holes` / `analyze_part`). General notes (no leader, NOTES block) are skipped. |
| `detached_dimension` | warning; error if dangling | A dimension attached to a drawing sketch entity instead of a model edge or vertex, or one SolidWorks marks dangling. |

Data `list_drawing_items` must add: for notes, the attached entity types and the model entity
under the leader; for dimensions, the attached entity types and the dangling flag. API:
`IAnnotation.GetAttachedEntityTypes` (swSelectType_e per attachment: edges / vertices vs sketch
points / segments) and `IAnnotation.IsDangling`. **LIVE:** confirm both on SW 2026.

## 5. Live test list (SolidWorks PC, scratch parts only)

| # | Test | Pass when |
|---|---|---|
| L1 | Change the part, check the drawing: 100 x 60 x 10 plate with 2 Hole Wizard holes, 2 plain cut holes, a pocket, a chamfer, R5 corners. `create_detailed_drawing`, record `list_drawing_items`. Then `set_dimension` length 100 to 120, a plain hole Ø6 to Ø8, pocket depth 4 to 6, one hole position +5. `ForceRebuild3` the drawing. | Every dimension equals the new model value; no dimension dangling; before the 4.x fixes the new checker flags the stale notes, after them there are none. |
| L2 | Design intent: sketch on the plate's top face: two mirrored holes, one centred hole, one hole near a corner, a centred rectangular pocket. Cut. Then widen the plate 100 to 140 and lengthen it. | `check_fully_defined` says fully defined; mirrored holes stay symmetric about the new centre, centred hole and pocket stay centred, corner hole keeps its distance to the nearest edge (`recognize_holes`). `added.intent` shows no `not_applied`. |
| L3 | End conditions: boss `up_to_surface` to a face of another body or to an offset plane; move the plane; `offset_from_surface` 2 mm; `up_to_vertex`; cut `up_to_next`; `reverse=true`. | Each feature builds; after the reference moves the feature follows (volume changes as computed). |
| L4 | Warning: a sketch Fully Define cannot finish (spline profile). | Extrude result has `sketch_definition.fully_defined = false` and a WARNING. |
| L5 | Hole Wizard with two mirrored locations and three in a row on a face. | Position sketch fully defined; Symmetric, in-line and spacing relations present; holes did not move. |
| L6 | Relation strings `sgHORIZONTALPOINTS2D`, `sgVERTICALPOINTS2D`, `sgSYMMETRIC` with points and a centreline, `sgATMIDDLE` point-to-model-edge, `sgCOLINEAR` line-to-model-edge. | Each adds a relation (count goes up) without over-defining. |
| L7 | Sketch-to-model-edge dimension: `AddHorizontalDimension2` / `AddVerticalDimension2` with a sketch point and a model edge selected while editing a sketch. | Dimension measures the planned distance (the code checks this and deletes it otherwise; look for `not_applied: edge_dist`). |
| L8 | Transform: sketches on the top face, a side face (normal +X) and an offset plane through the part. | `added.intent.model_edges` > 0 on faces, items located from the right edges. |
| L9 | Drawing APIs for section 4: `AddHoleCallout2` on a cut-extrude hole, `AddChamferDim`, `IAnnotation.IsDangling`, `GetAttachedEntityTypes`, dimension to a centre mark. | Each call's result recorded; signatures confirmed before the live code relies on them. |
| L10 | Regression: the existing `tests/live` suite. | Same pass count as before this branch. |
