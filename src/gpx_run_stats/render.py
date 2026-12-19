"""Text and JSON renderers for a run summary."""

import json
import math

from gpx_run_stats.models import RunSummary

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


def _round(value: float | None, places: int) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(value, places)
