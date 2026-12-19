"""Haversine distance."""

import math

import pytest

from gpx_run_stats.geo import EARTH_RADIUS_KM, haversine_km


def test_zero_distance_for_identical_points():
    assert haversine_km(45.4642, 9.19, 45.4642, 9.19) == 0.0


def test_one_degree_of_latitude():
    expected = EARTH_RADIUS_KM * math.radians(1.0)
    assert haversine_km(0.0, 0.0, 1.0, 0.0) == pytest.approx(expected, rel=1e-12)


def test_distance_is_symmetric():
    forward = haversine_km(45.0, 9.0, 45.02, 9.03)
    backward = haversine_km(45.02, 9.03, 45.0, 9.0)
    assert forward == pytest.approx(backward, rel=1e-12)
    assert forward > 1.0


def test_known_short_meridian_step():
    distance_km = 1.25
    lat = math.degrees(distance_km / EARTH_RADIUS_KM)
    assert haversine_km(45.0, 9.0, 45.0 + lat, 9.0) == pytest.approx(distance_km, abs=1e-9)
