"""CLI text, JSON, chart, and error paths."""

import json
import math
import os
import stat
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from gpx_run_stats.cli import main
from gpx_run_stats.geo import EARTH_RADIUS_KM
from gpx_run_stats.gpx import load_trackpoints
from gpx_run_stats.models import TrackPoint
from gpx_run_stats.stats import summarize
from tests.gpxio import write_gpx

ROOT = Path(__file__).resolve().parents[1]
START = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)


def _sample(tmp_path: Path) -> Path:
    def point(distance_km: float, seconds: float, elevation: float) -> TrackPoint:
        lat = 45.0 + math.degrees(distance_km / EARTH_RADIUS_KM)
        return TrackPoint(lat, 9.0, elevation, START + timedelta(seconds=seconds))

    points: list[TrackPoint] = []
    moment = 0.0
    while moment < 720 - 1e-6:
        fraction = moment / 720
        points.append(point(2.4 * fraction, moment, 50 + 24 * fraction))
        moment += 10
    points.append(point(2.4, 720, 74))
    path = tmp_path / "run.gpx"
    write_gpx(path, points, namespace=False)
    return path


def test_text_summary_includes_partial_split(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = _sample(tmp_path)
    assert main([str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "Distance" in captured.out
    assert "2.40 km" in captured.out
    assert "5:00 /km" in captured.out
    assert "3*" in captured.out
    assert "partial final kilometre" in captured.out


def test_json_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = _sample(tmp_path)
    assert main([str(path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["distance_km"] == pytest.approx(2.4, abs=1e-3)
    assert payload["elapsed_time_s"] == pytest.approx(720, abs=1e-3)
    assert payload["moving_time_s"] == pytest.approx(720, abs=1e-3)
    assert payload["average_pace"] == "5:00"
    assert payload["elevation_gain_m"] == pytest.approx(24, abs=0.1)
    assert [split["km"] for split in payload["splits"]] == [1, 2, 3]
    assert payload["splits"][2]["partial"] is True
    assert payload["splits"][2]["distance_km"] == pytest.approx(0.4, abs=1e-3)
    assert payload["splits"][2]["pace"] == "5:00"


def test_plot_writes_png(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = _sample(tmp_path)
    chart = tmp_path / "nested" / "pace.png"
    assert main([str(path), "--plot", str(chart)]) == 0
    data = chart.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(data) > 1000
    assert "Chart written to" in capsys.readouterr().out


def test_json_and_plot_keep_stdout_as_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = _sample(tmp_path)
    chart = tmp_path / "pace.png"
    assert main([str(path), "--json", "--plot", str(chart)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["distance_km"] == pytest.approx(2.4, abs=1e-3)
    assert chart.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_cli_errors_for_missing_malformed_and_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    missing = tmp_path / "nope.gpx"
    assert main([str(missing)]) == 1
    assert "file not found" in capsys.readouterr().err

    malformed = tmp_path / "bad.gpx"
    malformed.write_text("<gpx>", encoding="utf-8")
    assert main([str(malformed)]) == 1
    assert "malformed XML" in capsys.readouterr().err

    empty = tmp_path / "empty.gpx"
    empty.write_text(
        '<gpx version="1.1"><metadata><name>x</name></metadata></gpx>',
        encoding="utf-8",
    )
    assert main([str(empty)]) == 1
    assert "no usable trackpoints" in capsys.readouterr().err


def test_cli_errors_for_directory_and_unreadable_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    directory = tmp_path / "tracks"
    directory.mkdir()
    assert main([str(directory)]) == 1
    assert "not a file" in capsys.readouterr().err

    locked = tmp_path / "locked.gpx"
    locked.write_text("<gpx></gpx>", encoding="utf-8")
    locked.chmod(stat.S_IWRITE)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("this user can read mode 200 files")
        assert main([str(locked)]) == 1
        assert "cannot read" in capsys.readouterr().err
    finally:
        locked.chmod(stat.S_IRUSR | stat.S_IWUSR)


def test_console_script(tmp_path: Path):
    script = Path(sys.executable).with_name("gpx-run-stats")
    if not script.is_file():
        pytest.skip("console script is not installed next to this interpreter")
    path = _sample(tmp_path)
    completed = subprocess.run(
        [str(script), str(path), "--json"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["average_pace"] == "5:00"


def test_module_entrypoint(tmp_path: Path):
    path = _sample(tmp_path)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["MPLBACKEND"] = "Agg"
    completed = subprocess.run(
        [sys.executable, "-m", "gpx_run_stats", str(path), "--json"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["average_pace"] == "5:00"


def test_sample_run_and_readme_chart():
    sample = ROOT / "examples" / "sample_run.gpx"
    chart = ROOT / "docs" / "sample_pace.png"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert sample.is_file()
    assert "docs/sample_pace.png" in readme
    assert chart.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    summary = summarize(load_trackpoints(sample))
    assert summary.distance_km > 5
    assert summary.splits[-1].partial is True
    assert summary.elapsed_s is not None
    assert summary.moving_s is not None
    assert summary.elapsed_s > summary.moving_s
    assert summary.elevation_gain_m is not None
    assert summary.elevation_gain_m > 0
