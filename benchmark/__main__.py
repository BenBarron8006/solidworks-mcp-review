"""
python -m benchmark list   [--tier N]
python -m benchmark validate
python -m benchmark report RUNS.json [-o report.md] [--tier N] [--no-hidden-detail]
"""

import argparse
import sys

from . import load_registry, load_runs, render, score_all
from .registry import PartError


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m benchmark")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="list the registry")
    p_list.add_argument("--tier", type=int, action="append")
    sub.add_parser("validate", help="check every part file")
    p_rep = sub.add_parser("report", help="score a saved run and write a markdown report")
    p_rep.add_argument("runs")
    p_rep.add_argument("-o", "--output")
    p_rep.add_argument("--tier", type=int, action="append")
    p_rep.add_argument("--no-hidden-detail", action="store_true")
    a = ap.parse_args(argv)

    try:
        parts = load_registry(tiers=getattr(a, "tier", None))
    except PartError as e:
        print(f"invalid part: {e}", file=sys.stderr)
        return 1
    if a.cmd == "validate":
        print(f"{len(parts)} part(s) valid")
        return 0
    if a.cmd == "list":
        for p in parts:
            print(f"T{p.tier}  {p.id:32s} {p.units:5s} {p.title}")
        return 0
    doc = load_runs(a.runs)
    md = render(score_all(parts, doc["runs"]), meta=doc.get("meta"), show_hidden_detail=not a.no_hidden_detail)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"wrote {a.output}")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
