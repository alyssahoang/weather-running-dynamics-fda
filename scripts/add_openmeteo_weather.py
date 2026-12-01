#!/usr/bin/env python3
import argparse
import ast
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

import pandas as pd
import requests

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY_FIELDS = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "precipitation",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Enrich Strava running activities with Open-Meteo weather by location/date."
    )
    parser.add_argument(
        "--activities-csv",
        default="output/my_strava_running_activities_2024_2025.csv",
        help="Input CSV from strava_export.py",
    )
    parser.add_argument(
        "--output-csv",
        default="output/my_strava_running_weather_2024_2025.csv",
        help="Output join-ready weather CSV",
    )
    parser.add_argument(
        "--pause-seconds",
        type=float,
        default=0.1,
        help="Small delay between API requests",
    )
    return parser.parse_args()


def parse_latlng(value: object) -> Tuple[Optional[float], Optional[float]]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None, None

    text = str(value).strip()
    if not text:
        return None, None

    try:
        parsed = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None, None

    if isinstance(parsed, (list, tuple)) and len(parsed) >= 2:
        try:
            return float(parsed[0]), float(parsed[1])
        except (TypeError, ValueError):
            return None, None

    return None, None


def request_hourly_weather(
    session: requests.Session,
    latitude: float,
    longitude: float,
    day: str,
    pause_seconds: float,
) -> Dict:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": day,
        "end_date": day,
        "hourly": ",".join(HOURLY_FIELDS),
        "timezone": "GMT",
    }

    attempts = 0
    while True:
        attempts += 1
        response = session.get(OPEN_METEO_ARCHIVE_URL, params=params, timeout=30)
        if response.status_code == 429 and attempts < 5:
            time.sleep(2 * attempts)
            continue
        response.raise_for_status()
        time.sleep(max(pause_seconds, 0.0))
        return response.json()


def pick_nearest_hour_index(hourly_times: pd.Series, target_dt: pd.Timestamp) -> Optional[int]:
    if hourly_times.empty:
        return None
    deltas = (hourly_times - target_dt).abs()
    return int(deltas.idxmin())


def value_at(values: object, idx: Optional[int]) -> Optional[float]:
    if idx is None:
        return None
    if not isinstance(values, list):
        return None
    if idx < 0 or idx >= len(values):
        return None
    return values[idx]


def main() -> None:
    args = parse_args()

    activities_path = Path(args.activities_csv)
    output_path = Path(args.output_csv)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(activities_path)
    if "id" not in df.columns or "start_date" not in df.columns or "start_latlng" not in df.columns:
        raise RuntimeError("Input CSV must include columns: id, start_date, start_latlng")

    session = requests.Session()
    cache: Dict[Tuple[float, float, str], Dict] = {}
    rows = []

    total = len(df)
    for i, rec in enumerate(df.to_dict("records"), start=1):
        activity_id = rec.get("id")
        start_date = rec.get("start_date")
        lat, lon = parse_latlng(rec.get("start_latlng"))

        if not start_date:
            rows.append(
                {
                    "activity_id": activity_id,
                    "activity_start_date_utc": None,
                    "weather_time_utc": None,
                    "latitude": lat,
                    "longitude": lon,
                    "temperature_2m_c": None,
                    "relative_humidity_2m_pct": None,
                    "wind_speed_10m_kmh": None,
                    "precipitation_mm": None,
                }
            )
            continue

        start_dt = pd.to_datetime(start_date, utc=True)
        day = start_dt.strftime("%Y-%m-%d")

        if lat is None or lon is None:
            rows.append(
                {
                    "activity_id": activity_id,
                    "activity_start_date_utc": start_dt.isoformat(),
                    "weather_time_utc": None,
                    "latitude": None,
                    "longitude": None,
                    "temperature_2m_c": None,
                    "relative_humidity_2m_pct": None,
                    "wind_speed_10m_kmh": None,
                    "precipitation_mm": None,
                }
            )
            continue

        key = (round(lat, 4), round(lon, 4), day)
        if key not in cache:
            cache[key] = request_hourly_weather(session, lat, lon, day, args.pause_seconds)

        payload = cache[key]
        hourly = payload.get("hourly", {}) if isinstance(payload, dict) else {}
        times = pd.to_datetime(pd.Series(hourly.get("time", [])), utc=True)
        nearest_idx = pick_nearest_hour_index(times, start_dt)

        weather_time = None
        if nearest_idx is not None and nearest_idx < len(times):
            weather_time = times.iloc[nearest_idx].isoformat()

        rows.append(
            {
                "activity_id": activity_id,
                "activity_start_date_utc": start_dt.isoformat(),
                "weather_time_utc": weather_time,
                "latitude": lat,
                "longitude": lon,
                "temperature_2m_c": value_at(hourly.get("temperature_2m"), nearest_idx),
                "relative_humidity_2m_pct": value_at(hourly.get("relative_humidity_2m"), nearest_idx),
                "wind_speed_10m_kmh": value_at(hourly.get("wind_speed_10m"), nearest_idx),
                "precipitation_mm": value_at(hourly.get("precipitation"), nearest_idx),
            }
        )

        if i % 25 == 0 or i == total:
            print(f"Processed weather for {i}/{total} activities")

    weather_df = pd.DataFrame(rows)
    weather_df.to_csv(output_path, index=False)
    print(f"Saved {len(weather_df)} weather rows to {output_path}")


if __name__ == "__main__":
    main()
