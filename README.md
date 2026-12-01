# Weather and Running – Does heat raise heart rate?

> [!IMPORTANT]
> **My data cannot show it. The effect I reported came from where I ran, not clearly from the heat.**
> - **Across all runs,** each extra degree goes with 0.61 more heartbeats per minute, at the same speed, distance and climb.
> - **Within the same place,** the effect is 0.02 (95% range: −0.20 to 0.23).
> - **Correction:** earlier versions said that heat raises heart rate across 83% of a run. Once place is added, that share falls to 0%.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/effect-dark.svg">
  <img alt="Extra heartbeats per minute for each degree: temperature only 0.39, with speed, distance and climb 0.61, with place 0.02, only runs in Europe −0.01, only runs in Asia 0.16 with a wide range." src="assets/effect-light.svg">
</picture>

**[Analysis script](check_heat.py)** · [Results](outputs) · [Original notebook](notebook/v4_methods.RMD)

## Goal

A runner's heart rate is often higher on warm days. **Is the heat the reason, or does something else change at the same time?**

## Context

- **Data:** 148 of my own runs from Strava (371,196 sensor readings), each joined with the weather at that hour from Open-Meteo.
- **Runs used:** 133. The other 15 are shorter than 2 km.
- **Places:** 65 runs in Asia, with an average of 27 °C, and 68 in Europe, with an average of 6 °C.
- **Place:** the time zone of each run. The analysis uses no other location.

| Term | What it means here |
|---|---|
| **bpm** | Heartbeats per minute |
| **Confounder** | Something that changes together with the cause you study, so the two cannot be separated |
| **Functional data analysis** | Studying a whole curve, such as heart rate during a run, instead of its average |
| **95% range** | The values of the effect that fit the data well |
| **Shuffle test** | Mixing temperatures between runs to see how often chance gives the same result |

## Skills

- **Data collection:** Strava and Open-Meteo through their APIs
- **Causal thinking:** finding a confounder and measuring what it changes
- **Statistics:** regression, shuffle tests and curve analysis
- **Critical review:** withdrawing my own headline

## Tech Stack

![R](https://img.shields.io/badge/R-276DC3?logo=r&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white)
![Strava API](https://img.shields.io/badge/Strava_API-FC4C02?logo=strava&logoColor=white)

## Results

### Temperature and place move together

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/scatter-dark.svg">
  <img alt="Scatter plot of temperature against average heart rate. Runs in Europe are cool with lower heart rates, runs in Asia are warm with higher heart rates, and they overlap only between 13 and 26 degrees." src="assets/scatter-light.svg">
</picture>

- **Place explains 81%** of the differences in temperature.
- **The coolest third** of runs has no run in Asia. The warmest third has one run in Europe.
- **In Europe,** the five runs above 15 °C average 136 bpm, and the eight runs below 0 °C average 143.

### Heart rate follows place

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/stays-dark.svg">
  <img alt="Average heart rate by stay, in order: Asia 149, Europe 139, Asia 147, Europe 134." src="assets/stays-light.svg">
</picture>

Runs in Asia are 15 bpm higher than runs in Europe at the same speed, distance and climb (95% range: 13 to 17). The data cannot say why. Climate, routes, fitness and effort all changed with the place.

### What each control does

| What I compare | Extra bpm per degree | 95% range |
|---|---|---|
| Temperature only | 0.39 | 0.24 to 0.53 |
| + speed, distance and climb | 0.61 | 0.50 to 0.72 |
| + speed, distance, climb and time of day | 0.58 | 0.43 to 0.73 |
| + speed, distance, climb and date | 0.45 | 0.33 to 0.57 |
| **+ speed, distance, climb and place** | **0.02** | **−0.20 to 0.23** |
| + speed, distance, climb and month | −0.11 | −0.42 to 0.20 |

## Recommendation

| Area | Recommended action | Reason |
|---|---|---|
| **Training plans** | Do not set a heart-rate correction per degree from this data | The effect is not separable from place |
| **Next data** | Record runs at different temperatures in the same place | Only that comparison can show the effect of heat |
| **Next data** | Record effort, sleep and device for each run | They may explain the difference between places |
| **Similar projects** | List what else changes with the cause before choosing a method | A complex method does not remove a confounder |

---

## Approach

```mermaid
flowchart LR
    A["<b>148</b> runs<br/>Strava"] --> C["<b>133</b> runs<br/>of 2 km or more"]
    B["Hourly weather<br/>Open-Meteo"] --> C
    C --> D["Effect across<br/>all runs: <b>0.61</b>"]
    C --> E["Where and when<br/>were warm runs?"]
    E --> F["Effect in the<br/>same place: <b>0.02</b>"]
    D --> G["Heat and place<br/>cannot be separated"]
    F --> G
```

### 1. Business understanding

**Goal:** find out whether a runner should adjust heart-rate targets for heat.

- A correction per degree is useful only if heat itself causes the difference.

### 2. Data understanding

- Found 148 runs in two regions, with four stays: Asia, Europe, Asia, Europe.
- Found that warm runs and runs in Asia are almost the same runs.
- Found long pauses: the curves use total time, so stops are part of them.

### 3. Data preparation

- Kept runs of at least 2 km and 15 minutes with heart rate for 90% of the time.
- Joined each run with the weather of its starting hour.
- Put each heart-rate curve on the same scale, from start (0%) to finish (100%).

### 4. Modelling

- Measured the effect of temperature on average heart rate, adding one control at a time.
- Repeated the curve result of the first version, with and without place.
- Shuffled temperatures between all runs, then only between runs in the same place.

### 5. Evaluation

- **Does the first result repeat? Yes.** Temperature is significant in 80% of the run in my simpler version, and 83% in the original.
- **Does it survive place? No.** The share falls to 0%. The same happens with month.
- **Does the shuffle test survive? No.** Between all runs, p = 0.0002. Between runs in the same place, p = 0.26.
- **Can I say heat has no effect? No.** Runs in Asia alone allow any effect from −0.33 to 0.66.
- **Does speed explain it? No.** The effect grows from 0.39 to 0.61 when speed, distance and climb are added.

### 6. Key decisions and trade-offs

| Stage | Decision | Why | Trade-off |
|---|---|---|---|
| Data preparation | **Use the time zone as place** | It separates the regions without using locations | Differences inside a region stay hidden |
| Modelling | **Start with average heart rate** | An effect in bpm per degree is easy to judge | The shape of the curve is ignored |
| Modelling | **Add controls one at a time** | It shows which one changes the result | Several results to read |
| Evaluation | **Shuffle only within the same place** | A shuffle across places repeats the confounder | Less power to find an effect |
| Evaluation | **Publish the withdrawn result** | The way a result fails is useful to others | A less impressive headline |

### 7. What changed my mind

- **I never asked where the warm runs happened.** Curves, permutation tests and topology all had the same blind spot.
- **I reported a share of time (83%) instead of a size.** Neighbouring points of a curve are almost copies, so the share says little.
- **My chart promised a 95% band that was never drawn.** The calculation had failed and the code hid the error.
- **I listed robustness figures that no code in this repo produces.** They are removed.
- **I compared prediction errors (17.9 and 18.3) that came from a bug.** One line turned two of the three curve scores into constants.

### 8. Limitations

> [!WARNING]
> **One runner, two regions.** Place, season, routes and fitness changed together, and this data cannot separate them fully.

- **There is no measure of effort or fitness,** so the gap between places has no confirmed cause.
- **Weather is one value per run,** from the starting hour.
- **Runs of one person are related.** Ranges that allow for this are almost the same (−0.19 to 0.23 with place).
- **The original notebook** contains the withdrawn conclusions. It stops at a missing folder, and I have not repaired it.

## Run it

<details>
<summary>Show the commands</summary>

```bash
pip install numpy pandas
python check_heat.py     # figures used in this README, about a minute
python make_charts.py
```

</details>

## Structure

<details>
<summary>Show the folders</summary>

```text
weather-running-dynamics-fda/
├── check_heat.py     # corrected analysis
├── make_charts.py
├── outputs/          # results used in this README
├── assets/           # charts
├── data/             # runs, sensor readings and weather, without locations
├── scripts/          # data collection from Strava and Open-Meteo
└── notebook/         # first version, kept for reference
```

</details>

Course project for *Functional and Topological Data Analysis*. The corrected analysis was added later.
