"""Command-line interface for ``gpx-run-stats``."""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from gpx_run_stats.folder import FolderError, load_folder
from gpx_run_stats.gpx import GpxError, load_trackpoints
from gpx_run_stats.render import render_folder, render_json, render_text
from gpx_run_stats.stats import summarize

_FORMATS = ("text", "json", "csv", "markdown")


class UsageError(Exception):
    """The command line asks for a combination the CLI does not run."""


@dataclass(frozen=True)
class _Invocation:
    gpx_file: str | None
    folder: str | None
    window: int
    output_format: str
    plot: str | None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gpx-run-stats",
        description=(
            "Summarize a GPX 1.1 running track, or every track in a folder: "
            "distance, pace, elevation, splits, weekly mileage, and rolling pace."
        ),
    )
    parser.add_argument(
        "gpx_file",
        nargs="?",
        help="Path to a GPX 1.1 file (omit when using --dir)",
    )
    parser.add_argument("--json", action="store_true", help="Print the summary as JSON")
    parser.add_argument(
        "--plot",
        metavar="PATH",
        help="Write a pace and elevation chart PNG to PATH (one GPX file only)",
    )
    parser.add_argument(
        "--dir",
        metavar="FOLDER",
        help="Summarize every .gpx file directly inside FOLDER",
    )
    parser.add_argument(
        "--window",
        type=_positive_int,
        default=3,
        metavar="N",
        help="Trailing runs included in the rolling average pace (default: 3)",
    )
    parser.add_argument(
        "--format",
        choices=_FORMATS,
        default=None,
        help=(
            "Output format (default: text). "
            "csv and markdown require --dir. --json is an alias for --format json"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns a process exit code."""
    args = build_parser().parse_args(argv)
    try:
        invocation = _invocation(args)
    except UsageError as exc:
        print(f"gpx-run-stats: {exc}", file=sys.stderr)
        return 2

    if invocation.folder is not None:
        return _summarize_folder(
            Path(invocation.folder),
            invocation.window,
            invocation.output_format,
        )
    assert invocation.gpx_file is not None
    return _summarize_file(Path(invocation.gpx_file), invocation.output_format, invocation.plot)


def _invocation(args: argparse.Namespace) -> _Invocation:
    has_file = args.gpx_file is not None
    has_dir = args.dir is not None
    if has_file and has_dir:
        raise UsageError("pass a GPX file or --dir FOLDER, not both")
    if not has_file and not has_dir:
        raise UsageError("pass a GPX file, or use --dir FOLDER to summarize a folder")
    if args.json and args.format is not None and args.format != "json":
        raise UsageError(
            f"--json conflicts with --format {args.format}; "
            "use --json or --format json for JSON output"
        )

    output_format = "json" if args.json or args.format == "json" else (args.format or "text")
    if has_dir and args.plot:
        raise UsageError("--plot cannot be used with --dir; it charts a single GPX file")
    if not has_dir and output_format in ("csv", "markdown"):
        raise UsageError(f"--format {output_format} is only available with --dir")
    return _Invocation(
        gpx_file=args.gpx_file,
        folder=args.dir,
        window=args.window,
        output_format=output_format,
        plot=args.plot,
    )


def _summarize_file(path: Path, output_format: str, plot: str | None) -> int:
    try:
        points = load_trackpoints(path)
    except GpxError as exc:
        print(f"gpx-run-stats: {exc}", file=sys.stderr)
        return 1

    summary = summarize(points)
    print(render_json(summary) if output_format == "json" else render_text(summary))

    if plot:
        from gpx_run_stats.plot import write_pace_chart

        chart = Path(plot)
        try:
            write_pace_chart(summary, points, chart)
        except OSError as exc:
            detail = exc.strerror or str(exc)
            print(f"gpx-run-stats: cannot write chart '{chart}': {detail}", file=sys.stderr)
            return 1
        if output_format != "json":
            print(f"\nChart written to {chart}")
    return 0


def _summarize_folder(folder: Path, window: int, output_format: str) -> int:
    try:
        summary = load_folder(folder, window)
    except (GpxError, FolderError) as exc:
        print(f"gpx-run-stats: {exc}", file=sys.stderr)
        return 1
    print(render_folder(summary, output_format))
    return 0


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"window must be a positive integer, got {value!r}"
        ) from None
    if number < 1:
        raise argparse.ArgumentTypeError(f"window must be a positive integer, got {number}")
    return number
