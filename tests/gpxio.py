"""Tiny GPX writers used by the tests."""

from datetime import datetime
from pathlib import Path

from gpx_run_stats.models import TrackPoint

GPX_NS = "http://www.topografix.com/GPX/1/1"


def write_gpx(path: Path, points: list[TrackPoint], *, namespace: bool) -> None:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    if namespace:
        lines.append(f'<gpx version="1.1" creator="gpx-run-stats-tests" xmlns="{GPX_NS}">')
    else:
        lines.append('<gpx version="1.1" creator="gpx-run-stats-tests">')
    lines.append("  <trk><trkseg>")
    for point in points:
        lines.append(f'    <trkpt lat="{point.lat}" lon="{point.lon}">')
        if point.elevation_m is not None:
            lines.append(f"      <ele>{point.elevation_m}</ele>")
        if point.time is not None:
            lines.append(f"      <time>{_format_time(point.time)}</time>")
        lines.append("    </trkpt>")
    lines.append("  </trkseg></trk>")
    lines.append("</gpx>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _format_time(moment: datetime) -> str:
    # Whole seconds are enough for the fixtures. Aware values are already UTC.
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
