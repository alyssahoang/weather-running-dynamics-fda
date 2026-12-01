# Strava + Open-Meteo Data Collection Documentation

## 1. Purpose
This project collects running activity data from Strava (for 2024-2025) and enriches each run with weather conditions from Open-Meteo.

The pipeline produces three join-ready datasets:
1. Running activity summary (one row per activity)
2. Running activity streams (many rows per activity, point-by-point)
3. Running weather table (one row per activity, keyed by `activity_id`)

## 2. Data Sources

### Strava API
- Endpoint: `GET /api/v3/athlete/activities`
  - Used to fetch activity metadata with pagination.
- Endpoint: `GET /api/v3/activities/{id}/streams`
  - Used to fetch stream-level timeseries data (`time`, `distance`, `altitude`, `heartrate`, `velocity_smooth`, `latlng`).
- OAuth token endpoint: `POST /oauth/token`
  - Used to refresh access tokens when needed.

### Open-Meteo Archive API
- Endpoint: `https://archive-api.open-meteo.com/v1/archive`
- Used to fetch historical hourly weather for each running activity location/date.
- Weather metrics collected:
  - `temperature_2m`
  - `relative_humidity_2m`
  - `wind_speed_10m`
  - `precipitation`

## 3. Files and Responsibilities

### `strava_export.py`
Collects Strava running activities and stream data.

Main behavior:
- Pulls activities for selected years (default: `2024 2025`).
- Filters to running activity types (`Run`/`TrailRun`).
- Skips activities with hidden/missing GPS (`start_latlng` not available).
- Exports activity summary CSV and streams CSV.

### `add_openmeteo_weather.py`
Enriches running activities with weather data.

Main behavior:
- Reads running activities CSV.
- Uses each activity's `start_latlng` + `start_date`.
- Requests same-day hourly weather from Open-Meteo.
- Selects nearest hourly weather record to activity start time.
- Exports one weather row per `activity_id`.

## 4. Environment Variables

Required for Strava export:
- `STRAVA_ACCESS_TOKEN`

Optional but recommended (for automatic token refresh in `strava_export.py`):
- `STRAVA_CLIENT_ID`
- `STRAVA_CLIENT_SECRET`
- `STRAVA_REFRESH_TOKEN`

Example (PowerShell):

```powershell
$env:STRAVA_ACCESS_TOKEN="<access_token>"
$env:STRAVA_CLIENT_ID="<client_id>"
$env:STRAVA_CLIENT_SECRET="<client_secret>"
$env:STRAVA_REFRESH_TOKEN="<refresh_token>"
```

## 5. How to Run

### Step 1: Export Strava running data (2024-2025)

```powershell
python strava_export.py --years 2024 2025 --output-dir output
```

Outputs:
- `output/my_strava_running_activities_2024_2025.csv`
- `output/my_strava_running_activity_streams_2024_2025.csv`

### Step 2: Enrich with Open-Meteo weather

```powershell
python add_openmeteo_weather.py --activities-csv output/my_strava_running_activities_2024_2025.csv --output-csv output/my_strava_running_weather_2024_2025.csv
```

Output:
- `output/my_strava_running_weather_2024_2025.csv`

## 6. Output Schemas

### A) Running activities
File: `output/my_strava_running_activities_2024_2025.csv`

Core columns:
- `id` (Strava activity id)
- `name`, `type`, `sport_type`
- `start_date`, `start_date_local`, `timezone`
- `distance`, `moving_time`, `elapsed_time`
- `total_elevation_gain`
- `average_speed`, `max_speed`
- `average_heartrate`, `max_heartrate`
- `kilojoules`, `calories` (if present)
- `location_city`, `location_state`, `location_country`
- `start_latlng`, `end_latlng`
- `map.summary_polyline`

### B) Running streams
File: `output/my_strava_running_activity_streams_2024_2025.csv`

Core columns:
- `activity_id`, `activity_name`, `activity_start_date`
- `activity_location_city`, `activity_location_state`, `activity_location_country`
- `point_index`
- `time_sec`
- `distance_m`
- `elevation_m`
- `heartrate_bpm`
- `speed_mps`
- `pace_sec_per_km`
- `point_lat`, `point_lng`

Notes:
- One activity has many stream rows.
- `pace_sec_per_km` is derived from `speed_mps` as `1000 / speed` when speed > 0.

### C) Running weather
File: `output/my_strava_running_weather_2024_2025.csv`

Core columns:
- `activity_id`
- `activity_start_date_utc`
- `weather_time_utc` (nearest hourly record)
- `latitude`, `longitude`
- `temperature_2m_c`
- `relative_humidity_2m_pct`
- `wind_speed_10m_kmh`
- `precipitation_mm`

## 7. Joins for Analysis

### Join weather to activity summary
Join key:
- `activities.id = weather.activity_id`

### Join streams to weather
Join key:
- `streams.activity_id = weather.activity_id`

### Join streams to activity summary
Join key:
- `streams.activity_id = activities.id`

## 8. Data Quality and Filtering Rules

Current enforced rules:
1. Time window: full years provided in `--years` (currently 2024 and 2025).
2. Activity type: running only (`Run`/`TrailRun`).
3. GPS visibility: activities without valid `start_latlng` are skipped.
4. Weather row completeness: because hidden GPS activities are filtered out, weather rows are expected to be complete.

## 9. Rate Limiting and Reliability

### Strava
- Script handles `429` with retry delay.
- Script attempts one token refresh on `401` if refresh credentials are provided.

### Open-Meteo
- Script retries `429` with incremental waits.
- Simple in-memory cache avoids repeated calls for same rounded coordinate/day combination.

## 10. Troubleshooting

### `Missing STRAVA_ACCESS_TOKEN`
Set token in shell before running `strava_export.py`.

### `401 Unauthorized` from Strava
- Token expired or invalid.
- Set refresh credentials or get a new access token.

### Empty or reduced running dataset
- Activities may be non-running types.
- Hidden GPS runs are intentionally skipped.

### Weather file has null values
- Usually means missing/invalid coordinates in input activities.
- Recheck `start_latlng` in activities CSV.

### `PermissionError` writing CSV
- File is open in Excel/another app.
- Close the file and re-run.
- `strava_export.py` already has fallback timestamped output naming for locked files.

## 11. Reproducibility Checklist

Before rerun:
1. Set Strava env vars in current terminal.
2. Run Strava export script.
3. Run weather enrichment script.
4. Validate row counts:
   - one row per running activity in activities file
   - one row per running activity in weather file
   - many rows per activity in streams file

## 12. Current Standard Commands

```powershell
python strava_export.py --years 2024 2025 --output-dir output
python add_openmeteo_weather.py --activities-csv output/my_strava_running_activities_2024_2025.csv --output-csv output/my_strava_running_weather_2024_2025.csv
```
