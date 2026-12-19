"""Moving time, elevation, and per-kilometre splits."""

import math
from datetime import UTC, datetime, timedelta

import pytest

from gpx_run_stats.geo import EARTH_RADIUS_KM
from gpx_run_stats.models import TrackPoint
from gpx_run_stats.stats import MOVING_GAP_MAX_S, MOVING_SPEED_MIN_MPS, summarize

START = datetime(2026, 4, 12, 7, 30, tzinfo=UTC)
LAT0 = 45.0
LON0 = 9.0


def at(distance_km: float, seconds: float | None, elevation: float | None = 100.0) -> TrackPoint:
    lat = LAT0 + math.degrees(distance_km / EARTH_RADIUS_KM)
    moment = None if seconds is None else START + timedelta(seconds=seconds)
    return TrackPoint(lat, LON0, elevation, moment)


def test_duplicate_points_do_not_divide_by_zero():
    points = [
        at(0.0, 0),
        at(0.0, 20),
        at(0.0, 20),
    ]
    summary = summarize(points)
    assert summary.distance_km == 0.0
    assert summary.elapsed_s == pytest.approx(20.0)
    assert summary.moving_s == pytest.approx(0.0)
    assert summary.average_pace_s_per_km is None
    assert summary.splits == ()


def test_slow_segment_and_long_gap_are_pauses():
    slow_seconds = 10.0
    slow_distance_km = (MOVING_SPEED_MIN_MPS * 0.4 * slow_seconds) / 1000.0
    moving_distance_km = 0.1
    moving_seconds = 20.0
    gap = MOVING_GAP_MAX_S + 5.0
    points = [
        at(0.0, 0, 100),
        at(slow_distance_km, slow_seconds, 101),
        at(slow_distance_km + moving_distance_km, slow_seconds + moving_seconds, 104),
        at(slow_distance_km + moving_distance_km + 0.05, slow_seconds + moving_seconds + gap, 104),
    ]
    summary = summarize(points)
    assert summary.moving_s == pytest.approx(moving_seconds)
    assert summary.elapsed_s == pytest.approx(slow_seconds + moving_seconds + gap)
    assert summary.elevation_gain_m == pytest.approx(4.0)
    assert summary.elevation_loss_m == pytest.approx(0.0)
    assert summary.distance_km == pytest.approx(slow_distance_km + moving_distance_km + 0.05)


def _cruise(end_km: float, seconds: float, ele_start: float, ele_end: float, step_s: float = 10.0):
    """Constant-speed points, including the exact finish, spaced under the gap limit."""
    points: list[TrackPoint] = []
    moment = 0.0
    while moment < seconds - 1e-6:
        fraction = moment / seconds
        points.append(
            at(end_km * fraction, moment, ele_start + (ele_end - ele_start) * fraction)
        )
        moment += step_s
    points.append(at(end_km, seconds, ele_end))
    return points


def test_per_km_splits_include_partial_final_km():
    # 2.4 km at a steady 5:00 /km, climbing 24 m.
    points = _cruise(2.4, 2.4 * 300, 50, 74)
    summary = summarize(points)
    assert summary.distance_km == pytest.approx(2.4, abs=1e-6)
    assert summary.moving_s == pytest.approx(720)
    assert summary.average_pace_s_per_km == pytest.approx(300)
    assert [split.km for split in summary.splits] == [1, 2, 3]
    assert [split.partial for split in summary.splits] == [False, False, True]
    assert summary.splits[0].distance_km == pytest.approx(1.0, abs=1e-6)
    assert summary.splits[1].distance_km == pytest.approx(1.0, abs=1e-6)
    assert summary.splits[2].distance_km == pytest.approx(0.4, abs=1e-6)
    assert summary.splits[0].duration_s == pytest.approx(300, abs=1e-6)
    assert summary.splits[2].duration_s == pytest.approx(120, abs=1e-6)
    assert summary.splits[0].pace_s_per_km == pytest.approx(300, abs=1e-6)
    assert summary.splits[2].pace_s_per_km == pytest.approx(300, abs=1e-6)
    assert summary.splits[0].elevation_delta_m == pytest.approx(10, abs=1e-6)
    assert summary.splits[2].elevation_delta_m == pytest.approx(4, abs=1e-6)
    assert summary.elevation_gain_m == pytest.approx(24)
    assert summary.elevation_loss_m == pytest.approx(0)


def test_exact_kilometres_are_not_partial():
    points = [at(0.0, 0, 10), at(2.0, 600, 16)]
    summary = summarize(points)
    assert len(summary.splits) == 2
    assert all(split.partial is False for split in summary.splits)
    assert summary.splits[-1].distance_km == pytest.approx(1.0, abs=1e-6)


def test_pause_on_a_kilometre_mark_belongs_to_the_next_split():
    points: list[TrackPoint] = []
    for moment in range(0, 300, 10):
        points.append(at(moment / 300.0, moment, 100 + 10 * moment / 300.0))
    points.append(at(1.0, 300, 110))
    points.append(at(1.0, 345, 110))
    for moment in range(10, 300, 10):
        points.append(at(1.0 + moment / 300.0, 345 + moment, 110 - 6 * moment / 300.0))
    points.append(at(2.0, 645, 104))
    summary = summarize(points)
    assert summary.splits[0].duration_s == pytest.approx(300, abs=1e-4)
    assert summary.splits[1].duration_s == pytest.approx(345, abs=1e-4)
    assert summary.moving_s == pytest.approx(600, abs=1e-4)
    assert summary.elapsed_s == pytest.approx(645, abs=1e-4)
    assert summary.elevation_gain_m == pytest.approx(10)
    assert summary.elevation_loss_m == pytest.approx(6)


def test_missing_time_and_elevation_leave_those_fields_empty():
    points = [at(0.0, None, None), at(1.2, None, None)]
    summary = summarize(points)
    assert summary.distance_km == pytest.approx(1.2, abs=1e-6)
    assert summary.elapsed_s is None
    assert summary.moving_s is None
    assert summary.average_pace_s_per_km is None
    assert summary.elevation_gain_m is None
    assert summary.elevation_loss_m is None
    assert summary.splits[0].duration_s is None
    assert summary.splits[0].pace_s_per_km is None
    assert summary.splits[0].elevation_delta_m is None
    assert summary.splits[0].partial is False
    assert summary.splits[1].partial is True
    assert summary.splits[1].distance_km == pytest.approx(0.2, abs=1e-6)


def test_long_gap_is_a_pause_even_when_implied_speed_is_high():
    gap = MOVING_GAP_MAX_S + 10.0
    points = [at(0.0, 0, 50), at(0.2, gap, 55)]
    summary = summarize(points)
    assert summary.moving_s == pytest.approx(0.0)
    assert summary.elapsed_s == pytest.approx(gap)
    assert summary.distance_km == pytest.approx(0.2, abs=1e-6)
    assert summary.average_pace_s_per_km == pytest.approx(gap / 0.2)


def test_sub_kilometre_run_is_a_single_partial_split():
    points = [at(0.0, 0, 80), at(0.35, 140, 83)]
    summary = summarize(points)
    assert len(summary.splits) == 1
    assert summary.splits[0].km == 1
    assert summary.splits[0].partial is True
    assert summary.splits[0].distance_km == pytest.approx(0.35, abs=1e-6)
    assert summary.splits[0].pace_s_per_km == pytest.approx(400, abs=1e-4)
