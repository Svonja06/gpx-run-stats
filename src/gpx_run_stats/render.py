"""Text, JSON, CSV, and Markdown renderers for run and folder summaries."""

import csv
import io
import json
import math

from gpx_run_stats.models import FolderSummary, RunRow, RunSummary, WeekRow

_PACE_SUFFIX = " /km"


def format_duration(seconds: float | None) -> str:
    """Format a duration as ``M:SS`` or ``H:MM:SS``."""
    if seconds is None or not math.isfinite(seconds) or seconds < 0:
        return "n/a"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_pace(seconds_per_km: float | None) -> str | None:
    """Format a pace as ``MM:SS``. Minutes may exceed 59."""
    if seconds_per_km is None or not math.isfinite(seconds_per_km) or seconds_per_km < 0:
        return None
    total = int(round(seconds_per_km))
    minutes, secs = divmod(total, 60)
    return f"{minutes}:{secs:02d}"


def format_pace_cell(seconds_per_km: float | None) -> str:
    pace = format_pace(seconds_per_km)
    if pace is None:
        return "n/a"
    return f"{pace}{_PACE_SUFFIX}"


def render_text(summary: RunSummary) -> str:
    """Human-readable summary and per-kilometre splits table."""
    rows = [
        ("Distance", f"{summary.distance_km:.2f} km"),
        ("Elapsed time", format_duration(summary.elapsed_s)),
        ("Moving time", format_duration(summary.moving_s)),
        ("Average pace", format_pace_cell(summary.average_pace_s_per_km)),
        ("Elevation gain", _format_elevation(summary.elevation_gain_m)),
        ("Elevation loss", _format_elevation(summary.elevation_loss_m)),
    ]
    label_width = max(len(label) for label, _value in rows)
    lines = ["Run summary", "-" * (label_width + 2)]
    lines.extend(f"{label:<{label_width}}  {value}" for label, value in rows)
    lines.append("")
    lines.append("Per-kilometre splits")

    headers = ("Km", "Distance", "Time", "Pace", "Elev")
    table_rows = [headers]
    for split in summary.splits:
        km = f"{split.km}*" if split.partial else str(split.km)
        table_rows.append(
            (
                km,
                f"{split.distance_km:.2f} km",
                format_duration(split.duration_s),
                format_pace_cell(split.pace_s_per_km),
                _format_delta(split.elevation_delta_m),
            )
        )
    if len(table_rows) == 1:
        lines.append("  (no distance recorded)")
    else:
        widths = [max(len(row[col]) for row in table_rows) for col in range(len(headers))]
        for index, row in enumerate(table_rows):
            lines.append("  ".join(cell.rjust(widths[col]) for col, cell in enumerate(row)))
            if index == 0:
                lines.append("  ".join("-" * width for width in widths))
    if any(split.partial for split in summary.splits):
        lines.append("")
        lines.append("* partial final kilometre")
    return "\n".join(lines)


def render_json(summary: RunSummary) -> str:
    """Pretty JSON document for the same summary."""
    payload = {
        "distance_km": _round(summary.distance_km, 4),
        "elapsed_time_s": _round(summary.elapsed_s, 1),
        "moving_time_s": _round(summary.moving_s, 1),
        "average_pace_s_per_km": _round(summary.average_pace_s_per_km, 1),
        "average_pace": format_pace(summary.average_pace_s_per_km),
        "elevation_gain_m": _round(summary.elevation_gain_m, 2),
        "elevation_loss_m": _round(summary.elevation_loss_m, 2),
        "splits": [
            {
                "km": split.km,
                "distance_km": _round(split.distance_km, 4),
                "duration_s": _round(split.duration_s, 1),
                "pace_s_per_km": _round(split.pace_s_per_km, 1),
                "pace": format_pace(split.pace_s_per_km),
                "elevation_delta_m": _round(split.elevation_delta_m, 2),
                "partial": split.partial,
            }
            for split in summary.splits
        ],
    }
    return json.dumps(payload, indent=2)


def _format_elevation(meters: float | None) -> str:
    if meters is None or not math.isfinite(meters):
        return "n/a"
    return f"{meters:.1f} m"


def _format_delta(meters: float | None) -> str:
    if meters is None or not math.isfinite(meters):
        return "n/a"
    rounded = round(meters, 1)
    if abs(rounded) < 0.05:
        return "0.0 m"
    return f"{rounded:+.1f} m"


def render_folder_text(summary: FolderSummary) -> str:
    """Aligned overall, per-run, and weekly mileage tables."""
    lines = _summary_block(
        "Folder summary",
        [
            ("Runs", str(summary.totals.run_count)),
            ("Distance", _distance(summary.totals.distance_km)),
            ("Moving time", format_duration(summary.totals.moving_time_s)),
            ("Average pace", format_pace_cell(summary.totals.average_pace_s_per_km)),
            ("Elevation gain", _format_elevation(summary.totals.elevation_gain_m)),
            ("Window", f"{summary.window} runs"),
        ],
    )
    lines.append("")
    lines.append("Runs")
    run_rows = [
        (
            run.date or "n/a",
            run.filename,
            _distance(run.distance_km),
            format_duration(run.moving_time_s),
            format_pace_cell(run.average_pace_s_per_km),
            format_pace_cell(run.rolling_pace_s_per_km),
            _format_elevation(run.elevation_gain_m),
        )
        for run in summary.runs
    ]
    lines.extend(
        _table(
            ("Date", "File", "Distance", "Moving", "Pace", "Rolling", "Elev"),
            run_rows,
        )
    )
    lines.append("")
    lines.append("Weekly mileage")
    week_rows = [
        (
            week.iso_week,
            str(week.run_count),
            _distance(week.distance_km),
            format_duration(week.moving_time_s),
            format_pace_cell(week.average_pace_s_per_km),
            _format_elevation(week.elevation_gain_m),
        )
        for week in summary.weeks
    ]
    lines.extend(
        _table(
            ("Week", "Runs", "Distance", "Moving", "Pace", "Elev"),
            week_rows,
        )
    )
    return "\n".join(lines)


def render_folder_json(summary: FolderSummary) -> str:
    """Pretty JSON with ``window``, ``totals``, ``runs``, and ``weeks``."""
    payload = {
        "window": summary.window,
        "totals": _totals_payload(summary),
        "runs": [_run_payload(run) for run in summary.runs],
        "weeks": [_week_payload(week) for week in summary.weeks],
    }
    return json.dumps(payload, indent=2)


def render_folder_csv(summary: FolderSummary) -> str:
    """RFC 4180 CSV of per-run rows. Blank cells mean the value is unknown."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        [
            "date",
            "file",
            "distance_km",
            "moving_time_s",
            "average_pace",
            "rolling_pace",
            "elevation_gain_m",
            "iso_week",
        ]
    )
    for run in summary.runs:
        writer.writerow(
            [
                run.date or "",
                run.filename,
                _csv_number(run.distance_km, 4),
                _csv_number(run.moving_time_s, 1),
                format_pace(run.average_pace_s_per_km) or "",
                format_pace(run.rolling_pace_s_per_km) or "",
                _csv_number(run.elevation_gain_m, 2),
                run.iso_week or "",
            ]
        )
    return buffer.getvalue().rstrip("\n")


def render_folder_markdown(summary: FolderSummary) -> str:
    """GitHub-Flavored Markdown tables for the per-run and weekly summaries."""
    totals = summary.totals
    lines = [
        "# Folder summary",
        "",
        f"- Runs: {totals.run_count}",
        f"- Distance: {_distance(totals.distance_km)}",
        f"- Moving time: {format_duration(totals.moving_time_s)}",
        f"- Average pace: {format_pace_cell(totals.average_pace_s_per_km)}",
        f"- Elevation gain: {_format_elevation(totals.elevation_gain_m)}",
        f"- Window: {summary.window} runs",
        "",
        "## Runs",
        "",
        _markdown_table(
            ("Date", "File", "Distance", "Moving time", "Pace", "Rolling pace", "Elevation"),
            [
                (
                    run.date or "n/a",
                    run.filename,
                    _distance(run.distance_km),
                    format_duration(run.moving_time_s),
                    format_pace_cell(run.average_pace_s_per_km),
                    format_pace_cell(run.rolling_pace_s_per_km),
                    _format_elevation(run.elevation_gain_m),
                )
                for run in summary.runs
            ],
        ),
        "",
        "## Weekly mileage",
        "",
        _markdown_table(
            ("Week", "Runs", "Distance", "Moving time", "Pace", "Elevation"),
            [
                (
                    week.iso_week,
                    str(week.run_count),
                    _distance(week.distance_km),
                    format_duration(week.moving_time_s),
                    format_pace_cell(week.average_pace_s_per_km),
                    _format_elevation(week.elevation_gain_m),
                )
                for week in summary.weeks
            ],
        ),
    ]
    return "\n".join(lines)


def render_folder(summary: FolderSummary, output_format: str) -> str:
    """Render a folder summary in ``text``, ``json``, ``csv``, or ``markdown``."""
    if output_format == "json":
        return render_folder_json(summary)
    if output_format == "csv":
        return render_folder_csv(summary)
    if output_format == "markdown":
        return render_folder_markdown(summary)
    return render_folder_text(summary)


def _summary_block(title: str, rows: list[tuple[str, str]]) -> list[str]:
    label_width = max(len(label) for label, _value in rows)
    lines = [title, "-" * (label_width + 2)]
    lines.extend(f"{label:<{label_width}}  {value}" for label, value in rows)
    return lines


def _table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    widths = [
        max(len(headers[col]), *(len(row[col]) for row in rows)) for col in range(len(headers))
    ]
    lines = ["  ".join(cell.rjust(width) for cell, width in zip(headers, widths, strict=True))]
    lines.append("  ".join("-" * width for width in widths))
    for row in rows:
        lines.append("  ".join(cell.rjust(width) for cell, width in zip(row, widths, strict=True)))
    return lines


def _markdown_table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    head = "| " + " | ".join(_markdown_cell(cell) for cell in headers) + " |"
    rule = "| " + " | ".join("---" for _cell in headers) + " |"
    body = [
        "| " + " | ".join(_markdown_cell(cell) for cell in row) + " |"
        for row in rows
    ]
    return "\n".join([head, rule, *body])


def _markdown_cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _totals_payload(summary: FolderSummary) -> dict[str, object]:
    totals = summary.totals
    return {
        "run_count": totals.run_count,
        "distance_km": _round(totals.distance_km, 4),
        "moving_time_s": _round(totals.moving_time_s, 1),
        "average_pace_s_per_km": _round(totals.average_pace_s_per_km, 1),
        "average_pace": format_pace(totals.average_pace_s_per_km),
        "elevation_gain_m": _round(totals.elevation_gain_m, 2),
    }


def _run_payload(run: RunRow) -> dict[str, object]:
    return {
        "date": run.date,
        "file": run.filename,
        "distance_km": _round(run.distance_km, 4),
        "moving_time_s": _round(run.moving_time_s, 1),
        "average_pace_s_per_km": _round(run.average_pace_s_per_km, 1),
        "average_pace": format_pace(run.average_pace_s_per_km),
        "rolling_pace_s_per_km": _round(run.rolling_pace_s_per_km, 1),
        "rolling_pace": format_pace(run.rolling_pace_s_per_km),
        "elevation_gain_m": _round(run.elevation_gain_m, 2),
        "iso_week": run.iso_week,
    }


def _week_payload(week: WeekRow) -> dict[str, object]:
    return {
        "iso_week": week.iso_week,
        "run_count": week.run_count,
        "distance_km": _round(week.distance_km, 4),
        "moving_time_s": _round(week.moving_time_s, 1),
        "average_pace_s_per_km": _round(week.average_pace_s_per_km, 1),
        "average_pace": format_pace(week.average_pace_s_per_km),
        "elevation_gain_m": _round(week.elevation_gain_m, 2),
    }


def _distance(km: float) -> str:
    return f"{km:.2f} km"


def _csv_number(value: float | None, places: int) -> str:
    rounded = _round(value, places)
    if rounded is None:
        return ""
    return f"{rounded:.{places}f}"


def _round(value: float | None, places: int) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(value, places)
