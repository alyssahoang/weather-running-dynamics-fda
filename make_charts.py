"""Draw the README charts (light and dark SVG) from outputs/*.csv.

    python make_charts.py        (run check_heat.py first)
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
THEMES = {
    "light": dict(bg="#ffffff", ink="#191919", soft="#666666", a="#257de0", b="#f47230", mute="#b8bec6"),
    "dark": dict(bg="#0d1117", ink="#efefef", soft="#9c9c9c", a="#338ced", b="#e76624", mute="#565d66"),
}
FONT = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
read = lambda n: pd.read_csv(ROOT / "outputs" / f"{n}.csv")


def txt(x, y, s, t, size=15, color="ink", anchor="start", weight=400):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" stroke="{t["bg"]}" stroke-width="4" paint-order="stroke" fill="{t[color]}">{s}</text>'


def head(t, H, title, sub):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {H}" width="960" height="{H}" font-family="{FONT}" role="img"><title>{title}</title>',
            f'<rect width="960" height="{H}" fill="{t["bg"]}"/>', txt(24, 38, title, t, 22, weight=600), txt(24, 62, sub, t, 15, "soft")]


def line(x1, y1, x2, y2, c, w=1, dash=""):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" stroke-width="{w}"{f" stroke-dasharray={chr(34)}{dash}{chr(34)}" if dash else ""} stroke-linecap="round"/>'


def effect(t):
    d = read("temperature_effect")
    names = {"Temperature only": "Temperature only", "Same speed, distance and climb": "+ speed, distance and climb", "+ place (Asia or Europe)": "+ place", "Only runs in Europe": "Only runs in Europe", "Only runs in Asia": "Only runs in Asia"}
    d = d[d.model.isin(names)].reset_index(drop=True)
    L, T, row, sc = 260, 100, 46, lambda v: 260 + (v + 0.4) / 1.2 * 560
    o = head(t, T + row * len(d) + 44, "The heat effect disappears once I compare runs in the same place", "Extra heartbeats per minute for each degree Celsius. The line is the 95% range")
    o.append(line(sc(0), T - 10, sc(0), T + row * len(d) + 4, t["mute"], 1, "4 4"))
    for i, r in d.iterrows():
        y, c = T + i * row + 16, t["b"] if i < 2 else t["a"]
        o += [txt(L - 14, y + 5, names[r.model], t, 15, "ink", "end"), line(sc(r.low), y, sc(r.high), y, c, 3), f'<circle cx="{sc(r.bpm_per_degree):.1f}" cy="{y}" r="7" fill="{c}" stroke="{t["bg"]}" stroke-width="2"/>',
              txt(sc(r.high) + 14, y + 5, f"{r.bpm_per_degree:.2f}".replace("-", "−"), t, 15, weight=600)]
    o += [txt(sc(v), T + row * len(d) + 26, s, t, 13, "soft", "middle") for v, s in ((-0.4, "−0.4"), (0, "no effect"), (0.4, "0.4"), (0.8, "0.8"))]
    return "\n".join(o + ["</svg>"]) + "\n"


def scatter(t, title=True):
    d = read("runs")
    X, Y = (lambda v: 70 + (v + 8) / 44 * 800), (lambda v: 440 - (v - 115) / 60 * 320)
    o = head(t, 490, "Warm runs happened in Asia and cool runs in Europe", "Each dot is one run: temperature against average heart rate")
    for v in range(120, 171, 10):
        o += [line(70, Y(v), 880, Y(v), t["mute"], 0.5), txt(60, Y(v) + 5, v, t, 13, "soft", "end")]
    o += [txt(X(v), 466, f"{v} °C".replace("-", "−"), t, 13, "soft", "middle") for v in range(-5, 36, 10)]
    o += [f'<circle cx="{X(r.temp):.1f}" cy="{Y(r.hr):.1f}" r="5.5" fill="{t["b" if r.place == "Asia" else "a"]}" fill-opacity="0.75" stroke="{t["bg"]}"/>' for r in d.itertuples()]
    for p, c, x in (("Europe", "a", 24), ("Asia", "b", 124)):
        o += [f'<circle cx="{x + 6}" cy="88" r="6" fill="{t[c]}"/>', txt(x + 20, 93, p, t, 14)]
    return "\n".join(o + ["</svg>"]) + "\n"


def stays(t):
    d, s = read("runs"), read("stays")
    X, Y = (lambda v: 70 + (v - 1) / 132 * 800), (lambda v: 360 - (v - 115) / 60 * 260)
    o = head(t, 400, "Heart rate changed each time the place changed", "Average heart rate of each run, in order. The line is the average of each stay")
    for v in range(120, 171, 10):
        o += [line(70, Y(v), 880, Y(v), t["mute"], 0.5), txt(60, Y(v) + 5, v, t, 13, "soft", "end")]
    o += [f'<circle cx="{X(r.run):.1f}" cy="{Y(r.hr):.1f}" r="4" fill="{t["b" if r.place == "Asia" else "a"]}" fill-opacity="0.45"/>' for r in d.itertuples()]
    for r in s.itertuples():
        c = "b" if r.place == "Asia" else "a"
        o += [line(X(r.first_run), Y(r.hr), X(r.first_run + r.runs - 1), Y(r.hr), t[c], 5), txt(X(r.first_run + (r.runs - 1) / 2), 92 if r.runs > 20 or r.place == "Asia" else 112, f"{r.place} {r.hr:.0f}", t, 14, anchor="middle", weight=600)]
    o.append(txt(475, 388, "Runs in order (1 to 133)", t, 13, "soft", "middle"))
    return "\n".join(o + ["</svg>"]) + "\n"


for name, theme in THEMES.items():
    for k, f in (("effect", effect), ("scatter", scatter), ("stays", stays)):
        (ROOT / "assets" / f"{k}-{name}.svg").write_text(f(theme), encoding="utf8", newline="\n")
