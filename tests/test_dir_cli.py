"""CLI coverage for ``--dir`` folder summaries."""

import csv
import io
import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from gpx_run_stats.cli import main
from gpx_run_stats.folder import load_folder
from gpx_run_stats.geo import EARTH_RADIUS_KM
from gpx_run_stats.models import TrackPoint
from gpx_run_stats.render import render_folder_csv, render_folder_text
from tests.gpxio import write_gpx

ROOT = Path(__file__).resolve().parents[1]
START = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)


def _cruise(distance_km: float, seconds: float, start: datetime | None) -> list[TrackPoint]:
    points: list[TrackPoint] = []
    moment = 0.0
    step = 60.0
    while moment < seconds - 1e-9:
        fraction = moment / seconds
        lat = 45.0 + math.degrees((distance_km * fraction) / EARTH_RADIUS_KM)
        stamped = None if start is None else start + timedelta(seconds=moment)
        points.append(TrackPoint(lat, 9.0, 100.0, stamped))
        moment += step
    lat = 45.0 + math.degrees(distance_km / EARTH_RADIUS_KM)
    end = None if start is None else start + timedelta(seconds=seconds)
    points.append(TrackPoint(lat, 9.0, 110.0, end))
    return points


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "runs"
    folder.mkdir()
    write_gpx(folder / "later.gpx", _cruise(1.0, 300, START + timedelta(days=7)), namespace=True)
    write_gpx(folder / "earlier.gpx", _cruise(1.0, 600, START), namespace=False)
    write_gpx(folder / "undated.gpx", _cruise(1.0, 300, None), namespace=False)
    return folder


def test_dir_text_is_chronological(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    folder = _folder(tmp_path)
    assert main(["--dir", str(folder)]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    output = captured.out
    assert output.startswith("Folder summary\n")
    assert "Window          3 runs" in output
    assert output.index("earlier.gpx") < output.index("later.gpx") < output.index("undated.gpx")
    assert "2026-W23" in output
    assert "2026-W24" in output
    assert "Undated" in output
    assert "Run summary" not in output


def test_dir_json_alias_and_explicit_format(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    folder = _folder(tmp_path)
    assert main(["--dir", str(folder), "--json"]) == 0
    via_flag = json.loads(capsys.readouterr().out)
    assert main(["--dir", str(folder), "--format", "json"]) == 0
    via_format = json.loads(capsys.readouterr().out)
    assert main(["--dir", str(folder), "--json", "--format", "json", "--window", "2"]) == 0
    via_both = json.loads(capsys.readouterr().out)

    assert via_flag == via_format
    assert via_flag["window"] == 3
    assert via_both["window"] == 2
    assert [run["file"] for run in via_flag["runs"]] == ["earlier.gpx", "later.gpx", "undated.gpx"]
    assert via_flag["runs"][0]["date"] == "2026-06-01"
    assert via_flag["runs"][2]["date"] is None
    assert via_flag["totals"]["run_count"] == 3
    assert via_both["runs"][1]["rolling_pace_s_per_km"] == pytest.approx(450.0)


def test_dir_csv_and_markdown(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    folder = _folder(tmp_path)
    assert main(["--dir", str(folder), "--format", "csv"]) == 0
    csv_out = capsys.readouterr().out
    table = list(csv.reader(io.StringIO(csv_out)))
    assert table[0][1] == "file"
    assert [row[1] for row in table[1:]] == ["earlier.gpx", "later.gpx", "undated.gpx"]
    assert table[3][0] == ""
    assert table[3][7] == ""

    assert main(["--format", "markdown", "--dir", str(folder), "--window", "1"]) == 0
    markdown = capsys.readouterr().out
    assert "## Weekly mileage" in markdown
    assert "| --- | --- | --- | --- | --- | --- |" in markdown
    assert "undated.gpx" in markdown
    assert "n/a" in markdown


def test_rejects_both_neither_plot_and_format_conflicts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    folder = _folder(tmp_path)
    track = folder / "earlier.gpx"

    assert main([]) == 2
    assert "--dir" in capsys.readouterr().err

    assert main([str(track), "--dir", str(folder)]) == 2
    assert "not both" in capsys.readouterr().err

    assert main(["--dir", str(folder), "--plot", str(tmp_path / "pace.png")]) == 2
    assert "--plot" in capsys.readouterr().err
    assert not (tmp_path / "pace.png").exists()

    assert main(["--dir", str(folder), "--json", "--format", "csv"]) == 2
    csv_err = capsys.readouterr().err
    assert "conflicts" in csv_err
    assert "csv" in csv_err

    assert main(["--json", "--format", "markdown", "--dir", str(folder)]) == 2
    assert "markdown" in capsys.readouterr().err

    assert main([str(track), "--json", "--format", "text"]) == 2
    assert "conflicts" in capsys.readouterr().err

    assert main([str(track), "--format", "csv"]) == 2
    assert "only available with --dir" in capsys.readouterr().err

    assert main([str(track), "--format", "markdown"]) == 2
    assert "only available with --dir" in capsys.readouterr().err


def test_window_must_be_a_positive_integer(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    folder = _folder(tmp_path)
    for value in ("0", "-2", "1.5", "nope"):
        with pytest.raises(SystemExit) as exc:
            main(["--dir", str(folder), "--window", value])
        assert exc.value.code == 2
        assert "positive integer" in capsys.readouterr().err


def test_dir_path_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    missing = tmp_path / "nope"
    assert main(["--dir", str(missing)]) == 1
    assert "folder not found" in capsys.readouterr().err

    track = tmp_path / "one.gpx"
    write_gpx(track, _cruise(1.0, 120, START), namespace=False)
    assert main(["--dir", str(track)]) == 1
    assert "not a folder" in capsys.readouterr().err

    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "readme.txt").write_text("hello", encoding="utf-8")
    assert main(["--dir", str(empty)]) == 1
    assert "no GPX files" in capsys.readouterr().err

    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "broken.gpx").write_text("<gpx>", encoding="utf-8")
    write_gpx(bad / "ok.gpx", _cruise(1.0, 120, START), namespace=False)
    assert main(["--dir", str(bad)]) == 1
    message = capsys.readouterr().err
    assert "broken.gpx" in message
    assert "malformed XML" in message


def test_single_file_format_json_matches_json_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    track = tmp_path / "run.gpx"
    write_gpx(track, _cruise(1.0, 300, START), namespace=False)
    assert main([str(track)]) == 0
    text = capsys.readouterr().out
    assert main([str(track), "--window", "4"]) == 0
    assert capsys.readouterr().out == text
    assert "Run summary" in text
    assert "Folder summary" not in text

    assert main([str(track), "--json"]) == 0
    via_flag = capsys.readouterr().out
    assert main([str(track), "--format", "json"]) == 0
    via_format = capsys.readouterr().out
    assert json.loads(via_flag) == json.loads(via_format)
    assert "splits" in json.loads(via_flag)

    assert main([str(track), "--format", "text"]) == 0
    assert capsys.readouterr().out == text


def test_example_runs_are_the_readme_sample():
    summary = load_folder(ROOT / "examples" / "runs", 3)
    assert [run.filename for run in summary.runs] == [
        "2026-06-01-riverside.gpx",
        "2026-06-03-park.gpx",
        "2026-06-08-canal.gpx",
    ]
    assert [run.date for run in summary.runs] == ["2026-06-01", "2026-06-03", "2026-06-08"]
    assert summary.totals.run_count == 3
    assert summary.totals.distance_km == pytest.approx(15, abs=1e-3)
    assert summary.totals.moving_time_s == pytest.approx(4620)
    assert [week.iso_week for week in summary.weeks] == ["2026-W23", "2026-W24"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert render_folder_text(summary) in readme
    assert render_folder_csv(summary) in readme
    assert "gpx-run-stats --dir examples/runs" in readme
    assert "--window" in readme
    assert "--format csv" in readme
    assert "--format markdown" in readme
