"""Distance, time, elevation, and per-kilometre splits."""

from datetime import datetime, timedelta

from gpx_run_stats.geo import haversine_km
from gpx_run_stats.models import RunSummary, Split, TrackPoint

# A segment counts as moving only when the gap is short and speed is above a
# slow walk. Either condition failing marks a pause: the distance still counts,
# the elapsed clock still runs, and the segment is left out of moving time.
# The gap limit is long enough for typical 1 Hz and smart-recording watches,
# and still treats a multi-minute hole (watch paused, signal lost) as a pause.
MOVING_SPEED_MIN_MPS = 0.5
MOVING_GAP_MAX_S = 180.0

_DIST_EPS_KM = 1e-9
# A final split shorter than this below 1 km is reported as partial.
_PARTIAL_SHORTFALL_KM = 1e-3

_Sample = tuple[float, datetime | None, float | None]


def summarize(points: list[TrackPoint]) -> RunSummary:
    """Build a run summary from an ordered list of trackpoints."""
    if not points:
        raise ValueError("summarize() requires at least one trackpoint")

    samples = _samples(points)
    distance_km = samples[-1][0]
    elapsed_s = _elapsed_seconds(points)
    moving_s = _moving_seconds(points)
    gain_m, loss_m = _elevation_gain_loss(points)
    pace_s = _pace(distance_km, moving_s, elapsed_s)
    splits = tuple(_splits(samples))
    return RunSummary(
        distance_km=distance_km,
        elapsed_s=elapsed_s,
        moving_s=moving_s,
        average_pace_s_per_km=pace_s,
        elevation_gain_m=gain_m,
        elevation_loss_m=loss_m,
        splits=splits,
    )


def _samples(points: list[TrackPoint]) -> list[_Sample]:
    samples: list[_Sample] = []
    distance = 0.0
    previous: TrackPoint | None = None
    for point in points:
        if previous is not None:
            distance += haversine_km(previous.lat, previous.lon, point.lat, point.lon)
        samples.append((distance, point.time, point.elevation_m))
        previous = point
    return samples


def _elapsed_seconds(points: list[TrackPoint]) -> float | None:
    times = [point.time for point in points if point.time is not None]
    if len(times) < 2:
        return 0.0 if len(points) == 1 and times else None
    try:
        span = (max(times) - min(times)).total_seconds()
    except TypeError:
        return None
    if span < 0:
        return None
    return span


def _moving_seconds(points: list[TrackPoint]) -> float | None:
    saw_timing = False
    moving = 0.0
    for start, end in zip(points, points[1:], strict=False):
        dt = _seconds_between(start.time, end.time)
        if dt is None or dt <= 0:
            continue
        saw_timing = True
        if dt > MOVING_GAP_MAX_S:
            continue
        distance_m = haversine_km(start.lat, start.lon, end.lat, end.lon) * 1000.0
        speed = distance_m / dt
        if speed < MOVING_SPEED_MIN_MPS:
            continue
        moving += dt
    if not saw_timing:
        return None
    return moving


def _elevation_gain_loss(points: list[TrackPoint]) -> tuple[float | None, float | None]:
    saw_pair = False
    gain = 0.0
    loss = 0.0
    for start, end in zip(points, points[1:], strict=False):
        if start.elevation_m is None or end.elevation_m is None:
            continue
        saw_pair = True
        delta = end.elevation_m - start.elevation_m
        if delta > 0:
            gain += delta
        elif delta < 0:
            loss -= delta
    if not saw_pair:
        return None, None
    return gain, loss


def _pace(distance_km: float, moving_s: float | None, elapsed_s: float | None) -> float | None:
    if distance_km <= _DIST_EPS_KM:
        return None
    if moving_s is not None and moving_s > 0:
        return moving_s / distance_km
    if elapsed_s is not None and elapsed_s > 0:
        return elapsed_s / distance_km
    return None


def _splits(samples: list[_Sample]) -> list[Split]:
    total = samples[-1][0]
    if total <= _DIST_EPS_KM:
        return []

    boundaries = [0.0]
    marker = 1.0
    while marker < total - _DIST_EPS_KM:
        boundaries.append(marker)
        marker += 1.0
    boundaries.append(total)

    states = [
        _state_at(samples, distance, at_end=index == len(boundaries) - 1)
        for index, distance in enumerate(boundaries)
    ]
    splits: list[Split] = []
    last_index = len(states) - 2
    for index in range(len(states) - 1):
        start_d, start_t, start_e = states[index]
        end_d, end_t, end_e = states[index + 1]
        distance = end_d - start_d
        if distance <= _DIST_EPS_KM:
            continue
        duration = _seconds_between(start_t, end_t)
        if duration is not None and duration < 0:
            duration = None
        elevation = None if start_e is None or end_e is None else end_e - start_e
        pace = duration / distance if duration is not None else None
        partial = index == last_index and distance < 1.0 - _PARTIAL_SHORTFALL_KM
        splits.append(
            Split(
                km=len(splits) + 1,
                distance_km=distance,
                duration_s=duration,
                pace_s_per_km=pace,
                elevation_delta_m=elevation,
                partial=partial,
            )
        )
    return splits


def _state_at(samples: list[_Sample], target: float, *, at_end: bool) -> _Sample:
    """Time and elevation where cumulative distance first reaches ``target``.

    The finishing sample uses the last timestamp at the final distance, so a
    pause after the last movement stays inside the final split. Interior
    kilometre marks use the first arrival, so a pause exactly on the mark
    belongs to the following split.
    """
    end_distance, end_time, end_elevation = samples[-1]
    if at_end or target >= end_distance - _DIST_EPS_KM:
        return end_distance, end_time, end_elevation
    if target <= _DIST_EPS_KM:
        return samples[0]

    for index in range(1, len(samples)):
        start_d, start_t, start_e = samples[index - 1]
        end_d, end_t, end_e = samples[index]
        if end_d < target - _DIST_EPS_KM:
            continue
        span = end_d - start_d
        if span <= _DIST_EPS_KM:
            if start_d >= target - _DIST_EPS_KM:
                return start_d, start_t, start_e
            continue
        fraction = min(1.0, max(0.0, (target - start_d) / span))
        return (
            target,
            _lerp_time(start_t, end_t, fraction),
            _lerp_elevation(start_e, end_e, fraction),
        )
    return samples[-1]


def _lerp_time(start: datetime | None, end: datetime | None, fraction: float) -> datetime | None:
    if fraction <= 0:
        return start
    if fraction >= 1:
        return end
    span = _seconds_between(start, end)
    if start is None or span is None:
        return None
    return start + timedelta(seconds=span * fraction)


def _lerp_elevation(start: float | None, end: float | None, fraction: float) -> float | None:
    if fraction <= 0:
        return start
    if fraction >= 1:
        return end
    if start is None or end is None:
        return None
    return start + (end - start) * fraction


def _seconds_between(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    try:
        return (end - start).total_seconds()
    except TypeError:
        return None
