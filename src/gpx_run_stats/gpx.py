"""GPX 1.1 track parser built on :mod:`xml.etree.ElementTree`."""

import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from gpx_run_stats.models import TrackPoint


class GpxError(Exception):
    """A GPX file could not be read or contained nothing usable."""


def load_trackpoints(path: Path) -> list[TrackPoint]:
    """Load trackpoints from ``path``.

    Raises :class:`GpxError` with a short message for a missing or unreadable
    file, malformed XML, or a document with no usable trackpoints.
    """
    if not path.exists():
        raise GpxError(f"cannot read '{path}': file not found")
    if not path.is_file():
        raise GpxError(f"cannot read '{path}': not a file")
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        raise GpxError(f"invalid GPX in '{path}': malformed XML") from None
    except OSError as exc:
        detail = exc.strerror or "unreadable file"
        raise GpxError(f"cannot read '{path}': {detail}") from None

    points = list(iter_trackpoints(root))
    if not points:
        raise GpxError(f"no usable trackpoints in '{path}'")
    return points


def iter_trackpoints(root: ET.Element):
    """Yield trackpoints in document order.

    Element tags are matched on their local name, so a default GPX namespace
    and a document without one are both accepted. Points that lack a usable
    latitude/longitude are skipped. Missing elevation or time becomes ``None``.
    """
    for element in root.iter():
        if _local_name(element.tag) != "trkpt":
            continue
        point = _trackpoint(element)
        if point is not None:
            yield point


def _trackpoint(element: ET.Element) -> TrackPoint | None:
    try:
        lat = float(element.attrib["lat"])
        lon = float(element.attrib["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    if not _in_range(lat, -90.0, 90.0) or not _in_range(lon, -180.0, 180.0):
        return None
    return TrackPoint(
        lat=lat,
        lon=lon,
        elevation_m=_optional_float(_child_text(element, "ele")),
        time=_parse_time(_child_text(element, "time")),
    )


def _optional_float(text: str | None) -> float | None:
    if text is None:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def _parse_time(text: str | None) -> datetime | None:
    if text is None:
        return None
    raw = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def _child_text(element: ET.Element, name: str) -> str | None:
    for child in element:
        if _local_name(child.tag) != name or child.text is None:
            continue
        text = child.text.strip()
        return text or None
    return None


def _local_name(tag: str) -> str:
    if tag.startswith("{"):
        return tag.rsplit("}", 1)[-1]
    return tag


def _in_range(value: float, low: float, high: float) -> bool:
    return value == value and low <= value <= high
