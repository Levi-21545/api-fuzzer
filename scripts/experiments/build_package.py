#!/usr/bin/env python3
"""Build a viewer package from any runs: build_package.py DEST RUN_DIR [...]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fuzzer.analysis.final_experiment.package import build_package
from fuzzer.analysis.final_experiment.protocol import InvalidCampaign


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Copy and summarize runs into a package the viewer opens. Unlike "
            "analyze_final.py, any APIs, number of runs and configuration."
        )
    )
    parser.add_argument("destination", type=Path, help="new package directory")
    parser.add_argument(
        "sources",
        type=Path,
        nargs="+",
        help="run directories, or directories that contain runs",
    )
    args = parser.parse_args(argv)
    try:
        summaries = build_package(args.destination.resolve(), args.sources)
    except (InvalidCampaign, ValueError, KeyError, TypeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for api, summary in sorted(summaries.items()):
        runs, ids = len(summary["run_ids"]), summary["signature_union"]
        print(f"{api}: {runs} runs, {ids} IDs")
    print(f"Package: {args.destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
