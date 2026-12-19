"""Command-line interface for ``gpx-run-stats``."""

import argparse
import sys
from pathlib import Path

from gpx_run_stats.gpx import GpxError, load_trackpoints
from gpx_run_stats.render import render_json, render_text
from gpx_run_stats.stats import summarize


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gpx-run-stats",
        description="Summarize a GPX 1.1 running track: distance, pace, elevation, and splits.",
    )
    parser.add_argument("gpx_file", help="Path to a GPX 1.1 file")
    parser.add_argument("--json", action="store_true", help="Print the summary as JSON")
    parser.add_argument(
        "--plot",
        metavar="PATH",
        help="Write a pace and elevation chart PNG to PATH",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns a process exit code."""
    args = build_parser().parse_args(argv)
    path = Path(args.gpx_file)
    try:
        points = load_trackpoints(path)
    except GpxError as exc:
        print(f"gpx-run-stats: {exc}", file=sys.stderr)
        return 1

    summary = summarize(points)
    print(render_json(summary) if args.json else render_text(summary))

    if args.plot:
        from gpx_run_stats.plot import write_pace_chart

        chart = Path(args.plot)
        try:
            write_pace_chart(summary, points, chart)
        except OSError as exc:
            detail = exc.strerror or str(exc)
            print(f"gpx-run-stats: cannot write chart '{chart}': {detail}", file=sys.stderr)
            return 1
        if not args.json:
            print(f"\nChart written to {chart}")
    return 0
