# Cape Canaveral

Third venue, added 11 December 2026. Built nightly by
`.github/workflows/current-models.yml` (matrix entry `cape-canaveral`).

## The area

Box centred on 28.38 N, -80.60 E, 31 km east-west by 32 km north-south
(28.24 to 28.52 N, -80.76 to -80.44 E), 150 m physics cells, 300 m published
map. It holds:

- **The Atlantic south of the Port Canaveral inlet**, off Cape Canaveral and
  Cocoa Beach, out about 15 km. Port Canaveral Yacht Club sets its ocean
  courses here (the Canaveral Cup, "courses in the Atlantic south of the Port
  Canaveral Inlet"), and the Melges 24 ocean events from Merritt Island sail
  out through the port. This was taken as the main race area.
- **Port Canaveral** and its entrance channel.
- **The Banana River** off Merritt Island (Kelly Park, where Indian River
  Yacht Club sails its dinghy regattas) and the eastern Indian River.

The owner did not say which water he meant, so the box covers all three.

### Moving or resizing it

Change `lat`, `lon` (the centre), `width_km` and `height_km` in the
workflow's `cape-canaveral` entry. Then pick the NOAA chart cells that cover
the new box: every cell in NOAA's catalogue
(`https://charts.noaa.gov/ENCs/ENCProdCat_19115.xml`) whose `gml:Polygon`
overlaps it. The ones for the present box, finest first:

- `US5PCV**` (Port Canaveral, 1:12,000 to 1:22,000): `BB BC BD BE CB CC CD
  CE DB DC DD DE EB EC`
- `US5FL6**` (Banana and Indian River, 1:12,000 to 1:22,000): `VF VG WE XE YE`
- `US4FL2**` (1:45,000, fills the gaps): `JG JH KG KH`

Run time grows with the area and falls steeply with cell size: halving
`--dx` costs about eight times as much. The present box takes about 12
minutes for two days on four cores.

## Settings and why

| Option | Value | Why |
|---|---|---|
| `--dx` | 150 | resolves the port and the lagoons without a long run; the ocean is 5 to 20 m deep, so no depth cap is needed |
| `--chart-datum` | 0.572 | mean sea level above MLLW at Trident Pier (8721604): MSL 6.060, MLLW 5.488 m on station datum |
| `--closed` | `28.4092:-80.6330:200` | Canaveral Lock between the port and the Banana River. The charts draw it as open water; left open, the tide poured through it at 3.6 kn and the Banana River took tide it does not have. It is shut except while a boat locks through. |
| `--charts` | 23 cells above | free NOAA charts: depths and coastline |
| `--current-stations` | none | NOAA publishes no tidal current predictions between 27.8 and 29.2 N on this coast |

## Sensors

`sensors.json` is the manifest from `python -m currentmodel.sensors --lat
28.40 --lon -80.58` (11 Dec 2026): 25 open sensors.

- **Sea level**: Trident Pier, Port Canaveral (CO-OPS 8721604, 6-minute,
  also IOC `tpfl`). NOAA tide predictions also at Cocoa Beach 8721649,
  Patrick SFB 8721727, Canova Beach 8721804 and Cape Canaveral TEC3693
  (subordinate: high and low water only, MLLW).
- **Wind and pressure**: Trident Pier (NDBC `trdf1`), Cape Canaveral
  nearshore buoy 41113 (also waves), buoy 41009 20 nm east, Cape Canaveral
  SFS, Patrick SFB, Titusville and Melbourne airports (GHCNh, also rain).
- **Rivers** (GloFAS): St Johns and the lagoon catchments, 120 to 425 m3/s.
- **Current**: none. No CO-OPS current meter (PORTS) and no NDBC ADCP within
  50 km. Buoys 41009 and 41113 report no currents. So the current maps cannot
  yet be scored against measured current here; the coach boat's readings
  will be the first.
