"""Folder discovery, ISO weeks, rolling pace, and export formats."""

import csv
import io
import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from gpx_run_stats.folder import FolderError, load_folder
from gpx_run_stats.geo import EARTH_RADIUS_KM
from gpx_run_stats.gpx import GpxError
from gpx_run_stats.models import TrackPoint
from gpx_run_stats.render import (
    render_folder_csv,
    render_folder_json,
    render_folder_markdown,
    render_folder_text,
)
from tests.gpxio import write_gpx

LAT0 = 45.0
LON0 = 9.0


def _point(
    distance_km: float,
    moment: datetime | None,
    elevation: float | None,
) -> TrackPoint:
    lat = LAT0 + math.degrees(distance_km / EARTH_RADIUS_KM)
    return TrackPoint(lat, LON0, elevation, moment)


def cruise(
    distance_km: float,
    seconds: float,
    start: datetime | None,
    *,
    ele_start: float | None = 100.0,
    ele_gain: float = 0.0,
    step_s: float = 60.0,
) -> list[TrackPoint]:
    """Steady northbound points. Gaps stay inside the moving-time limit."""
    points: list[TrackPoint] = []
    moment = 0.0
    while moment < seconds - 1e-9:
        fraction = moment / seconds
        stamped = None if start is None else start + timedelta(seconds=moment)
        elevation = None if ele_start is None else ele_start + ele_gain * fraction
        points.append(_point(distance_km * fraction, stamped, elevation))
        moment += step_s
    end = None if start is None else start + timedelta(seconds=seconds)
    end_ele = None if ele_start is None else ele_start + ele_gain
    points.append(_point(distance_km, end, end_ele))
    return points


def _write(folder: Path, name: str, points: list[TrackPoint]) -> None:
    write_gpx(folder / name, points, namespace=False)


def _summary(folder: Path, window: int = 3):
    return load_folder(folder, window)


def test_discovery_sorts_by_time_then_filename_and_ignores_other_files(tmp_path: Path):
    june_1 = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)
    june_8 = datetime(2026, 6, 8, 8, 0, tzinfo=UTC)
    _write(tmp_path, "z_early.gpx", cruise(1.0, 120, june_1, ele_gain=4))
    _write(tmp_path, "a_later.gpx", cruise(1.0, 120, june_8, ele_gain=2))
    _write(tmp_path, "m_undated.gpx", cruise(1.0, 120, None))
    _write(tmp_path, "b_undated.GPX", cruise(1.2, 120, None))
    _write(tmp_path, "same_b.gpx", cruise(1.0, 120, june_1))
    (tmp_path / "notes.txt").write_text("not a track", encoding="utf-8")
    (tmp_path / "track.gpx.bak").write_text("<gpx></gpx>", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    _write(nested, "hidden.gpx", cruise(9.0, 120, june_1))

    summary = _summary(tmp_path)
    assert [run.filename for run in summary.runs] == [
        "same_b.gpx",
        "z_early.gpx",
        "a_later.gpx",
        "b_undated.GPX",
        "m_undated.gpx",
    ]
    assert summary.runs[0].date == "2026-06-01"
    assert summary.runs[2].date == "2026-06-08"
    assert summary.runs[3].date is None
    assert summary.totals.run_count == 5
    assert summary.totals.distance_km == pytest.approx(1 + 1 + 1 + 1.2 + 1)


def test_date_uses_the_first_trackpoint_that_has_a_timestamp(tmp_path: Path):
    later = datetime(2026, 6, 8, 9, 0, tzinfo=UTC)
    earlier = datetime(2026, 6, 1, 9, 0, tzinfo=UTC)
    points = [
        _point(0.0, None, 10),
        _point(0.0, later, 10),
        _point(0.5, earlier, 12),
    ]
    _write(tmp_path, "backwards.gpx", points)
    summary = _summary(tmp_path, window=1)
    assert summary.runs[0].date == "2026-06-08"
    assert summary.runs[0].iso_week == "2026-W24"


def test_iso_weeks_group_across_the_year_boundary_and_keep_undated(tmp_path: Path):
    dec_31 = datetime(2025, 12, 31, 7, 0, tzinfo=UTC)
    jan_1 = datetime(2026, 1, 1, 7, 0, tzinfo=UTC)
    june_1 = datetime(2026, 6, 1, 7, 0, tzinfo=UTC)
    june_3 = datetime(2026, 6, 3, 7, 0, tzinfo=UTC)
    _write(tmp_path, "new_year.gpx", cruise(2.0, 600, jan_1, ele_gain=5))
    _write(tmp_path, "december.gpx", cruise(1.0, 300, dec_31, ele_gain=3))
    _write(tmp_path, "monday.gpx", cruise(2.0, 600, june_1, ele_gain=8))
    _write(tmp_path, "wednesday.gpx", cruise(1.0, 300, june_3, ele_start=None))
    _write(tmp_path, "no_clock.gpx", cruise(4.0, 600, None, ele_gain=1))

    summary = _summary(tmp_path)
    assert [week.iso_week for week in summary.weeks] == [
        "2026-W01",
        "2026-W23",
        "Undated",
    ]
    by_week = {week.iso_week: week for week in summary.weeks}

    new_year = by_week["2026-W01"]
    assert new_year.run_count == 2
    assert new_year.distance_km == pytest.approx(3.0)
    assert new_year.moving_time_s == pytest.approx(900)
    assert new_year.average_pace_s_per_km == pytest.approx(300)
    assert new_year.elevation_gain_m == pytest.approx(8)

    june = by_week["2026-W23"]
    assert june.run_count == 2
    assert june.distance_km == pytest.approx(3.0)
    assert june.moving_time_s == pytest.approx(900)
    assert june.average_pace_s_per_km == pytest.approx(300)
    assert june.elevation_gain_m == pytest.approx(8)

    undated = by_week["Undated"]
    assert undated.run_count == 1
    assert undated.distance_km == pytest.approx(4.0)
    assert undated.moving_time_s is None
    assert undated.average_pace_s_per_km is None
    assert undated.elevation_gain_m == pytest.approx(1)

    assert summary.runs[0].filename == "december.gpx"
    assert summary.runs[0].date == "2025-12-31"
    assert summary.runs[0].iso_week == "2026-W01"
    assert summary.runs[-1].iso_week is None
    assert summary.totals.run_count == 5
    assert summary.totals.distance_km == pytest.approx(10.0)
    assert summary.totals.moving_time_s == pytest.approx(1800)
    assert summary.totals.average_pace_s_per_km == pytest.approx(300)
    assert summary.totals.elevation_gain_m == pytest.approx(17)


def test_rolling_pace_default_custom_and_oversized_windows(tmp_path: Path):
    start = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)
    # 1 km efforts so pace in s/km equals the duration.
    durations = (300.0, 600.0, 300.0, 300.0)
    for index, duration in enumerate(durations):
        moment = start + timedelta(days=index)
        _write(tmp_path, f"run{index}.gpx", cruise(1.0, duration, moment, ele_gain=2))

    default = _summary(tmp_path)
    assert default.window == 3
    assert [run.rolling_pace_s_per_km for run in default.runs] == pytest.approx(
        [300.0, 450.0, 400.0, 400.0]
    )
    assert default.runs[-1].rolling_pace_s_per_km != pytest.approx(375.0)

    custom = _summary(tmp_path, window=2)
    assert [run.rolling_pace_s_per_km for run in custom.runs] == pytest.approx(
        [300.0, 450.0, 450.0, 300.0]
    )

    wide = _summary(tmp_path, window=10)
    assert wide.runs[-1].rolling_pace_s_per_km == pytest.approx(
        wide.totals.average_pace_s_per_km
    )
    assert wide.runs[-1].rolling_pace_s_per_km == pytest.approx(375.0)
    assert wide.totals.elevation_gain_m == pytest.approx(8)


def test_rolling_pace_skips_untimed_runs(tmp_path: Path):
    start = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)
    _write(tmp_path, "a.gpx", cruise(2.0, 600, start))
    _write(tmp_path, "b.gpx", cruise(3.0, 600, None, ele_gain=4))
    _write(tmp_path, "c.gpx", cruise(2.0, 600, start + timedelta(days=1)))

    one = _summary(tmp_path, window=1)
    assert [run.filename for run in one.runs] == ["a.gpx", "c.gpx", "b.gpx"]
    by_name = {run.filename: run for run in one.runs}
    assert by_name["a.gpx"].average_pace_s_per_km == pytest.approx(300)
    assert by_name["b.gpx"].average_pace_s_per_km is None
    assert by_name["b.gpx"].moving_time_s is None
    assert by_name["b.gpx"].rolling_pace_s_per_km is None
    assert by_name["c.gpx"].rolling_pace_s_per_km == pytest.approx(300)

    three = _summary(tmp_path, window=3)
    # The undated run keeps the pace of the timed runs inside its window.
    assert three.runs[1].rolling_pace_s_per_km == pytest.approx(300)
    assert three.runs[2].filename == "b.gpx"
    assert three.runs[2].rolling_pace_s_per_km == pytest.approx(300)
    assert three.totals.distance_km == pytest.approx(7.0)
    assert three.totals.moving_time_s == pytest.approx(1200)
    assert three.totals.average_pace_s_per_km == pytest.approx(300)
    assert three.totals.elevation_gain_m == pytest.approx(4)


def _segment(
    start_km: float,
    end_km: float,
    start: datetime,
    seconds: float,
    ele_start: float,
    ele_end: float,
) -> list[TrackPoint]:
    points: list[TrackPoint] = []
    moment = 0.0
    while moment < seconds - 1e-9:
        fraction = moment / seconds
        points.append(
            _point(
                start_km + (end_km - start_km) * fraction,
                start + timedelta(seconds=moment),
                ele_start + (ele_end - ele_start) * fraction,
            )
        )
        moment += 60.0
    points.append(_point(end_km, start + timedelta(seconds=seconds), ele_end))
    return points


def test_moving_time_prefers_moving_and_falls_back_to_elapsed(tmp_path: Path):
    start = datetime(2026, 6, 2, 6, 0, tzinfo=UTC)
    paused = _segment(0.0, 1.0, start, 300, 50, 55)
    paused.append(_point(1.0, start + timedelta(seconds=700), 55))
    paused.extend(_segment(1.0, 2.0, start + timedelta(seconds=700), 300, 55, 60)[1:])
    _write(tmp_path, "paused.gpx", paused)
    # One gap longer than the moving limit, so moving time is 0 and pace uses elapsed.
    gap = [
        _point(0.0, start + timedelta(days=1), 10),
        _point(2.0, start + timedelta(days=1, seconds=1000), 16),
    ]
    _write(tmp_path, "gap.gpx", gap)

    summary = _summary(tmp_path, window=1)
    paused_row, gap_row = summary.runs
    assert paused_row.moving_time_s == pytest.approx(600)
    assert paused_row.average_pace_s_per_km == pytest.approx(300)
    assert paused_row.rolling_pace_s_per_km == pytest.approx(300)
    assert gap_row.moving_time_s == pytest.approx(1000)
    assert gap_row.average_pace_s_per_km == pytest.approx(500)
    assert summary.totals.moving_time_s == pytest.approx(1600)
    assert summary.totals.average_pace_s_per_km == pytest.approx(1600 / 4)


def test_folder_errors_for_missing_file_empty_and_bad_gpx(tmp_path: Path):
    missing = tmp_path / "missing"
    with pytest.raises(FolderError, match="folder not found"):
        load_folder(missing, 3)

    track = tmp_path / "track.gpx"
    _write(tmp_path, "track.gpx", cruise(1.0, 120, datetime(2026, 6, 1, tzinfo=UTC)))
    with pytest.raises(FolderError, match="not a folder"):
        load_folder(track, 3)

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(FolderError, match="no GPX files"):
        load_folder(empty, 3)

    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "b_bad.gpx").write_text("<gpx>", encoding="utf-8")
    (bad / "a_bad.gpx").write_text("<gpx>", encoding="utf-8")
    _write(bad, "c_good.gpx", cruise(1.0, 120, datetime(2026, 6, 1, tzinfo=UTC)))
    with pytest.raises(GpxError, match="a_bad.gpx") as exc:
        load_folder(bad, 3)
    assert "b_bad.gpx" not in str(exc.value)

    with pytest.raises(FolderError, match="positive integer"):
        load_folder(empty, 0)

    blank = tmp_path / "blank"
    blank.mkdir()
    (blank / "blank.gpx").write_text(
        '<gpx version="1.1"><trk><trkseg></trkseg></trk></gpx>',
        encoding="utf-8",
    )
    with pytest.raises(GpxError, match="blank.gpx"):
        load_folder(blank, 3)


def test_text_json_csv_and_markdown_exports(tmp_path: Path):
    start = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)
    _write(tmp_path, "monday.gpx", cruise(2.0, 600, start, ele_gain=10))
    _write(tmp_path, "a|b, c.gpx", cruise(2.0, 600, None, ele_start=None))
    summary = _summary(tmp_path, window=2)

    text = render_folder_text(summary)
    assert text.startswith("Folder summary\n")
    assert "Weekly mileage" in text
    assert "2026-W23" in text
    assert "Undated" in text
    assert "monday.gpx" in text
    assert "5:00 /km" in text
    assert "n/a" in text
    assert "Per-kilometre splits" not in text

    payload = json.loads(render_folder_json(summary))
    assert payload["window"] == 2
    assert set(payload) == {"window", "totals", "runs", "weeks"}
    assert payload["totals"]["run_count"] == 2
    assert payload["totals"]["distance_km"] == pytest.approx(4.0)
    assert payload["totals"]["average_pace"] == "5:00"
    assert payload["runs"][0]["file"] == "monday.gpx"
    assert payload["runs"][0]["rolling_pace"] == "5:00"
    assert payload["runs"][0]["iso_week"] == "2026-W23"
    assert payload["runs"][1]["date"] is None
    assert payload["runs"][1]["average_pace"] is None
    assert payload["runs"][1]["rolling_pace"] == "5:00"
    assert payload["runs"][1]["iso_week"] is None
    assert payload["weeks"][-1]["iso_week"] == "Undated"

    table = list(csv.reader(io.StringIO(render_folder_csv(summary))))
    assert table[0] == [
        "date",
        "file",
        "distance_km",
        "moving_time_s",
        "average_pace",
        "rolling_pace",
        "elevation_gain_m",
        "iso_week",
    ]
    assert table[1][0] == "2026-06-01"
    assert table[1][1] == "monday.gpx"
    assert table[1][4] == "5:00"
    assert table[1][7] == "2026-W23"
    assert table[2][0] == ""
    assert table[2][1] == "a|b, c.gpx"
    assert table[2][4] == ""
    assert table[2][7] == ""
    assert render_folder_csv(summary).splitlines()[2].startswith(',"a|b, c.gpx",')

    markdown = render_folder_markdown(summary)
    assert markdown.startswith("# Folder summary\n")
    assert "## Runs" in markdown
    assert "## Weekly mileage" in markdown
    assert "| Date | File | Distance | Moving time | Pace | Rolling pace | Elevation |" in markdown
    assert "| --- | --- | --- | --- | --- | --- | --- |" in markdown
    assert r"a\|b, c.gpx" in markdown
    assert "Undated" in markdown
    assert "| Week | Runs | Distance | Moving time | Pace | Elevation |" in markdown
