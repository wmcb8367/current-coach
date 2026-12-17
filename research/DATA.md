# External-data acquisition and integration

The [machine-readable catalog](sources/catalog.json) distinguishes verified
live data, historical coverage, discovered endpoints and planned adapters.
Every ingestion must retain source, units, time/issue/receipt, quality, datum,
depth, footprint, coverage and redistribution terms. A URL returning HTTP 200
is not proof of current observations or forecast skill.

## Priority order

1. Archive the actual production model's raw grid, boundary forcing, raw
   velocities/levels and final map at issuance. Without these, a weak packed
   vector cannot be traced reliably to geometry, physics or postprocessing.
2. Continue CO-OPS levels/wind/pressure and quality-screened HF radar. Match to
   drifts in space, time and effective depth, with representativeness uncertainty.
3. Collect modern USGS discharge now, but mark it diagnostic-only until river
   network and travel time to the venue are verified. In Long Beach, separately
   investigate Los Angeles River, San Gabriel River/Alamitos Bay connections,
   managed releases, drains and outfalls; Santa Ana influence is a transported
   plume hypothesis, not a direct same-venue river source.
4. Identify a genuinely current SCCOOS/regional 3D forecast. The tested
   `roms_ncst` ERDDAP ends 2022-12-01 despite an accessible endpoint. Preserve it
   for historical research only. Original forecast cycles must be archived.
5. Basin rainfall (gauges + radar), forecast discharge, waves/spectra and
   salinity/temperature profiles after source and route validation.

## Hydrologic routing requirements

A station's distance to the race area is insufficient. Establish watershed
outlet, river network, intervening dams/diversions/tidal reaches, rating curve,
flow direction, travel-time uncertainty and freshwater volume. Convolve upstream
flow with causal routing rather than fitting unrestricted arbitrary lags. Use
observed flow for hindcast diagnosis; only flow forecasts or available upstream
measurements can drive a prospective forecast. Test tide–discharge interaction
and density effects separately from a depth-averaged volume source. Record
managed infrastructure and seasonal operations.

The verified USGS 11087020 stream is above Whittier Narrows, not a mouth gauge.
USGS 11103000 at Long Beach is historical, not a current live feed. Preserve
provisional approval and later revision times. The new collector requests an
explicit recent interval; an unbounded API request can return old records first.

## Venue adaptation

- **Long Beach:** gates/breakwaters, local coastal boundaries, LA/San Gabriel
  catchments, wind shelter, stratification, HF radar footprint.
- **Miami:** multiple tidal cuts, drying flats, canals/managed freshwater,
  Biscayne Bay salinity and shelf current; coordinate with existing PR #13.
- **Cape Canaveral:** inlet/lock state, lagoon/river connectivity, rainfall,
  shelf flow and waves; first establish independent current reference coverage.
- **Hong Kong:** narrow-channel topology, Pearl River plume, monsoon history,
  local tidal streams and heterogeneous measurement objects.

## Missing data and licenses

Missing is not zero. No stale-data carry-forward without an explicit age limit.
Report fetch failure separately from no valid measurements. Follow source
rate limits and licenses; no new paid data or outreach is assumed. Public-domain
source data do not make user tracks public. A final paper needs a data-availability
statement and release-reviewed artifacts, not merely a link to a private ledger.

## Independent harmonic tide boundary comparison

Prioritize FES2014 currents and TPXO harmonic transports as independent P02/P04
comparison arms against the present moving-mean approximation. Their coarse
coastal grids are boundary priors/benchmarks, not a replacement for resolving
harbor geometry or independent validation. Preserve constituent phase, epoch,
nodal correction, depth and transport/velocity units; never divide transport by
an unrelated depth grid without an explicit conservation treatment.

AVISO's official FES2022 release page states that FES2014 currents are delivered
under the standard licence for any purpose; registration and applicable licence
terms still need verification before download/use. The same page treats FES2022
currents differently and must not be read as an unrestricted current-data feed.
TPXO's academic/non-commercial registration is not permission for commercial-app
use. No account registration, licence acceptance, purchase or outreach was made.
