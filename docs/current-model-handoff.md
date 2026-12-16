# Current models: handoff summary

Written 8 December 2026 for an agent picking this work up cold. It covers
everything done on the current models from 23 to 27 November 2026 (no
model work happened between then and this note), what was learned about
how the water moves in Hong Kong, how well it can be predicted, and what is
still open. Code lives in `model/`; the detailed method and every score are
in [`model/README.md`](../model/README.md), section by section ("rounds").
This file is the map; the README is the record.

Throughout, **measured** means scored against real readings or real
instruments, and **hypothesis** means suggested by the data but not
established. Errors are mean vector errors in knots (kn) unless stated.

---

## 1. Where things are

### Code on `main`

| Path | What it is |
| --- | --- |
| `model/` | Python package `currentmodel`: every current model, data readers, scoring, live tuning, day-ahead builds, publishing. `cd model && pip install -e ".[dev,data]" && pytest` (tests need no network). |
| `model/README.md` | Full method and results, newest round first after the reference sections. |
| `model/src/currentmodel/physics.py` | Depth-averaged shallow-water solver on a regular grid (tide at open edges, wind, rivers, friction, Coriolis, advection). Passes 7 textbook cases. |
| `venue.py`, `depths.py`, `shore.py` | Grid and coastline (AWS terrain tiles), depths (GEBCO 2026 via its download API), removing across-shore flow within 600 m of land in published maps. Breakwaters and small islands from the charts are closed cell by cell (`close_barriers`). |
| `bluetopo.py` | NOAA BlueTopo survey depths (US waters, 2 to 16 m tiles on AWS), read without GDAL; CLI `--bluetopo MSL_ABOVE_NAVD88`. |
| `stofs.py`, `fields.py` | NOAA STOFS-2D-Global reader (global currents and levels, AWS bucket `noaa-gestofs-pds`); gridded fields, Flather open edges (`edge_flow`), harmonic fields. |
| `wind.py`, `waves.py` | GFS, ECMWF IFS/AIFS open data, Open-Meteo (incl. past runs), multi-model mean (`forecast_wind`); GFS-Wave. |
| `models.py`, `baseline.py` | Common `velocity(lat, lon, time)` interface, `Blend`, `Subtidal`, `WindDrift`; official Hong Kong tidal streams (`load_hk_tidal_streams`). |
| `live.py` | `LiveTuner` / `LiveModel`: Kalman update of a few weights plus "today's pattern" from recent readings, 3-sigma gate for bad readings, JSON state, `score_live`. |
| `dayahead.py` | Builds tomorrow's current from forecasts issued the evening before (`issued_before`). CLI `python -m currentmodel.dayahead`. |
| `sensors.py`, `tides.py`, `drivers.py` | Tier 2: discover every open sensor near a venue, collect onto an hourly table, gauge residuals, held-out-day driver screening with permutation tests and FDR. |
| `variants.py` | Named Current Coach proprietary variants (`cc-*`), each carrying one idea, scored side by side. |
| `correction.py`, `scoring.py` | Gaussian-process drift correction (too free for few days, see 4.5), `ModelSuite.score` on held-out days. |
| `publish.py` | Packs maps per model per UTC day for the app and uploads to the portal. |
| `.github/workflows/current-models.yml` | Nightly publish: Hong Kong 10:20 UTC, Miami and Cape Canaveral 23:20 UTC, Long Beach 02:20 UTC (18:20 local each). Needs secret `CURRENT_MODELS_UPLOAD_TOKEN`. |
| `CurrentCoach/CurrentModels/`, `docs/current-model-map.md` | The app's **Models** tab (windy-style current map, model selector, 24 h / 7 day validation), gated per account by the server. |

### Pull requests (state on 8 Dec 2026)

| PR | Branch | State | What it holds |
| --- | --- | --- | --- |
| #1 | `claude/project-thread-bc6s3j` | merged | `current-deck` slide tool for readings |
| #2 | `claude/hk-current-model` | merged 25 Nov | the model suite, rounds 1 to 3, live tuning, day-ahead, publish |
| #3 | `claude/current-model-map` | merged 25 Nov | the app's Models tab |
| #5 | `claude/project-thread-ytz0yc` | merged 26 Nov | round 4: sensors, drivers, `cc-*` variants, `wind-memory` published |
| #4 | `claude/chart-depths` | merged 8 Dec | readers for boats' sonar logs (`.sl2/.sl3`, GPX, NMEA) and S-57 charts (`sonarlog.py`, `soundings.py`, `charts.py`) |
| #6 | `claude/project-thread-ytz0yc` | merged 8 Dec | three more variants: `cc-tide-timing`, `cc-coastal-drift`, `cc-boat-windage` |
| #7 | `claude/project-thread-i0p1hi` | merged 8 Dec | Miami venue and Biscayne Bay tide model: `meters.py`, `rtofs.py`, `corrections.py`, Miami nightly entry |
| #8 | `claude/project-thread-2oejn0` | merged 8 Dec | Hong Kong depths from Admiralty chart 937: `model/data/hong-kong/admiralty-937-soundings.csv` |
| #9 | `claude/project-thread-1f8mqf` | merged 8 Dec | this handoff document, `AGENTS.md`, `CLAUDE.md` |
| #11 | `claude/project-thread-g2mf9j` | merged 16 Dec | Long Beach venue, `bluetopo.py`, `--walls` |
| (next) | `claude/project-thread-rws9pz` | open | Stiltsville / Safety Valve: wetting and drying, nested grids, BlueTopo and a 100 m map at Miami |

Everything above is on `main`. Cape Canaveral (third venue, 11 Dec 2026)
is in a pull request from branch `claude/project-thread-awzvqb`; see
section 7b. The Miami nightly
entry (23:20 UTC) runs from `main` from now on.

The backend that serves maps and validation is a separate private repo
(`m2x-ecosystem`, portal route `app/api/current-models/[...path]`); see
`docs/current-model-map.md`.

### Data not in this repo

- **Coach-boat readings** (Hong Kong, 15 to 26 Nov 2026): six CSVs kept
  privately by the owner (app exports and hand logs from Dragon Worlds race
  days). Not committed because this repo is public. All load with
  `currentmodel.load_readings_csv`; `drop_repeats` removes rows duplicated
  across files. Ask the owner for access; do not commit them.
- Figures from each round were shared with the owner, not committed.

---

## 2. What the owner wants

- **Anywhere in the world.** Hong Kong is the first venue, Miami the second,
  Cape Canaveral the third, Long Beach the fourth.
  Every model must build for any box from open data.
- **Several selectable models**, each including different factors (tide,
  wind, rain, depths/physics), and several **named proprietary variants**
  each testing one theory or weighting the data differently.
- **One day ahead is the priority.** Judge work by the prediction made the
  evening before, not by after-the-fact fits.
- **Tunable daily from real measurements, in real time.**
- **Three tiers:** (1) physics on the best bathymetry and sonar possible;
  (2) a big-data layer screening every relevant sensor (tide and current
  gauges, rain, past/present wind, forecasts) for correlations, pulled
  automatically whenever a venue is added; (3) each user's live readings
  tuning their personal copy (timing, local effects). Long run: train own
  models on anonymized user data.
- Constraints given: **no paid depth data, and no outreach** to the Hong Kong
  Hydrographic Office or vendors. Maps are served only behind the app's
  sign-in (never a public bucket), currently to the owner's account only.

---

## 3. Design: one interface, many models

Every model answers `velocity(lat, lon, time)` so models can be swapped,
blended, scored and tuned the same way. Per venue:

- `global`: NOAA STOFS-2D-Global as published (tide, wind, pressure; ~3 km
  mesh in Hong Kong, 100 to 250 m on US coasts).
- `venue-tide` / `venue-weather`: our physics model on the venue's coast and
  depths, open edges driven by STOFS (Flather: level and current), optional
  wind on the surface and rivers.
- Official national tidal streams where published (Hong Kong).
- `WindDrift` (surface water going downwind at a % of wind), `Subtidal`
  (steady drift), blends, live-tuned versions.
- `cc-*` variants (section 4.4), built from the above.

Published nightly for the app (Hong Kong): `day-ahead` (default; physics on
forecasts + wind-following layer), `physics`, `tide`, `global`, `wind`,
`wind-memory`. The simple ones are there on purpose: a model earns its place
only by beating them against readings.

---

## 4. Hong Kong: what we learned

### 4.1 The dataset and its limits

96 readings on 8 days (15 to 26 Nov 2026; 81 on the first 7 days were used
in rounds 1 to 3, 97 in PR #8's longer run), from three sources (coach boat,
second boat, race log), all in a 7 by 5 km race area east of Clear Water Bay
(22.26 to 22.31 N, 114.30 to 114.37 E), **all between about 09:40 and 15:40
local**, in one season (north-east monsoon). Mean measured speed 0.31 kn.
Readings minutes apart at the same spot differ by 0.10 to 0.15 kn: that is
the noise floor. Each day is roughly one weather sample, so the honest sample
size is about 8. Enough to rank a model with one extra weight; not enough to
pick among hundreds of sensor signals.

A reading is a GPS drift of something floating (start fix to end fix). The
drifter type is unknown and not recorded by the app; this matters (4.3).

### 4.2 Mechanisms

| Factor | Finding | Status |
| --- | --- | --- |
| **Wind (last ~6 h)** | The dominant signal. Readings go downwind on every race day (WSW under an easterly, S under a northerly). Best single ingredient. 1.5% of the 6-hour mean wind scored 0.01 to 0.03 kn better than 2%. No turning angle helps (best 0 degrees). Square-law wind, fetch/shelter and depth scaling: no gain. | measured |
| **Wind memory / pile-up** (owner's theory: days of N/NE wind pile water up to the south; when the wind eases it flows back) | `cc-wind-memory` adds the mean wind of the last 3 days scaled by how much it has since eased. Fitted weight is negative on every leave-one-day-out fit (-0.011 to -0.045): return flow against the old wind, ~3% of the old wind once fully eased. 26 Nov (light wind after a week of 15 to 23 kn NE): water ran 0.20 kn toward 66 degrees, against the light wind; error 0.29 to 0.26. Also helped 21 Nov, hurt 18 Nov. Beats `cc-wind` in 81% of day resamples; 26 Nov carries much of the evidence. Independent support: Quarry Bay tide-gauge residuals are explained by 1 to 2 days of N-S wind history and its change. | **hypothesis, supported but not established** |
| **Tide** | In the race area the tidal stream is weak: ~0.03 to 0.1 kn per our physics, consistent with the official streams. Neither tide model, nor the official streams (0.38 to 0.43 kn, worse than no current at 0.36), nor tide timing helps these readings. Mid-day-only sampling means the tide is **not resolved** by this data. | measured for mid-day readings; untested early/late and at springs |
| **Coastal/steady drift** | The global model's steady drift helps a little (0.22 of it, `cc-coastal-drift`, gain 0.004 kn); the physics open edges already carry most of it. | measured, tiny |
| **Sea level / gauges** | Gauge surplus terms (`cc-sea-level`) overfit and make day-ahead worse (0.313). Quarry Bay residual sd 13 cm, mostly slow. | measured |
| **Rain / rivers** | Untestable for current (11 mm in nine days). No effect on gauge residuals. Pearl River mean 7,100 m3/s is in reach via GloFAS. | untested for current |
| **Waves (Stokes drift)**, RTOFS ocean current | No gain. | measured |
| **Bathymetry** | Matters for the tide field: terrain-tile depths (5 m vs ~25 m real) to GEBCO raised race-area tide correlation with the official streams from 0.28 to 0.59; chart 937 to 0.62. Does **not** change reading scores, because those readings are wind-driven. | measured |
| **Spatial variability** | On 23 Nov the south of the course ran 0.7 kn and the north 0.2 kn all day; nothing but same-day readings knew. Live "today's pattern" (reach ~1.5 km, memory ~12 h) captures this; it does **not** carry to the next day. | measured |
| **Channels** | Tathong Channel tide is a quarter to a third of official strength (0.046 vs 0.196 kn) even with charted depths; likely cause GEBCO closes the Lei Yue Mun gap (land at +44 m), plus 200 m cells. Victoria Harbour flow is wrong for the same reasons. | known model fault |

### 4.3 Drifter windage

Boats drift at different shares of the wind: the coach boat's drifter ~0.9%,
the race log's ~1.5%, a second boat 2.6 to over 3% (few readings). Two boats
on the same day: 0.46 vs 0.25 kn mean. How much of the "current" is the
drifter being blown is unknown and decides what the numbers mean for a
keelboat. `cc-boat-windage` learns a share per boat (the start of per-user
models) and is the clearest small gain (0.006 kn). The shared model should be
fitted on water, not windage. **Open: the app should record what is being
timed.**

### 4.4 Scores

Different rounds used different reading sets, so compare within a table.

Rounds 1 and 2, 81 readings, held-out days:

| Model | Error |
| --- | --- |
| official HK tidal streams | 0.38 to 0.43 |
| `venue-tide` (round 1) | 0.39 |
| no current | 0.36 |
| `global` as published | 0.30 |
| `venue-weather`, GEBCO + Flather + wind inside | 0.27 |
| steady drift + wind blend (round 1 best) | 0.23 |
| physics + 2% of 6 h wind, nothing fitted | 0.19 |
| same, tuned live (each reading predicted from earlier ones) | 0.16 |

Round 4 and PR #6 variants, 96 readings. Day ahead = each day predicted with
weights learned on other days. Live = tuned reading by reading.

| Variant | Idea | Day ahead | Live |
| --- | --- | --- | --- |
| no current | | 0.346 | |
| `cc-physics` | physics model | 0.265 | 0.177 |
| `cc-wind` | + wind of last 6 h | 0.228 | 0.165 |
| `cc-wind-memory` | + return flow after a blow eases | 0.219 | 0.162 |
| `cc-wind-memory-turned` | + return turned by Coriolis | 0.226 | 0.163 |
| `cc-sea-level` | + gauge surplus | 0.313 | 0.177 |
| `cc-all` | all of the above | 0.290 | 0.176 |
| `cc-tide-timing` (PR #6) | tide shifted in time | 0.219 | 0.162 |
| `cc-coastal-drift` (PR #6) | + 0.22 of global steady drift | 0.216 | 0.162 |
| `cc-boat-windage` (PR #6) | each boat its own wind share | **0.214** | **0.159** |
| score-weighted ensemble (PR #6) | | 0.218 | |

All gains past `cc-wind-memory` are under 0.01 kn. The leftover error is mostly
day-to-day and place-to-place variation inside the course, not a missing
venue-wide factor.

### 4.5 What did not work

Gaussian-process drift correction (0.28 on held-out days; too many free terms
for few days, should start with 2 or 3 numbers); wind turning angle; quadratic
wind; shelter/fetch; Stokes drift; RTOFS; Manning 0.020 to 0.035 and
viscosity 0.5 to 2 (tide barely changes); tide models as extra ingredients;
official streams as the model; gauge terms; ensembles; carrying freely tuned
weights or today's pattern to the next day.

---

## 5. Predicting a day ahead (the priority)

**Wind forecasts** vs Waglan Island anemometer (2,328 times, Jan 2025 to
Nov 2026), six-hour mean vector error, 1 day ahead: GFS 6.0 kn (off by >10 kn
8.4% of the time), ICON 5.1, IFS 5.0, AIFS 5.0, IFS+AIFS 4.8, IFS+AIFS+GFS
(current default) 4.9, IFS+AIFS+ICON 4.6 (best, 1.3% badly off). GEM, JMA,
CMA ~5.8 to 6.0. AIFS degrades least with lead. Model spread is a weak
warning sign. Same ranking in monsoon months alone.

**Current the evening before** (whole chain rebuilt from forecasts issued by
18:00 local the day before, nothing fitted, 81 readings): GFS wind 0.19,
default mean 0.20, IFS+AIFS 0.22; after the fact 0.19; live on the day 0.16;
no current 0.36. **A day of lead costs nothing measurable.** Seven days cannot
rank wind sources (the gap comes from 18 and 21 Nov, weak current not
following the wind). A 5 kn wind error is ~0.1 kn of current, so wind forecast
error matters mainly on days the forecast is badly wrong. Forecast inputs
issued 1 to 3 evenings ahead score the same as hindcast; 5 evenings ahead 0.26.

**Carrying over:** weights held tight (sd 10% of start) carry fine (0.19);
freely retuned weights hurt (0.22); today's pattern does not carry overnight
at any memory from 12 h to 10 days. On the day, the first reading is predicted
no better than the evening before (0.24); later readings are (0.19 to 0.15).

Bottom line for Hong Kong mid-day racing in the monsoon: **day-ahead error
~0.20 to 0.22 kn against a 0.31 kn mean current and a ~0.1 to 0.15 kn noise
floor**, driven mostly by the wind forecast and the wind-memory return flow;
live readings on the day bring it to ~0.16.

---

## 6. Depth data (Hong Kong)

- GEBCO 2026 (default): in the Hong Kong model area 75% of water cells are
  satellite-gravity estimates, 19% soundings; race area 66% gravity. Lei Yue
  Mun is land.
- No open digital bathymetry for Hong Kong exists. HK ENC (HK$540/yr) and
  C-MAP/Navionics are paid or closed and are **off** by the owner's decision,
  as is contacting the Hydrographic Office.
- No free crowdsourced soundings (NOAA/IHO DCDB returns 0 for Hong Kong).
  Copernicus coastal satellite depths read 23 to 24 m regardless of real depth
  (turbid water): unusable. SYSU_Topo, SDUST2023BCO: coarser than GEBCO.
- **Used:** British Admiralty chart 937 (1960, corrected 1962), free scan at
  the National Library of Australia; Crown copyright expired. 456 soundings
  in the race area, Ninepins, Clear Water Bay, Tathong Channel, Port Shelter
  mouth (PR #8; positions good to 200 to 400 m; depths below MSL = CD + 1.4 m).
  Race area chart median 23.3 m vs GEBCO 20 m. Not yet in the nightly build
  (needs `--depth-logs`).
- Next free routes: chart 938 (same collection, west of the race area); the
  boats' own sounders (readers in PR #4; tide-correct with HKO/Marine
  Department tide).

---

## 7. Miami / Biscayne Bay (PR #7)

Second venue, mainly a test bench with real current meters (NOAA PORTS
ADCPs on the Government Cut approach, 6-minute data since 2023/24). Findings
from a year of meter data: tide is a small part of the current at all three
meters; the best day-ahead predictor is **the meter's own reading the evening
before**; the day's wind adds 4 to 7%; wind memory, sea level, rain and rivers
add nothing there (so the pile-up effect is not universal). A meter 0.6 to
1.6 km away explains about a third of the residual; 44 km away about 5%. Wind
response 0.9 to 2.2% of wind, turned 15 to 40 degrees right.

Biscayne Bay tide (owner's priority there): at 100 m cells the bay tide range
is within ~10% and timing ~20 min of NOAA at 11 stations (Manning 0.032 to
0.040, correlation 0.99); south bay near Elliott Key still 15 to 20% too big
and 45 min early. Cuts reach only 30 to 70% of NOAA's predicted strength (same
under-resolved-channel failure as Tathong), so `corrections.py` fits a gain
and time shift to NOAA predictions per station (600 m fade), roughly halving
the error. The terrain tiles closed Government Cut; NOAA charts now set the
coastline and `venue.open_diagonals` reopens corner-only channels. Nightly
Miami entry at 23:20 UTC.

**Stiltsville and the Safety Valve (16 Dec 2026, `model/README.md` "Ninth
round").** The owner saw the flats and finger channels south of Key Biscayne
drawn the same as Biscayne Channel. Causes, all fixed for Miami: chart depths
blur the 100 to 150 m channels (now NOAA BlueTopo, `--bluetopo -0.272`); the
solver deepened every cell to 2 m (new wetting and drying,
`ShallowWater(drying=True)`, CLI `--drying 0.1`); 100 m cells (new 50 m
nested grid, `--nest`, `fields.NestedField`); maps published at 300 m (now
`--step-m 100`, coastline and shore rule scale with the step). Bottom
roughness retuned to 0.028 so the 11 bay tide stations score as before
(range 6.5%, timing 19 min; south-bay lead halved). Flats now run at about
half the channels' speed. No NOAA current station near the Safety Valve, so
channel speeds are unchecked against measurements. Drying and nests are off
unless asked for; other venues are unchanged.

---

## 7b. Cape Canaveral (third venue, 11 Dec 2026)

Box 28.24 to 28.52 N, -80.76 to -80.44 E (Atlantic south of the Port
Canaveral inlet where Port Canaveral Yacht Club races, the port, and the
Banana River), 150 m cells, 23 free NOAA charts, nightly at 23:20 UTC with
Miami. Settings, chart cells, sensors and how to move the box:
`model/data/cape-canaveral/README.md`; scores in `model/README.md`
("Seventh round"). **No current meter or NOAA current prediction exists
here**, so the current maps are unscored until readings come in; the tide at
Trident Pier is within 10% in range and about 10 minutes of the gauge
(correlation 0.98 with the weather model). Canaveral Lock is closed in the
model (`--closed`), since the charts draw it open.

## 7c. Long Beach (fourth venue, 15 Dec 2026)

Box 33.62 to 33.79 N, -118.31 to -118.05 E (San Pedro Bay inside and outside
the breakwaters, the 2028 Olympic sailing waters, both gates and Alamitos
Bay), 100 m cells, depths from NOAA BlueTopo over 14 NOAA charts, nightly at
02:20 UTC. Breakwaters and the THUMS islands are solid (owner's request).
Settings, the depth-source comparison and sensors:
`model/data/long-beach/README.md`; scores in `model/README.md` ("Eighth
round"). Water level within 4 to 5 cm of both gauges with no timing error;
the tidal current is tiny (0.03 to 0.07 kn in the bay, under 0.2 kn at
Queens Gate), and **no current meter publishes here**, so wind- and
ocean-driven currents are unscored until readings come in (or HF radar
hosts are allowed).

## 8. Open questions and suggested next steps

1. **Drifter type** and windage: record in the app what is being timed.
2. **More days of readings**, especially after wind changes, and readings
   **early and late in the day on spring tides** to test the tide at all.
3. Confirm or reject the **pile-up/return-flow** theory with more days
   (watch for light-wind days after several days of N/NE wind).
4. All earlier pull requests are merged (8 Dec). Next: pass `--depth-logs`
   with the chart 937 file to the Hong Kong nightly build.
5. Live tuning is **not yet in the app or backend**: state is a small JSON
   per venue; the update is short enough to port to Swift.
6. HKO ten-minute wind (Waglan Island) as live wind; run `record_latest` on a
   schedule for latest-only gauges (Tai Miu Wan, Ko Lau Wan, Sha Kiu Tau).
7. Default wind blend: switch to IFS+AIFS+ICON? (Open-Meteo free tier is
   non-commercial; ICON is only reachable through it from the cloud.)
8. Tathong Channel / Victoria Harbour: open Lei Yue Mun, finer cells, read
   chart 938.
9. Physics gaps: one wind series per venue, no river source. Wetting and
   drying exists (`--drying`) but is only used at Miami so far; a 25 m nest
   over Government Cut could replace its NOAA correction.
10. Backend: export of synced drifts (script in the backend repo needs
    `DATABASE_URL`); "all boats" validation may need opt-in before others get
    access.

---

## 9. Practical notes

- Long runs: Hong Kong day-ahead build (48 h at 200 m) ~3 min; 9.5-day
  physics run ~20 min; Miami week ~1 h.
- Data hosts the cloud environment needs: `*.amazonaws.com` (STOFS, GFS,
  RTOFS, terrain tiles, DCDB), `storage.googleapis.com` (ECMWF open data; the
  AWS ECMWF bucket rate-limits), `download.gebco.net`, `api.open-meteo.com`,
  `previous-runs-api.open-meteo.com`, `www.ncei.noaa.gov` (Waglan GHCNh,
  lags ~2 days), `data.weather.gov.hk`, `current.hydro.gov.hk`,
  `tide1.hydro.gov.hk`, `uhslc.soest.hawaii.edu`,
  `www.ioc-sealevelmonitoring.org`, `api.tidesandcurrents.noaa.gov`,
  `flood-api.open-meteo.com`. `nla.gov.au` is blocked in the cloud.
- Conventions: velocities m/s, `u` east `v` north; package directions are
  *towards*, the app stores *from* (`measurements.py` converts); times are
  Unix seconds UTC; a drift sits at the middle of its track and duration.
- Nothing here is for navigation.
