"""Multi-run discovery, chronological order, and weekly mileage."""

from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from gpx_run_stats.gpx import load_trackpoints
from gpx_run_stats.models import (
    FolderSummary,
    FolderTotals,
    RunRow,
    RunSummary,
    TrackPoint,
    WeekRow,
)
from gpx_run_stats.stats import summarize

# Distances smaller than this carry no pace. Matches the single-run cutoff.
_DIST_EPS_KM = 1e-9
_UNDATED = "Undated"


class FolderError(Exception):
    """A folder of GPX files could not be summarized."""


def load_folder(folder: Path, window: int) -> FolderSummary:
    """Summarize every ``.gpx`` file directly inside ``folder``.

    Files are read in filename order. A missing folder, a path that is not a
    folder, or a folder with no GPX files raises :class:`FolderError`. A GPX
    file that cannot be parsed raises :class:`~gpx_run_stats.gpx.GpxError`
    and names that file; later files are not skipped.

    Successful runs are ordered by the first trackpoint timestamp. Tracks
    with no timestamps follow the dated runs, ordered by filename. Ties break
    by filename. Naive timestamps are treated as UTC for ordering only.

    ``window`` is the number of trailing runs, including the current one, used
    for the rolling pace. It must be a positive integer.
    """
    if window < 1:
        raise FolderError(f"window must be a positive integer, got {window}")

    loaded: list[tuple[datetime | None, str, RunSummary]] = []
    for path in _gpx_files(folder):
        points = load_trackpoints(path)
        loaded.append((_first_timestamp(points), path.name, summarize(points)))

    loaded.sort(key=_chrono_key)
    runs = _with_rolling(loaded, window)
    weeks = _weeks(runs)
    return FolderSummary(window=window, totals=_totals(runs), runs=tuple(runs), weeks=weeks)


def _gpx_files(folder: Path) -> list[Path]:
    if not folder.exists():
        raise FolderError(f"cannot read '{folder}': folder not found")
    if not folder.is_dir():
        raise FolderError(f"cannot read '{folder}': not a folder")
    try:
        entries = list(folder.iterdir())
    except OSError as exc:
        detail = exc.strerror or "unreadable folder"
        raise FolderError(f"cannot read '{folder}': {detail}") from None

    files = [path for path in entries if path.is_file() and path.name.lower().endswith(".gpx")]
    if not files:
        raise FolderError(f"no GPX files in '{folder}'")
    files.sort(key=lambda path: path.name)
    return files


def _first_timestamp(points: list[TrackPoint]) -> datetime | None:
    """Timestamp of the first trackpoint that has one, in document order."""
    for point in points:
        if point.time is not None:
            return point.time
    return None


def _chrono_key(item: tuple[datetime | None, str, RunSummary]) -> tuple[int, float, str]:
    moment, filename, _summary = item
    if moment is None:
        return (1, 0.0, filename)
    stamped = moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    return (0, stamped.timestamp(), filename)


def _reported_duration(summary: RunSummary) -> float | None:
    """Moving time, falling back to elapsed time when nothing counts as moving.

    A positive moving time is the time used for pace. When the track covered
    distance but every segment was a pause, elapsed time is the fallback,
    matching the single-run average pace. A run with no distance keeps a known
    zero instead of borrowing elapsed time. No timestamps at all stay unknown.
    """
    if summary.distance_km > _DIST_EPS_KM:
        if summary.moving_s is not None and summary.moving_s > 0:
            return summary.moving_s
        if summary.elapsed_s is not None and summary.elapsed_s > 0:
            return summary.elapsed_s
    if summary.moving_s is not None:
        return summary.moving_s
    return summary.elapsed_s


def _with_rolling(
    loaded: list[tuple[datetime | None, str, RunSummary]],
    window: int,
) -> list[RunRow]:
    durations = [_reported_duration(summary) for _moment, _name, summary in loaded]
    rows: list[RunRow] = []
    for index, (moment, filename, summary) in enumerate(loaded):
        start = max(0, index + 1 - window)
        rolling = _weighted_pace(loaded[start : index + 1], durations[start : index + 1])
        rows.append(
            RunRow(
                date=None if moment is None else moment.date().isoformat(),
                filename=filename,
                distance_km=summary.distance_km,
                moving_time_s=durations[index],
                average_pace_s_per_km=summary.average_pace_s_per_km,
                rolling_pace_s_per_km=rolling,
                elevation_gain_m=summary.elevation_gain_m,
                iso_week=None if moment is None else _iso_week(moment),
            )
        )
    return rows


def _weighted_pace(
    loaded: list[tuple[datetime | None, str, RunSummary]],
    durations: list[float | None],
) -> float | None:
    """Distance-weighted pace over timed runs. Untimed runs contribute nothing."""
    distance = 0.0
    seconds = 0.0
    for (_moment, _filename, summary), duration in zip(loaded, durations, strict=True):
        if duration is None or duration <= 0 or summary.distance_km <= _DIST_EPS_KM:
            continue
        distance += summary.distance_km
        seconds += duration
    if distance <= _DIST_EPS_KM or seconds <= 0:
        return None
    return seconds / distance


def _weeks(runs: list[RunRow]) -> tuple[WeekRow, ...]:
    grouped: dict[str, list[RunRow]] = {}
    for run in runs:
        grouped.setdefault(run.iso_week or _UNDATED, []).append(run)

    def sort_key(label: str) -> tuple[int, int, int]:
        if label == _UNDATED:
            return (1, 0, 0)
        year_text, week_text = label.split("-W", 1)
        return (0, int(year_text), int(week_text))

    return tuple(_week(label, grouped[label]) for label in sorted(grouped, key=sort_key))


def _week(label: str, runs: list[RunRow]) -> WeekRow:
    distance, moving, pace, gain = _aggregate(runs)
    return WeekRow(
        iso_week=label,
        run_count=len(runs),
        distance_km=distance,
        moving_time_s=moving,
        average_pace_s_per_km=pace,
        elevation_gain_m=gain,
    )


def _totals(runs: list[RunRow]) -> FolderTotals:
    distance, moving, pace, gain = _aggregate(runs)
    return FolderTotals(
        run_count=len(runs),
        distance_km=distance,
        moving_time_s=moving,
        average_pace_s_per_km=pace,
        elevation_gain_m=gain,
    )


def _aggregate(runs: list[RunRow]) -> tuple[float, float | None, float | None, float | None]:
    distance = 0.0
    timed_distance = 0.0
    timed_seconds = 0.0
    for run in runs:
        distance += run.distance_km
        if (
            run.moving_time_s is not None
            and run.moving_time_s > 0
            and run.distance_km > _DIST_EPS_KM
        ):
            timed_distance += run.distance_km
            timed_seconds += run.moving_time_s
    pace = timed_seconds / timed_distance if timed_distance > _DIST_EPS_KM else None
    return distance, _sum_known(run.moving_time_s for run in runs), pace, _sum_known(
        run.elevation_gain_m for run in runs
    )


def _sum_known(values: Iterable[float | None]) -> float | None:
    total = 0.0
    seen = False
    for value in values:
        if value is None:
            continue
        total += value
        seen = True
    if not seen:
        return None
    return total


def _iso_week(moment: datetime) -> str:
    iso = moment.date().isocalendar()
    return f"{iso.year}-W{iso.week:02d}"
