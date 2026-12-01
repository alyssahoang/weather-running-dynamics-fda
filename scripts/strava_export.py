#!/usr/bin/env python3
import argparse
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import requests

TOKEN_URL = "https://www.strava.com/oauth/token"
ACTIVITIES_URL = "https://www.strava.com/api/v3/athlete/activities"
STREAMS_URL_TEMPLATE = "https://www.strava.com/api/v3/activities/{activity_id}/streams"

ACTIVITY_COLUMNS = [
    "id",
    "name",
    "type",
    "sport_type",
    "start_date",
    "start_date_local",
    "timezone",
    "distance",
    "moving_time",
    "elapsed_time",
    "total_elevation_gain",
    "average_speed",
    "max_speed",
    "average_heartrate",
    "max_heartrate",
    "kilojoules",
    "calories",
    "location_city",
    "location_state",
    "location_country",
    "start_latlng",
    "end_latlng",
    "map.summary_polyline",
]

STREAM_KEYS = ["time", "distance", "altitude", "heartrate", "velocity_smooth", "latlng"]


@dataclass
class AuthConfig:
    client_id: Optional[str]
    client_secret: Optional[str]
    refresh_token: Optional[str]


class StravaClient:
    def __init__(self, access_token: str, auth: AuthConfig):
        self.access_token = access_token
        self.auth = auth
        self.session = requests.Session()

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}

    def _refresh_access_token(self) -> None:
        if not (self.auth.client_id and self.auth.client_secret and self.auth.refresh_token):
            raise RuntimeError(
                "Cannot refresh token. Set STRAVA_CLIENT_ID, STRAVA_CLIENT_SECRET, and STRAVA_REFRESH_TOKEN."
            )

        payload = {
            "client_id": self.auth.client_id,
            "client_secret": self.auth.client_secret,
            "grant_type": "refresh_token",
            "refresh_token": self.auth.refresh_token,
        }
        response = self.session.post(TOKEN_URL, data=payload, timeout=30)
        response.raise_for_status()
        tokens = response.json()

        self.access_token = tokens["access_token"]
        self.auth.refresh_token = tokens.get("refresh_token", self.auth.refresh_token)

        print("Refreshed access token.")
        print(f"New STRAVA_ACCESS_TOKEN={self.access_token}")
        print(f"New STRAVA_REFRESH_TOKEN={self.auth.refresh_token}")

    def request_json(self, method: str, url: str, *, params: Optional[Dict] = None) -> Dict:
        refreshed = False
        retries = 0

        while True:
            response = self.session.request(
                method,
                url,
                headers=self._headers(),
                params=params,
                timeout=30,
            )

            if response.status_code == 401 and not refreshed:
                self._refresh_access_token()
                refreshed = True
                continue

            if response.status_code == 429 and retries < 3:
                wait_seconds = int(response.headers.get("Retry-After", "15"))
                time.sleep(max(wait_seconds, 1))
                retries += 1
                continue

            response.raise_for_status()
            return response.json()


def to_unix_utc(year: int, month: int, day: int, end_of_day: bool = False) -> int:
    hour, minute, second = (23, 59, 59) if end_of_day else (0, 0, 0)
    dt = datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
    return int(dt.timestamp())


def fetch_activities_for_year(client: StravaClient, year: int, per_page: int = 200) -> List[Dict]:
    activities: List[Dict] = []
    after_ts = to_unix_utc(year, 1, 1)
    before_ts = to_unix_utc(year, 12, 31, end_of_day=True)

    page = 1
    while True:
        params = {
            "per_page": per_page,
            "page": page,
            "after": after_ts,
            "before": before_ts,
        }
        batch = client.request_json("GET", ACTIVITIES_URL, params=params)
        if not batch:
            break
        activities.extend(batch)
        page += 1
        time.sleep(0.2)

    return activities


def fetch_activity_streams(client: StravaClient, activity_id: int) -> List[Dict]:
    url = STREAMS_URL_TEMPLATE.format(activity_id=activity_id)
    params = {
        "keys": ",".join(STREAM_KEYS),
        "key_by_type": "true",
    }
    data = client.request_json("GET", url, params=params)

    # API returns a dict keyed by stream type when key_by_type=true.
    if isinstance(data, dict):
        return data
    return {}


def normalize_stream_rows(activity: Dict, stream_map: Dict) -> List[Dict]:
    data_arrays: Dict[str, List] = {}
    for key in STREAM_KEYS:
        stream_obj = stream_map.get(key)
        data_arrays[key] = stream_obj.get("data", []) if isinstance(stream_obj, dict) else []

    n_points = max((len(v) for v in data_arrays.values()), default=0)
    rows: List[Dict] = []

    for idx in range(n_points):
        speed = data_arrays["velocity_smooth"][idx] if idx < len(data_arrays["velocity_smooth"]) else None
        latlng = data_arrays["latlng"][idx] if idx < len(data_arrays["latlng"]) else None
        point_lat = latlng[0] if isinstance(latlng, list) and len(latlng) >= 2 else None
        point_lng = latlng[1] if isinstance(latlng, list) and len(latlng) >= 2 else None
        pace_sec_per_km = None
        if speed and speed > 0:
            pace_sec_per_km = 1000.0 / speed

        rows.append(
            {
                "activity_id": activity.get("id"),
                "activity_name": activity.get("name"),
                "activity_start_date": activity.get("start_date"),
                "activity_location_city": activity.get("location_city"),
                "activity_location_state": activity.get("location_state"),
                "activity_location_country": activity.get("location_country"),
                "point_index": idx,
                "time_sec": data_arrays["time"][idx] if idx < len(data_arrays["time"]) else None,
                "distance_m": data_arrays["distance"][idx] if idx < len(data_arrays["distance"]) else None,
                "elevation_m": data_arrays["altitude"][idx] if idx < len(data_arrays["altitude"]) else None,
                "heartrate_bpm": data_arrays["heartrate"][idx] if idx < len(data_arrays["heartrate"]) else None,
                "speed_mps": speed,
                "pace_sec_per_km": pace_sec_per_km,
                "point_lat": point_lat,
                "point_lng": point_lng,
            }
        )

    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export Strava running activities and streams for selected years.")
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=[2024, 2025],
        help="Target calendar years (UTC), e.g. --years 2024 2025.",
    )
    parser.add_argument("--output-dir", default="output", help="Directory for CSV outputs.")
    parser.add_argument("--per-page", type=int, default=200, help="Activities page size.")
    parser.add_argument(
        "--skip-streams",
        action="store_true",
        help="Skip stream export and only write activity summary CSV.",
    )
    return parser.parse_args()


def write_csv_with_fallback(df: pd.DataFrame, target: Path) -> Path:
    try:
        df.to_csv(target, index=False)
        return target
    except PermissionError:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fallback = target.with_name(f"{target.stem}_{stamp}{target.suffix}")
        df.to_csv(fallback, index=False)
        return fallback


def is_running_activity(activity: Dict) -> bool:
    sport_type = str(activity.get("sport_type", "")).strip().lower()
    activity_type = str(activity.get("type", "")).strip().lower()
    return sport_type in {"run", "trailrun"} or activity_type == "run"


def has_visible_start_gps(activity: Dict) -> bool:
    latlng = activity.get("start_latlng")
    return isinstance(latlng, list) and len(latlng) >= 2 and latlng[0] is not None and latlng[1] is not None


def main() -> None:
    args = parse_args()

    access_token = os.getenv("STRAVA_ACCESS_TOKEN")
    if not access_token:
        raise RuntimeError("Missing STRAVA_ACCESS_TOKEN environment variable.")

    auth = AuthConfig(
        client_id=os.getenv("STRAVA_CLIENT_ID"),
        client_secret=os.getenv("STRAVA_CLIENT_SECRET"),
        refresh_token=os.getenv("STRAVA_REFRESH_TOKEN"),
    )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    client = StravaClient(access_token=access_token, auth=auth)
    all_activities: List[Dict] = []
    for year in sorted(set(args.years)):
        year_activities = fetch_activities_for_year(client, year=year, per_page=args.per_page)
        print(f"Fetched {len(year_activities)} total activities for {year}")
        all_activities.extend(year_activities)

    running_activities = [a for a in all_activities if is_running_activity(a)]
    activities = [a for a in running_activities if has_visible_start_gps(a)]
    hidden_gps_count = len(running_activities) - len(activities)
    print(f"Keeping {len(activities)} running activities with visible GPS from years: {', '.join(map(str, sorted(set(args.years))))}")
    print(f"Skipped {hidden_gps_count} running activities with hidden/missing start GPS")

    df_activities = pd.json_normalize(activities)
    selected = [c for c in ACTIVITY_COLUMNS if c in df_activities.columns]
    if selected:
        df_activities = df_activities[selected].copy()

    years_label = "_".join(str(y) for y in sorted(set(args.years)))
    activities_file = output_dir / f"my_strava_running_activities_{years_label}.csv"
    written_activities_file = write_csv_with_fallback(df_activities, activities_file)
    print(f"Saved {len(df_activities)} activities to {written_activities_file}")

    if args.skip_streams:
        return

    stream_rows: List[Dict] = []
    total = len(activities)
    for i, activity in enumerate(activities, start=1):
        activity_id = activity.get("id")
        if activity_id is None:
            continue

        stream_map = fetch_activity_streams(client, activity_id)
        stream_rows.extend(normalize_stream_rows(activity, stream_map))

        if i % 25 == 0 or i == total:
            print(f"Fetched streams for {i}/{total} activities")

        time.sleep(0.1)

    df_streams = pd.DataFrame(stream_rows)
    streams_file = output_dir / f"my_strava_running_activity_streams_{years_label}.csv"
    written_streams_file = write_csv_with_fallback(df_streams, streams_file)
    print(f"Saved {len(df_streams)} stream rows to {written_streams_file}")


if __name__ == "__main__":
    main()
