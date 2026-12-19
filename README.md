# gpx-run-stats

[![CI](https://github.com/Svonja06/gpx-run-stats/actions/workflows/ci.yml/badge.svg)](https://github.com/Svonja06/gpx-run-stats/actions/workflows/ci.yml)

`gpx-run-stats` reads a GPX 1.1 running track and prints distance, elapsed and moving time, average pace, elevation gain and loss, and a per-kilometre splits table. `--json` prints the same summary as JSON. `--plot` writes a pace and elevation chart.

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

## How a run is measured

Distance is the sum of haversine segments between trackpoints, using an Earth radius of 6371 km. Elapsed time is the span from the first timestamp to the last. Moving time leaves out a segment when speed drops below 0.5 m/s or the gap between points is longer than 180 seconds. Duplicate and zero-distance points add no distance and do not divide by zero.

Average pace uses moving time when it is positive, and elapsed time otherwise. Each split is the clock time for that kilometre, so a pause inside the kilometre slows that row. The final row covers whatever distance is left after the last full kilometre and is marked with `*`.

Elevation gain and loss sum the climbs and descents between points that both have an elevation. Missing elevation or timestamps stay blank (`n/a` in the table, `null` in JSON) instead of being treated as zero. A GPX 1.1 document is accepted with or without the standard XML namespace.

A missing or unreadable file, malformed XML, or a GPX document with no usable trackpoints prints a message on stderr and exits with status 1.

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
