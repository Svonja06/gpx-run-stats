"""Value types shared by the parser, stats, and renderers."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TrackPoint:
    """One GPX trackpoint. Elevation and time are optional."""

    lat: float
    lon: float
    elevation_m: float | None = None
    time: datetime | None = None


@dataclass(frozen=True)
class Split:
    """One per-kilometre split. The final row may cover less than a full kilometre."""

    km: int
    distance_km: float
    duration_s: float | None
    pace_s_per_km: float | None
    elevation_delta_m: float | None
    partial: bool


@dataclass(frozen=True)
class RunSummary:
    """Aggregate figures for a single run."""

    distance_km: float
    elapsed_s: float | None
    moving_s: float | None
    average_pace_s_per_km: float | None
    elevation_gain_m: float | None
    elevation_loss_m: float | None
    splits: tuple[Split, ...]


@dataclass(frozen=True)
class RunRow:
    """One file in a folder summary, already in chronological order."""

    date: str | None
    filename: str
    distance_km: float
    moving_time_s: float | None
    average_pace_s_per_km: float | None
    rolling_pace_s_per_km: float | None
    elevation_gain_m: float | None
    iso_week: str | None


@dataclass(frozen=True)
class WeekRow:
    """Mileage for one ISO week, or the ``Undated`` bucket."""

    iso_week: str
    run_count: int
    distance_km: float
    moving_time_s: float | None
    average_pace_s_per_km: float | None
    elevation_gain_m: float | None


@dataclass(frozen=True)
class FolderTotals:
    """Distance, time, pace, and elevation across every run in a folder."""

    run_count: int
    distance_km: float
    moving_time_s: float | None
    average_pace_s_per_km: float | None
    elevation_gain_m: float | None


@dataclass(frozen=True)
class FolderSummary:
    """Per-run rows, ISO-week mileage, and overall totals for a folder."""

    window: int
    totals: FolderTotals
    runs: tuple[RunRow, ...]
    weeks: tuple[WeekRow, ...]
