"""
The drawing rule catalog the benchmark scores against (docs/DRAWING_RULES.md and the Dec 10
standards report): 56 rules from ASME Y14.1, Y14.5-2018, Y14.100, Y14.2, Y14.3 and Y14.35.

No SolidWorks or COM imports here. CHECK_KINDS mirrors drawcheck._RULES (a test keeps the two in
step) so the benchmark can score saved check_drawing output on any machine.
"""

SEVERITY_WEIGHT = {"error": 5.0, "warning": 2.0, "info": 0.5, "reminder": 0.0}

# id: (short title, catalog severity)
CATALOG = {
    "S1": ("Standard sheet size", "warning"),
    "S2": ("Everything inside the border and clear of the title block", "error"),
    "S3": ("Zone markers on B size and larger", "info"),
    "S4": ("Title block filled", "error"),
    "S5": ("Drawing number and revision same on every sheet", "error"),
    "S6": ("Third-angle projection symbol matches the layout", "error"),
    "S7": ("Title block scale equals main view scale", "warning"),
    "S8": ("Units note and general tolerance block", "error"),
    "S9": ("Material and finish stated", "error"),
    "S10": ("Revision letters and revision table", "warning"),
    "S11": ("Lettering height and capitals", "warning"),
    "S12": ("Thick lines about twice thin lines", "info"),
    "V1": ("Projected views aligned with parent", "error"),
    "V2": ("No overlapping views", "error"),
    "V3": ("Every feature in true shape in some view", "warning"),
    "V4": ("Section labels match cutting planes", "error"),
    "V5": ("Detail and auxiliary views labelled and scaled", "warning"),
    "V6": ("Section hatching practice", "info"),
    "V7": ("Section views omit hidden lines", "info"),
    "V8": ("No dimensions on pictorial views", "warning"),
    "V9": ("Centre marks on holes and cylinders", "warning"),
    "D1": ("Every dimension toleranced", "error"),
    "D2": ("Every feature sized and located", "error"),
    "D3": ("No duplicate dimensions or closed toleranced chains", "error"),
    "D4": ("Reference dimensions in parentheses and few", "warning"),
    "D5": ("Displayed values equal the model", "error"),
    "D6": ("Locations from functional datums, not chains", "warning"),
    "D7": ("No process words", "warning"),
    "D8": ("Dimensions on visible edges", "warning"),
    "D9": ("One unit system, declared", "error"),
    "D10": ("Millimetre number format", "warning"),
    "D11": ("Inch number format", "error"),
    "D12": ("Unidirectional text", "warning"),
    "D13": ("Dimension lines do not cross; outside the part", "warning"),
    "D14": ("Dimension row spacing", "info"),
    "D15": ("Extension line gap and overrun", "info"),
    "D16": ("Leader practice", "warning"),
    "D17": ("Diameter for holes, R for arcs", "error"),
    "D18": ("nX count matches the model", "error"),
    "D19": ("Counterbore, countersink and depth callouts", "error"),
    "D20": ("Standard thread callouts", "error"),
    "D21": ("Chamfer callout form", "warning"),
    "D22": ("No text on lines or text", "warning"),
    "G1": ("No concentricity or symmetry symbols", "error"),
    "G2": ("Datum letters defined", "error"),
    "G3": ("Datum letters avoid I, O, Q", "warning"),
    "G4": ("Form tolerances carry no datums", "error"),
    "G5": ("Positioned features located by basic dimensions", "error"),
    "G6": ("MMC/LMC only on features of size", "error"),
    "G7": ("Form tolerance inside size tolerance", "warning"),
    "G8": ("Datum symbols on surfaces or size dimensions", "warning"),
    "G9": ("Frames horizontal, datum order consistent", "info"),
    "N1": ("Governing standard stated", "warning"),
    "N2": ("Notes headed and numbered", "info"),
    "N3": ("Break sharp edges note", "info"),
    "N4": ("Surface finish stated", "info"),
}

# check_drawing issue kind -> (rule, severity). Mirror of solidworks_mcp/automation/drawcheck._RULES.
CHECK_KINDS = {
    "off_sheet": ("S2", "error"), "over_title_block": ("S2", "error"), "view_off_sheet": ("S2", "error"),
    "view_overlap": ("V2", "error"),
    "text_overlap": ("D22", "error"),
    "text_crosses_line": ("D22", "warning"), "text_over_part": ("D22", "warning"),
    "line_over_part": ("D13", "warning"), "lines_cross": ("D13", "warning"), "far_from_view": ("D14", "info"),
    "duplicate": ("D3", "error"), "missing_extent": ("D2", "error"), "missing_hole": ("D2", "error"),
    "small_text": ("S11", "warning"), "lowercase_note": ("S11", "warning"), "odd_scale": ("S7", "warning"),
    "odd_sheet_size": ("S1", "warning"), "no_units_note": ("S8", "error"), "no_tolerance_block": ("S8", "error"),
    "view_misaligned": ("V1", "error"), "pictorial_dimension": ("V8", "warning"),
    "no_center_mark": ("V9", "warning"), "process_word": ("D7", "warning"), "mm_format": ("D10", "warning"),
    "inch_format": ("D11", "error"), "not_unidirectional": ("D12", "warning"), "count_mismatch": ("D18", "error"),
    "no_standard_note": ("N1", "warning"), "empty_title_field": ("S4", "reminder"),
    "text_mismatch": ("D5", "error"), "unlocated_hole": ("D2", "error"), "chain_stackup": ("D6", "warning"),
    "closed_chain": ("D3", "error"), "too_close": ("D14", "warning"),
}

# Held back from the fix loop: scored separately, never shown to fix_drawing or to Claude while it
# is fixing. A rule ID hides every kind under it; the two "final" kinds are hidden by kind (D2 is
# otherwise visible through missing_extent / missing_hole).
HIDDEN_RULES = frozenset({"D3", "D5", "D6", "V3", "G5"})
HIDDEN_KINDS = frozenset({"text_mismatch", "unlocated_hole"})

VISIBLE, HIDDEN = "visible", "hidden"


def is_hidden(rule: str = "", kind: str = "") -> bool:
    return rule in HIDDEN_RULES or kind in HIDDEN_KINDS


def track_of(rule: str = "", kind: str = "") -> str:
    return HIDDEN if is_hidden(rule, kind) else VISIBLE


def weight(severity: str) -> float:
    """Error 5, Warning 2, Info 0.5, reminder 0; an unknown severity counts as a warning."""
    return SEVERITY_WEIGHT.get((severity or "").lower(), 2.0)


def issue_rule(issue: dict) -> str:
    return issue.get("rule") or CHECK_KINDS.get(issue.get("kind", ""), ("", ""))[0]


def issue_severity(issue: dict) -> str:
    return issue.get("severity") or CHECK_KINDS.get(issue.get("kind", ""), ("", "warning"))[1]


def issue_track(issue: dict) -> str:
    return track_of(issue_rule(issue), issue.get("kind", ""))
