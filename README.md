# gpx-run-stats

[![CI](https://github.com/Svonja06/gpx-run-stats/actions/workflows/ci.yml/badge.svg)](https://github.com/Svonja06/gpx-run-stats/actions/workflows/ci.yml)

`gpx-run-stats` reads a GPX 1.1 running track and prints distance, elapsed and moving time, average pace, elevation gain and loss, and a per-kilometre splits table. `--json` prints the same summary as JSON. `--plot` writes a pace and elevation chart. `--dir` summarizes every GPX file in a folder: per-run stats, ISO-week mileage, and a rolling average pace, as text, JSON, CSV, or Markdown.

## Install

Python 3.11 or newer is required.

With [pipx](https://pipx.pypa.io/):

```bash
pipx install "git+https://github.com/Svonja06/gpx-run-stats.git"
```

With pip:

```bash
pip install "git+https://github.com/Svonja06/gpx-run-stats.git"
```

## Usage

```bash
gpx-run-stats examples/sample_run.gpx
```

```text
Run summary
----------------
Distance        5.25 km
Elapsed time    28:28
Moving time     27:48
Average pace    5:18 /km
Elevation gain  20.0 m
Elevation loss  20.0 m

Per-kilometre splits
Km  Distance  Time      Pace     Elev
--  --------  ----  --------  -------
 1   1.00 km  5:10  5:10 /km  +11.3 m
 2   1.00 km  6:05  6:05 /km   +7.3 m
 3   1.00 km  5:40  5:40 /km   +0.9 m
 4   1.00 km  4:55  4:55 /km   -5.9 m
 5   1.00 km  5:15  5:15 /km  -10.6 m
6*   0.25 km  1:23  5:30 /km   -3.0 m

* partial final kilometre
```

The sample file is a synthetic 5.25 km run. Kilometre 2 includes a 40 second pause, so its pace is slower than the moving pace, and the last row is a partial kilometre.

`--json` prints the same summary for scripts:

```bash
gpx-run-stats examples/sample_run.gpx --json
```

```json
{
  "distance_km": 5.25,
  "elapsed_time_s": 1707.5,
  "moving_time_s": 1667.5,
  "average_pace_s_per_km": 317.6,
  "average_pace": "5:18",
  "elevation_gain_m": 20.0,
  "elevation_loss_m": 20.0,
  "splits": [
    {
      "km": 1,
      "distance_km": 1.0,
      "duration_s": 310.0,
      "pace_s_per_km": 310.0,
      "pace": "5:10",
      "elevation_delta_m": 11.27,
      "partial": false
    },
    {
      "km": 2,
      "distance_km": 1.0,
      "duration_s": 365.0,
      "pace_s_per_km": 365.0,
      "pace": "6:05",
      "elevation_delta_m": 7.35,
      "partial": false
    },
    {
      "km": 3,
      "distance_km": 1.0,
      "duration_s": 340.0,
      "pace_s_per_km": 340.0,
      "pace": "5:40",
      "elevation_delta_m": 0.88,
      "partial": false
    },
    {
      "km": 4,
      "distance_km": 1.0,
      "duration_s": 295.0,
      "pace_s_per_km": 295.0,
      "pace": "4:55",
      "elevation_delta_m": -5.9,
      "partial": false
    },
    {
      "km": 5,
      "distance_km": 1.0,
      "duration_s": 315.0,
      "pace_s_per_km": 315.0,
      "pace": "5:15",
      "elevation_delta_m": -10.62,
      "partial": false
    },
    {
      "km": 6,
      "distance_km": 0.25,
      "duration_s": 82.5,
      "pace_s_per_km": 330.0,
      "pace": "5:30",
      "elevation_delta_m": -2.98,
      "partial": true
    }
  ]
}
```

`--plot` writes a PNG with per-kilometre pace bars and an elevation profile. Matplotlib uses the non-interactive Agg backend, so the command is safe on a machine without a display:

```bash
gpx-run-stats examples/sample_run.gpx --plot pace.png
```

![Per-kilometre pace and elevation for the sample run](docs/sample_pace.png)

## Summarize a folder

`--dir` reads every `.gpx` file directly in a folder (the suffix match is case-insensitive, and subfolders are left alone). The three files under `examples/runs` are synthetic tracks, not recorded activities.

```bash
gpx-run-stats --dir examples/runs
```

```text
Folder summary
----------------
Runs            3
Distance        15.00 km
Moving time     1:17:00
Average pace    5:08 /km
Elevation gain  45.0 m
Window          3 runs

Runs
      Date                      File  Distance  Moving      Pace   Rolling    Elev
----------  ------------------------  --------  ------  --------  --------  ------
2026-06-01  2026-06-01-riverside.gpx   5.00 km   25:00  5:00 /km  5:00 /km  20.0 m
2026-06-03       2026-06-03-park.gpx   4.00 km   22:00  5:30 /km  5:13 /km  10.0 m
2026-06-08      2026-06-08-canal.gpx   6.00 km   30:00  5:00 /km  5:08 /km  15.0 m

Weekly mileage
    Week  Runs  Distance  Moving      Pace    Elev
--------  ----  --------  ------  --------  ------
2026-W23     2   9.00 km   47:00  5:13 /km  30.0 m
2026-W24     1   6.00 km   30:00  5:00 /km  15.0 m
```

`--window` sets how many trailing runs, including the current one, go into the rolling pace. The default is 3. With `--window 2` the 8 June rolling pace is `5:12 /km` instead of `5:08 /km`.

`--json` is an alias for `--format json` on a single file and on a folder. This is the folder document (totals, one run, and one week shown):

```bash
gpx-run-stats --dir examples/runs --json
```

```json
{
  "window": 3,
  "totals": {
    "run_count": 3,
    "distance_km": 15.0,
    "moving_time_s": 4620.0,
    "average_pace_s_per_km": 308.0,
    "average_pace": "5:08",
    "elevation_gain_m": 45.0
  },
  "runs": [
    {
      "date": "2026-06-01",
      "file": "2026-06-01-riverside.gpx",
      "distance_km": 5.0,
      "moving_time_s": 1500.0,
      "average_pace_s_per_km": 300.0,
      "average_pace": "5:00",
      "rolling_pace_s_per_km": 300.0,
      "rolling_pace": "5:00",
      "elevation_gain_m": 20.0,
      "iso_week": "2026-W23"
    }
  ],
  "weeks": [
    {
      "iso_week": "2026-W23",
      "run_count": 2,
      "distance_km": 9.0,
      "moving_time_s": 2820.0,
      "average_pace_s_per_km": 313.3,
      "average_pace": "5:13",
      "elevation_gain_m": 30.0
    }
  ]
}
```

The real document lists every run and every week. `--format json` prints the same JSON. `--json --format json` does too. `--json` together with `--format csv` or `--format markdown` exits with an error.

CSV is one row per run, written with the standard-library `csv` module. Blank cells mean the value is unknown. Pace columns are `MM:SS`.

```bash
gpx-run-stats --dir examples/runs --format csv
```

```text
date,file,distance_km,moving_time_s,average_pace,rolling_pace,elevation_gain_m,iso_week
2026-06-01,2026-06-01-riverside.gpx,5.0000,1500.0,5:00,5:00,20.00,2026-W23
2026-06-03,2026-06-03-park.gpx,4.0000,1320.0,5:30,5:13,10.00,2026-W23
2026-06-08,2026-06-08-canal.gpx,6.0000,1800.0,5:00,5:08,15.00,2026-W24
```

Markdown is a GitHub-Flavored set of tables:

```bash
gpx-run-stats --dir examples/runs --format markdown
```

```markdown
## Weekly mileage

| Week | Runs | Distance | Moving time | Pace | Elevation |
| --- | --- | --- | --- | --- | --- |
| 2026-W23 | 2 | 9.00 km | 47:00 | 5:13 /km | 30.0 m |
| 2026-W24 | 1 | 6.00 km | 30:00 | 5:00 /km | 15.0 m |
```

The same document also has an overall list and a per-run table. `--format csv` and `--format markdown` require `--dir`. `--plot` charts one file, so it cannot be combined with `--dir`.

Pass either a GPX file or `--dir`, not both. A missing folder, a path that is not a folder, or a folder with no `.gpx` files prints a message on stderr and exits with status 1. Files in the folder are read in filename order. A malformed or empty GPX file stops the summary, names that file, and exits with status 1. Later files are not skipped.

## How a run is measured

Distance is the sum of haversine segments between trackpoints, using an Earth radius of 6371 km. Elapsed time is the span from the first timestamp to the last. Moving time leaves out a segment when speed drops below 0.5 m/s or the gap between points is longer than 180 seconds. Duplicate and zero-distance points add no distance and do not divide by zero.

Average pace uses moving time when it is positive, and elapsed time otherwise. Each split is the clock time for that kilometre, so a pause inside the kilometre slows that row. The final row covers whatever distance is left after the last full kilometre and is marked with `*`.

Elevation gain and loss sum the climbs and descents between points that both have an elevation. Missing elevation or timestamps stay blank (`n/a` in the table, `null` in JSON) instead of being treated as zero. A GPX 1.1 document is accepted with or without the standard XML namespace.

A missing or unreadable file, malformed XML, or a GPX document with no usable trackpoints prints a message on stderr and exits with status 1.

## How a folder is summarized

Runs with a timestamp are ordered by the first trackpoint that has one. The date and the ISO week (`YYYY-Www`) come from that timestamp's calendar date, so a run on 31 December 2025 can belong to `2026-W01`. Tracks with no timestamps follow the dated runs, ordered by filename, and are grouped as `Undated`. Ties break by filename. A timestamp without a timezone is ordered as UTC; the printed date is still the date written in the file.

Moving time is the single-run moving time. When the track covered distance but every segment was a pause, elapsed time is used instead, which is the same rule as the single-run average pace. Weekly and overall pace are distance-weighted: the sum of those durations divided by the distance of the timed runs. An untimed run still counts toward the run count, the total distance, and elevation gain.

The rolling pace at each run uses that same weighting over the trailing `--window` runs, including the current one. A window longer than the history uses every run so far. Untimed runs in the window are left out of the average. When the window has no timed run, the rolling pace is `n/a` in text and Markdown, `null` in JSON, and blank in CSV.

Elevation gain is the sum of the gains that were actually recorded. A week or a folder where every run lacks elevation is `n/a` / `null` rather than zero.

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/pytest
```

GitHub Actions runs Ruff and pytest on Python 3.11, 3.12, and 3.13.

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Dusan Svonja.
