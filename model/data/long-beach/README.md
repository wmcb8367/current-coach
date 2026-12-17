# Long Beach

Fourth venue, added 15 December 2026. Built nightly by
`.github/workflows/current-models.yml` (matrix entry `long-beach`, 18:20
Pacific).

## The area

Long Beach, California. Box centred on 33.705 N, -118.18 E, 24 km east-west
by 19 km north-south (33.62 to 33.79 N, -118.31 to -118.05 E), 100 m physics
cells, 300 m published map. It holds:

- **San Pedro Bay inside the breakwaters**: the water between the Long Beach,
  Middle and San Pedro breakwaters and the shore, where the 2028 Olympic
  sailing courses are planned, with the four THUMS oil islands (Grissom,
  White, Chaffee, Freeman) in it.
- **Outside the breakwaters**, out about 10 km to the south.
- **The gates**: Angels Gate (Los Angeles) and Queens Gate (Long Beach), and
  the harbour channels behind them.
- **Alamitos Bay** and the Seal Beach shore to the east.

The owner did not name the water; this was taken as the race area. To move
it, change `lat`, `lon`, `width_km` and `height_km` in the workflow entry and
pick the chart cells that overlap the new box from NOAA's catalogue
(`https://charts.noaa.gov/ENCs/ENCProdCat_19115.xml`). BlueTopo tiles are
found by the box on their own.

## Depths: NOAA BlueTopo

Every free source that reaches this water was checked (15 Dec 2026):

| Source | Grid | Over the venue | Data from |
|---|---|---|---|
| **NOAA BlueTopo** (used) | 2 m inside the breakwaters and in the channels, 4 m outside | all of it | NOAA multibeam surveys 2013 and 2018, Port of Long Beach surveys 2020 to 2025, Army Corps channel surveys 2022 to 2026, 2021 lidar; 1975 surveys interpolated in a few places |
| USGS CoNED Southern California topobathy | 1 m | all of it | sources 1930 to 2014, compiled 2016 |
| NOAA CUDEM (NCEI 1/9 arc-second) | about 3 m | none: California tiles stop at 36.75 N | |
| NOAA charts (ENC, 14 cells) | soundings and depth areas | all of it | charted soundings, picked shallow for safety |
| GEBCO 2026 | about 450 m | all of it | mostly older compilations |

BlueTopo beat CoNED, although CoNED's grid is finer, because the model's
cells are 100 m: a 1 m and a 2 m grid give the same cell average, and what
differs is the data under them. BlueTopo is the surveys themselves, kept up
to date (the tiles here were issued between August and November 2026) and
labelled pixel by pixel with the survey they came from; CoNED stops at 2014,
before the Port of Long Beach's recent dredging and deepening. Of the
model's 31,800 water cells, 88% take their depth from surveys made since
2000 (43% 2000 to 2014, 32% 2015 to 2020, 13% 2021 to 2026), 8% from 1900
to 1979 surveys and 4% from NOAA's generalised fill.

Compared with the charts BlueTopo reads 1 to 4 m deeper over most of the
outer bay and more than 4 m deeper in the dredged channels (the charts give
the depth a channel is kept at, the survey what was dredged). GEBCO misses
every channel and the harbour basins.

BlueTopo heights are above NAVD 88; mean sea level is 0.799 m above NAVD 88
at Los Angeles (9410660: MSL 2.028 m, NAVD88 1.229 m on station datum), the
`--bluetopo` value. The charts' datum (MLLW) is 0.861 m below mean sea
level, the `--chart-datum` value. Tiles are fetched from the public AWS
bucket `noaa-ocs-nationalbathymetry-pds` (about 260 MB for this box, kept in
the workflow's cache).

## Settings and why

| Option | Value | Why |
|---|---|---|
| `--dx` | 100 | resolves both gates (5 to 6 cells) and Alamitos Bay's entrance; two days take about 26 minutes on four cores |
| `--max-depth` | 60 | the shelf drops to 600 m in the box's south-west corner; water that deep hardly matters to the race area and would shorten the time step tenfold |
| `--chart-datum` | 0.861 | mean sea level above MLLW at Los Angeles (9410660) |
| `--bluetopo` | 0.799 | mean sea level above NAVD 88 at Los Angeles; turns on BlueTopo depths |
| `--walls` | on | breakwaters and small islands closed cell by cell (below) |
| `--charts` | 14 cells | `US5LGB` BC BD BE BF CC CD CE CF DC DD DE DF (1:12,000 to 1:22,000), `US4CA1FT` and `US4CA1FU` (1:45,000) |
| `--current-stations` | none | NOAA's one prediction here (Queens Gate) is weaker than the model's own tide; nothing to correct towards |

## Breakwaters and islands

A breakwater is 30 to 60 m wide, less than a cell, so a model that samples
depths at cell centres lets the sea pass straight through it. The charts
draw every breakwater, mole and training wall as a shoreline construction,
and every island as a land area. All of them are now closed cell by cell:
every cell a breakwater crosses becomes land (the San Pedro, Middle and Long
Beach breakwaters and the jetties), and every land area under 3 km
across that does not run off the chart's edge is an island (the THUMS
islands, Naples, the port's small islands). Piers, on piles, stay open. A
gap the walls close entirely (a harbour mouth narrower than two cells) is
reopened so no water is cut off from the sea. At 100 m Angels Gate is about
6 cells wide and Queens Gate 5.

## Sensors

`sensors.json` is the manifest from `python -m currentmodel.sensors --lat
33.72 --lon -118.18` (15 Dec 2026): 70 open sensors.

- **Sea level**: Los Angeles (CO-OPS 9410660, also IOC `losa`) and Long
  Beach Fire Boat Pier (9410678).
- **Wind and pressure**: the LA/LB PORTS weather stations at Pier J
  (`prjc1`, 1.5 km), Pier F, Pier 400, Pier S, Angels Gate, Badger Avenue
  Bridge and Berth 161; the Long Beach Channel buoy 46256 (also waves); San
  Pedro buoys 46253 and 46222; Long Beach and Los Alamitos airfields
  (GHCNh, also rain).
- **Rivers** (GloFAS): two cells on the Santa Ana River side, about 50 m3/s
  mean each; GloFAS shows no cell for the Los Angeles or San Gabriel rivers.
- **Current**: none measured in the venue. The LA/LB PORTS current meters
  are not published; the only current station is NOAA's harmonic prediction
  at Queens Gate (`lb0101`, 10.7 m deep), which predicts only weak ebbs, 0.1
  to 0.2 kn. The nearest current-reporting buoy is Topanga (46268), 50 km
  away. The best measured currents for this water are the SCCOOS HF radar
  surface currents (2 km grid), whose older servers were unavailable in the original build environment.
  The NOAA NDBC successor endpoint is now supported by `hfradar.py`; check
  actual quality-filtered coverage and timestamps rather than assuming the
  entire bay is observed.

## Results

See the README's "Eighth round".
