# Offline replay

Replay reproduces one specific drawing decision without SolidWorks: after it has closed, or while
it is busy with something else. A replay fixture is a small versioned JSON file
(`solidworks-mcp/replay@1`, code in `benchmark/replay.py`); a replay test loads it and calls the
same production code that made the decision. Only the COM observation boundary is substituted.

Every fixture in the repository today is **synthetic** (built by hand from the plate benchmark in
`tests/offline/plate_obs.py`). None was captured from a SolidWorks session.

## Run it

```
python -m pytest tests/offline/test_replay.py tests/offline/test_plate_benchmark.py tests/offline/test_doc_guard.py -q
python -m pytest tests --ignore=tests/live          # the whole offline suite
```

## Pick the boundary from the defect

| Defect is in | Capture | Replay calls |
|---|---|---|
| the checker / scorer (wrong verdict from right data) | `boundary: "checker"`: the `check_drawing` data and the drawing observations the checker actually consumed | `benchmark.scoring.score_part` via `replay.replay_checker` |
| a drawing adapter (wrong edge, missing row) | `boundary: "adapter_selection"`: every candidate entity, the request arguments, and the ordered `SelectEntity` attempts with their return values | the adapter method (today `add_hole_table`) on a `ReplayView`, via `replay.replay_selection` |

A final annotation list alone cannot explain why the wrong edge was selected; for adapter defects,
capture the candidates and attempts.

## What a fixture holds

- `provenance`: `origin` (`synthetic` or `recorded`), `repo_commit`, `operation`, relevant
  `options`, and `solidworks` `{version, service_pack}` (null when unknown). Synthetic fixtures say
  `SYNTHETIC` in `notes`.
- Drawing context (inside `observations`): anonymized document id, view ids, the configuration each
  view references, orientation and scale where they matter, model / sheet / display units.
- Model observations: stable fixture ids for the relevant features and entities, type, centres or
  endpoints, axes, sizes, pattern members and count. Equal-looking features keep distinct ids
  (`hole_A`, `hole_B`).
- Drawing observations: annotation id and kind, `attached` entity ids, `attach_state` (`ok`,
  `dangling`, `missing`, `unknown`, `selection_failed`), `value_raw` + `raw_units` **and** the
  `display` text (precision, `nX`, `Ø`), hole-table tags, rows and coordinates. Raw and displayed
  values are kept apart so a unit-conversion bug survives capture.
- Decision evidence: COM return values already in the observation, ordered selection attempts for
  adapter fixtures, which checks ran (`final`, `checks_skipped`), and optionally `historical_output`:
  what the faulty code said, for diagnosis only. It never supplies the expected answer.

No absolute paths, user names, e-mail addresses, native CAD file names or unrelated model data:
`validate_fixture` rejects them.

## Expected results live elsewhere

Each fixture family has a `*.expected.json` record (`solidworks-mcp/replay-expected@1`) that names
the approved feature and the expected outcome and says what it was `derived_from`: the approved
spec, the reference drawing, or a human-confirmed diagnosis. Never copy the faulty checker's verdict
into it.

## The first regression (synthetic)

`tests/offline/fixtures/replay/plate_hole_a_dim.*`: the Ø6 diameter meant for hole A is attached to
hole B (also Ø6). The one changed observation:

```
annotations[D-A-DIA].attached:  ["hole_A"]  ->  ["hole_B"]     (display "Ø6", value_raw 0.006 m unchanged)
```

| | Expected (from the spec) | Actual (replay) |
|---|---|---|
| control | every in-scope requirement met | met |
| defect | `A_dia` failed, wrong entity `hole_B`, approved `hole_A`; others unchanged | `A_dia` failed: "D-A-DIA shows the right value but is attached to hole_B, not hole_A" |
| no attachment evidence | `A_dia` not measured | not measured |

A value-only match (the old scorer) finds a Ø6 for hole A in the defective drawing and passes it;
`test_a_value_only_match_would_have_passed_the_defect` shows that, and the replay is deterministic
across repeated runs and reordered observations.

The adapter fixture `plate_hole_table.selection.json` replays `add_hole_table` with a recorded
selection failure on hole P4: the datum edge chosen first is the left edge (never the opposite one),
and the failed selection is now reported (`selection_failed`) instead of silently losing a row.

## Importing observations from a future authorized run

Only from a run the user has authorized, on scratch copies, after the run has finished:

1. **Preserve** the original observation output (and the check result) untouched, outside the repo.
2. **Anonymize**: `replay.anonymize(observations)` replaces paths, titles and file names with
   `DOC-n`; review the result and replace any remaining names by hand.
3. **Minimize**: `replay.minimize(observations, entities)` keeps only what touches the entities in
   the failing requirement. Re-run the replay: it must still fail the same way. If not, keep more.
4. **Wrap**: `replay.capture_checker_fixture(observations, check, origin="recorded", repo_commit=...,
   operation=..., options=..., solidworks={"version": ..., "service_pack": ...},
   historical_output=<what the faulty code said>)`.
5. **Expected record**: write `*.expected.json` from the approved spec, reference drawing or a
   confirmed diagnosis, with `derived_from` filled in.
6. **Commit the fixture with the fix**, plus a test like `test_replay.py` that asserts the control
   passes, the defect reports the specific requirement and entity, unrelated requirements keep
   their results, and a missing-evidence variant is not measured.

## What replay proves, and what it does not

Replay proves the production decision logic gives the expected answer **for the recorded inputs**,
deterministically. It does not prove that the live adapter records those inputs correctly
(attachments, configurations, display text, hole-table rows), that SolidWorks returns the same
entities or selection results on another version, or that a repair applied through COM works. Those
need an authorized live SolidWorks test; see the PR for the list.
