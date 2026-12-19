"""Pace and elevation chart rendered with matplotlib's Agg backend."""

from pathlib import Path

from gpx_run_stats.geo import haversine_km
from gpx_run_stats.models import RunSummary, TrackPoint
from gpx_run_stats.render import format_pace


def write_pace_chart(summary: RunSummary, points: list[TrackPoint], dest: Path) -> None:
    """Write a PNG with per-kilometre pace bars and an elevation profile.

    When the track has no elevation, the lower panel shows the pace trend
    instead. The Agg backend is selected inside this function so importing the
    package never opens a GUI.
    """
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    fig, (ax_pace, ax_profile) = plt.subplots(
        2,
        1,
        figsize=(8.6, 6.6),
        dpi=120,
        constrained_layout=True,
    )
    fig.patch.set_facecolor("white")
    pace = format_pace(summary.average_pace_s_per_km)
    pace_bit = f"  ·  {pace} /km" if pace else ""
    fig.suptitle(f"{summary.distance_km:.2f} km{pace_bit}", fontsize=14, color="#0F172A")

    _draw_pace_bars(ax_pace, summary)
    distances, elevations = _elevation_profile(points)
    if len(elevations) >= 2:
        _draw_elevation(ax_profile, distances, elevations)
    else:
        _draw_pace_trend(ax_profile, summary)

    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, format="png", facecolor="white")
    plt.close(fig)


def _draw_pace_bars(axis, summary: RunSummary) -> None:
    timed = [split for split in summary.splits if split.pace_s_per_km is not None]
    axis.set_facecolor("#F8FAFC")
    if not timed:
        axis.text(0.5, 0.5, "No pace data", ha="center", va="center", transform=axis.transAxes)
        axis.set_axis_off()
        return
    labels = [f"{split.km}*" if split.partial else str(split.km) for split in summary.splits]
    minutes = [
        0.0 if split.pace_s_per_km is None else split.pace_s_per_km / 60.0
        for split in summary.splits
    ]
    colors = ["#0F766E" if not split.partial else "#14B8A6" for split in summary.splits]
    axis.bar(labels, minutes, color=colors, width=0.72)
    axis.set_title("Per-kilometre pace", loc="left", color="#0F172A")
    axis.set_ylabel("Pace (min/km)")
    axis.set_xlabel("Kilometre (* partial)")
    axis.set_ylim(0, max(minutes) * 1.18)
    axis.grid(axis="y", linestyle=":", color="#CBD5E1")
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)


def _draw_elevation(axis, distances: list[float], elevations: list[float]) -> None:
    baseline = min(elevations)
    axis.set_facecolor("#F8FAFC")
    axis.fill_between(distances, elevations, baseline, color="#99F6E4", alpha=0.9)
    axis.plot(distances, elevations, color="#115E59", linewidth=1.6)
    axis.set_title("Elevation profile", loc="left", color="#0F172A")
    axis.set_xlabel("Distance (km)")
    axis.set_ylabel("Elevation (m)")
    pad = max(2.0, (max(elevations) - baseline) * 0.12)
    axis.set_ylim(baseline - pad * 0.15, max(elevations) + pad)
    axis.grid(linestyle=":", color="#CBD5E1")
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)


def _draw_pace_trend(axis, summary: RunSummary) -> None:
    axis.set_facecolor("#F8FAFC")
    cursor = 0.0
    xs: list[float] = []
    ys: list[float] = []
    for split in summary.splits:
        if split.pace_s_per_km is not None:
            xs.append(cursor + split.distance_km / 2.0)
            ys.append(split.pace_s_per_km / 60.0)
        cursor += split.distance_km
    if len(xs) < 1:
        axis.text(0.5, 0.5, "No elevation data", ha="center", va="center", transform=axis.transAxes)
        axis.set_axis_off()
        return
    axis.plot(xs, ys, color="#0F766E", marker="o", linewidth=1.6)
    axis.set_title("Pace trend", loc="left", color="#0F172A")
    axis.set_xlabel("Distance (km)")
    axis.set_ylabel("Pace (min/km)")
    axis.grid(linestyle=":", color="#CBD5E1")
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)


def _elevation_profile(points: list[TrackPoint]) -> tuple[list[float], list[float]]:
    distances: list[float] = []
    elevations: list[float] = []
    cursor = 0.0
    previous: TrackPoint | None = None
    for point in points:
        if previous is not None:
            cursor += haversine_km(previous.lat, previous.lon, point.lat, point.lon)
        if point.elevation_m is not None:
            distances.append(cursor)
            elevations.append(point.elevation_m)
        previous = point
    return distances, elevations
