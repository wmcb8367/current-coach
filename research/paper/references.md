# References and primary data documentation

Verified/discovered 16 December 2026. Preserve access dates and product versions
in each run; a documentation page is not proof of current data availability.

1. Pawlowicz, R., Beardsley, B., & Lentz, S. (2002). Classical tidal harmonic
   analysis including error estimates in MATLAB using T_TIDE. *Computers &
   Geosciences*, 28(8), 929–937. https://doi.org/10.1016/S0098-3004(02)00013-4
   — harmonic constituent fitting and uncertainty; record length matters.
2. NOAA CO-OPS API: https://api.tidesandcurrents.noaa.gov/api/prod/
   — observations, predictions, datum, units and quality flags.
3. NOAA STOFS: https://www.weather.gov/sti/coastalact_stofs
   — operational water-level/current boundary product context.
4. SCCOOS HF radar: https://sccoos.org/high-frequency-radar/
   and NOAA distribution: https://hfradar.ndbc.noaa.gov/
   — surface-current footprint and quality, not harbor point truth.
5. SCCOOS ROMS: https://sccoos.org/roms-model-output/ and
   https://erddap.sccoos.org/erddap/info/roms_ncst/index.json
   — tested metadata ends 2022-12-01; this endpoint is historical.
6. USGS Water Data APIs: https://api.waterdata.usgs.gov/
   — modern continuous discharge, approval and revision metadata.
7. USGS station 11087020:
   https://waterdata.usgs.gov/monitoring-location/USGS-11087020
   — upstream San Gabriel River, not direct ocean discharge.
8. LA County hydrologic data: https://pw.lacounty.gov/wrd/hydro.cfm
   — rainfall/runoff and managed watershed context; live adapter unverified.
9. NOAA NWPS APIs: https://water.noaa.gov/about/api and NWM retrospective:
   https://registry.opendata.aws/nwm-archive/
   — retrospective simulation must not be relabelled an as-issued forecast.
10. NOAA BlueTopo: https://www.nauticalcharts.noaa.gov/data/bluetopo.html
    — bathymetric survey provenance, uncertainty and vertical reference.
11. NOAA MRMS: https://www.nssl.noaa.gov/projects/mrms/
    — catchment precipitation estimates; not direct discharge.
12. HKO open data: https://www.hko.gov.hk/en/abouthko/opendata_intro.htm
    and GloFAS: https://global-flood.emergency.copernicus.eu/
    — non-US observation and freshwater context, subject to product licensing.

Further literature review is an explicit continuing task: coastal boundary
conditions, tidal ellipses, drifter leeway, baroclinic/internal tides, estuarine
exchange, conservative wetting/drying and hierarchical transfer. Do not add
unread papers as evidence for a specific physical conclusion.
