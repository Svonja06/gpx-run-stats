"""GPX 1.1 parsing, with and without a namespace."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from gpx_run_stats.gpx import GpxError, load_trackpoints
from gpx_run_stats.models import TrackPoint
from tests.gpxio import write_gpx

START = datetime(2026, 4, 12, 7, 30, tzinfo=UTC)


def _points() -> list[TrackPoint]:
    return [
        TrackPoint(45.0, 9.0, 120.0, START),
        TrackPoint(45.001, 9.002, 124.5, START + timedelta(seconds=30)),
    ]


def test_namespaced_and_plain_gpx_match(tmp_path: Path):
    points = _points()
    namespaced = tmp_path / "ns.gpx"
    plain = tmp_path / "plain.gpx"
    write_gpx(namespaced, points, namespace=True)
    write_gpx(plain, points, namespace=False)

    from_ns = load_trackpoints(namespaced)
    from_plain = load_trackpoints(plain)
    assert from_ns == from_plain
    assert from_ns[0].lat == pytest.approx(45.0)
    assert from_ns[0].elevation_m == pytest.approx(120.0)
    assert from_ns[1].time == START + timedelta(seconds=30)


def test_missing_elevation_and_time_are_none(tmp_path: Path):
    path = tmp_path / "bare.gpx"
    write_gpx(path, [TrackPoint(45.0, 9.0), TrackPoint(45.01, 9.0)], namespace=True)
    points = load_trackpoints(path)
    assert len(points) == 2
    assert points[0].elevation_m is None
    assert points[0].time is None
    assert points[1].lon == pytest.approx(9.0)


def test_invalid_elevation_and_time_degrade(tmp_path: Path):
    path = tmp_path / "messy.gpx"
    path.write_text(
        """<?xml version="1.0"?>
        <gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
          <trk><trkseg>
            <trkpt lat="45.0" lon="9.0">
              <ele>not-a-number</ele>
              <time>yesterday</time>
            </trkpt>
            <trkpt lat="nope" lon="9.0"><ele>10</ele></trkpt>
            <trkpt lat="91" lon="9.0"><ele>10</ele></trkpt>
            <trkpt lat="45.01" lon="9.0"><ele>130</ele></trkpt>
          </trkseg></trk>
        </gpx>
        """,
        encoding="utf-8",
    )
    points = load_trackpoints(path)
    assert len(points) == 2
    assert points[0].elevation_m is None
    assert points[0].time is None
    assert points[1].elevation_m == pytest.approx(130.0)


def test_multiple_segments_stay_in_order(tmp_path: Path):
    path = tmp_path / "segs.gpx"
    path.write_text(
        """<?xml version="1.0"?>
        <gpx version="1.1">
          <trk>
            <trkseg>
              <trkpt lat="45" lon="9"><ele>1</ele></trkpt>
            </trkseg>
            <trkseg>
              <trkpt lat="45.1" lon="9"><ele>2</ele></trkpt>
            </trkseg>
          </trk>
          <trk><trkseg>
            <trkpt lat="45.2" lon="9"><ele>3</ele></trkpt>
          </trkseg></trk>
        </gpx>
        """,
        encoding="utf-8",
    )
    points = load_trackpoints(path)
    assert [point.elevation_m for point in points] == [1.0, 2.0, 3.0]


def test_malformed_xml(tmp_path: Path):
    path = tmp_path / "bad.gpx"
    path.write_text("<gpx><trkpt lat='1' lon='2'></gpx>", encoding="utf-8")
    with pytest.raises(GpxError, match="malformed XML"):
        load_trackpoints(path)


def test_no_usable_trackpoints(tmp_path: Path):
    path = tmp_path / "empty.gpx"
    path.write_text(
        '<gpx version="1.1"><wpt lat="45" lon="9"><ele>1</ele></wpt></gpx>',
        encoding="utf-8",
    )
    with pytest.raises(GpxError, match="no usable trackpoints"):
        load_trackpoints(path)


def test_missing_file(tmp_path: Path):
    missing = tmp_path / "missing.gpx"
    with pytest.raises(GpxError, match="file not found"):
        load_trackpoints(missing)
