"""Does heat raise heart rate, or does the place where the run happened? Writes outputs/*.csv.

Every figure in the README comes from this script. It uses no location other than the time zone of each run.

    python check_heat.py        (numpy and pandas)
"""
from math import erfc, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
OUT.mkdir(exist_ok=True)
GRID = np.linspace(0, 1, 101)
rng = np.random.default_rng(42)
data = lambda n: pd.read_csv(ROOT / "data" / f"my_strava_running_{n}_2024_2025.csv", low_memory=False)

# ---- the same filters as the notebook: at least 2 km, 15 minutes, and a heart-rate stream ------------------------
act, streams, weather = data("activities"), data("activity_streams"), data("weather")
d = act.merge(weather[["activity_id", "temperature_2m_c", "relative_humidity_2m_pct", "wind_speed_10m_kmh"]], left_on="id", right_on="activity_id")
length = streams.groupby("activity_id").time_sec.max()
missing = streams.heartrate_bpm.isna().groupby(streams.activity_id).mean()
d["sec"], d["m"], d["miss"] = d.id.map(length), d.distance, d.id.map(missing)
print(f"runs {len(act)}, readings {len(streams):,}, under 2 km {(d.m < 2000).sum()}, under 15 minutes {(d.sec < 900).sum()}, heart rate mostly missing {(d.miss > 0.1).sum()}")
k = d[(d.sec >= 900) & (d.m >= 2000) & (d.miss <= 0.1)].copy()
k["t0"] = pd.to_datetime(k.start_date)
k = k.sort_values("t0").reset_index(drop=True)
k["run"] = np.arange(1, len(k) + 1)
k["place"] = np.where(k.timezone.str.contains("Europe"), "Europe", "Asia")
k["europe"] = (k.place == "Europe").astype(float)
k["temp"], k["hr"], k["speed"], k["km"], k["climb"] = k.temperature_2m_c, k.average_heartrate, k.average_speed * 3.6, k.distance / 1000, k.total_elevation_gain
local = pd.to_datetime(k.start_date_local)
hour = local.dt.hour + local.dt.minute / 60
k["hcos"], k["hsin"] = np.cos(2 * np.pi * hour / 24), np.sin(2 * np.pi * hour / 24)
k["day"] = (k.t0 - k.t0.min()).dt.total_seconds() / 86400
k["month"] = k.start_date.str[:7]
print(f"runs kept {len(k)}: {k.place.value_counts().to_dict()}")
print(k.groupby("place")[["temp", "hr", "speed", "km"]].mean().round(2))
print("share of temperature differences explained by place: %.2f" % np.corrcoef(k.temp, k.europe)[0, 1] ** 2)
third = pd.qcut(k.temp, 3, labels=["coolest", "middle", "warmest"])
print(pd.crosstab(third, k.place))


def ols(y, X, lag=0):
    X = np.column_stack([np.ones(len(y)), X])
    inv = np.linalg.pinv(X.T @ X)
    b = inv @ X.T @ y
    e = y - X @ b
    if not lag:
        return b, np.sqrt(np.diag(inv) * (e @ e) / (len(y) - np.linalg.matrix_rank(X)))
    u = X * e[:, None]  # Newey-West: errors of neighbouring runs may be related
    S = u.T @ u
    for l in range(1, lag + 1):
        g = (1 - l / (lag + 1)) * (u[l:].T @ u[:-l])
        S += g + g.T
    return b, np.sqrt(np.diag(inv @ S @ inv))


dummies = lambda c: pd.get_dummies(k[c], drop_first=True).astype(float).to_numpy()
load = k[["speed", "km", "climb"]].to_numpy()
tod = k[["hcos", "hsin"]].to_numpy()
day = k[["day"]].to_numpy()
specs = [("Temperature only", np.empty((len(k), 0))), ("Same speed, distance and climb", load), ("+ time of day", np.hstack([load, tod])), ("+ date", np.hstack([load, day])),
         ("+ place (Asia or Europe)", np.hstack([load, k[["europe"]]])), ("+ month", np.hstack([load, dummies("month")]))]
rows = []
for n, C in specs:
    X = np.column_stack([k.temp, C])
    b, s = ols(k.hr.to_numpy(), X)
    _, nw = ols(k.hr.to_numpy(), X, 5)
    rows.append((n, len(k), b[1], b[1] - 1.96 * s[1], b[1] + 1.96 * s[1], b[1] - 1.96 * nw[1], b[1] + 1.96 * nw[1]))
for p in ("Europe", "Asia"):
    i = (k.place == p).to_numpy()
    b, s = ols(k.hr.to_numpy()[i], np.column_stack([k.temp, load])[i])
    rows.append((f"Only runs in {p}", i.sum(), b[1], b[1] - 1.96 * s[1], b[1] + 1.96 * s[1], np.nan, np.nan))
res = pd.DataFrame(rows, columns=["model", "runs", "bpm_per_degree", "low", "high", "low_nw", "high_nw"]).round(3)
res.to_csv(OUT / "temperature_effect.csv", index=False)
print("\n", res.to_string(index=False))

for n, C in (("no controls", np.empty((len(k), 0))), ("same speed, distance and climb", load)):
    b, s = ols(k.hr.to_numpy(), np.column_stack([1 - k.europe, C]))
    print(f"Asia minus Europe, {n}: {b[1]:.1f} bpm [{b[1] - 1.96 * s[1]:.1f}, {b[1] + 1.96 * s[1]:.1f}]")
lo, hi = k[k.place == "Asia"].temp.min(), k[k.place == "Europe"].temp.max()
o = k[(k.temp >= lo) & (k.temp <= hi)]
print(f"runs between {lo} and {hi} degrees, where both places have runs:\n", o.groupby("place")[["temp", "hr"]].agg(["size", "mean"]).round(1))
e = k[k.place == "Europe"]
print("Europe below 0:", e[e.temp < 0].hr.agg(["size", "mean"]).round(1).to_dict(), "above 15:", e[e.temp > 15].hr.agg(["size", "mean"]).round(1).to_dict())
k["stay"] = (k.place != k.place.shift()).cumsum()
stays = k.groupby("stay").agg(place=("place", "first"), runs=("run", "size"), first_run=("run", "min"), hr=("hr", "mean"), temp=("temp", "mean")).round(1)
stays.to_csv(OUT / "stays.csv", index=False)
print("\n", stays)
k[["run", "place", "temp", "hr"]].round(1).to_csv(OUT / "runs.csv", index=False)

# ---- the notebook's curve result: share of the run where temperature is "significant" -----------------------------
Y = np.empty((len(k), len(GRID)))
by = {a: g for a, g in streams.dropna(subset=["heartrate_bpm"]).groupby("activity_id")}
for i, a in enumerate(k.id):
    g = by[a].sort_values("time_sec")
    Y[i] = np.interp(GRID, g.time_sec / g.time_sec.max(), g.heartrate_bpm)


def share(C):
    p = []
    for j in range(len(GRID)):
        b, s = ols(Y[:, j], np.column_stack([k.temp, C]))
        p.append(erfc(abs(b[1] / s[1]) / sqrt(2)))
    o = np.argsort(p)
    ok = np.array(p)[o] <= 0.05 * np.arange(1, len(p) + 1) / len(p)  # Benjamini-Hochberg
    return (np.max(np.nonzero(ok)[0]) + 1 if ok.any() else 0) / len(p)


note = k[["relative_humidity_2m_pct", "wind_speed_10m_kmh", "km", "sec"]].to_numpy()
sh = pd.DataFrame([("As in the notebook", share(note)), ("Place added", share(np.hstack([note, k[["europe"]]]))), ("Month added", share(np.hstack([note, dummies("month")])))], columns=["model", "share_of_run"]).round(3)
sh.to_csv(OUT / "share_significant.csv", index=False)
print("\n", sh.to_string(index=False))

# ---- shuffle temperatures between runs: anywhere, or only between runs in the same place ---------------------------
Z = Y - Y.mean(0)
stat = lambda x, R: (((x - x.mean()) @ R) ** 2).sum()
t = k.temp.to_numpy()
free = sum(stat(rng.permutation(t), Z) >= stat(t, Z) for _ in range(4999))
W = Y - pd.DataFrame(Y).groupby(k.place.to_numpy()).transform("mean").to_numpy()
tw = t - k.groupby("place").temp.transform("mean").to_numpy()


def within(x):
    z = x.copy()
    for p in ("Asia", "Europe"):
        i = np.flatnonzero(k.place.to_numpy() == p)
        z[i] = rng.permutation(z[i])
    return z


inside = sum(stat(within(tw), W) >= stat(tw, W) for _ in range(4999))
perm = pd.DataFrame([("Any runs", (free + 1) / 5000), ("Only runs in the same place", (inside + 1) / 5000)], columns=["shuffled_between", "p_value"])
perm.to_csv(OUT / "shuffle_test.csv", index=False)
print("\n", perm.round(4).to_string(index=False))
