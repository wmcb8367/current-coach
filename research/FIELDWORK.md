# Measurements that identify mechanisms

The aim is information per outing, not the largest number of nearly identical
readings. Keep ordinary sailing practical; no dangerous channel transits or
special equipment purchase is assumed.

## Minimum metadata to add to Current Coach

Object/boat or drifter class; drogue present and effective depth; freeboard or
windage class; engine/sails state; start/end fixes and accuracy; track points if
available; timestamp semantics; duration; true/magnetic direction convention;
manual exclusion reason; deployment/retrieval disturbance; optional local wind
and waves; optional water depth/temperature/salinity; outing ID. Hardware identity
should be a private pseudonym. Record units and measurement method for each field.
This is a schema proposal, not an already-shipped app feature.

## High-value sampling designs

- **Fixed-location time series:** repeat 2–3 safe reference areas over strengthening
  flow, slack and reversal; approximately 30–60 min spacing where practical.
  Separate changing position from changing time. A full tidal-cycle campaign is
  much more informative than only race-start hours.
- **Spatial contrast:** repeat inside/outside breakwater and across the race area
  at matched tidal phase, preferably with simultaneous teams. Return to the first
  location to detect temporal drift during a transect.
- **Wind/tide contrast:** similar wind at differing tidal phases, similar tidal
  phase under differing wind, and light wind after a sustained blow. Include
  spring and neap tides and more than one season.
- **Measurement calibration:** paired simultaneous drifts of the usual object and
  a low-windage drogued reference, plus repeated same-object trials. Do not assume
  a coach boat measures the same velocity as a submerged drogue or keelboat.
- **Rain/runoff:** before and after naturally occurring runoff events, with
  discharge and salinity if available. Rain at the marina is not watershed runoff.
- **External reference:** compare with an independently calibrated ADCP or radar
  within its valid spatial/depth footprint. Radar's km-scale hourly average is
  not a truth label for a minute-long drift behind a breakwater.

## Adaptive suggestions, not biased scoring

Daily coverage reports should identify the least-observed phase/location/regime.
Suggest one useful repeat location/time before the outing. Log the selection
policy; do not present a targeted sample as representative of the whole venue.
Use natural tide predictions to schedule observations, but do not equate high
water with slack current. Allow local phase lag and current ellipses.

## Sample size and coverage

Pilot target: 10+ independent days per venue spanning spring/neap and contrasting
winds, then estimate power from day-block variance. Harmonic constituent
identification needs adequate duration AND phase coverage: roughly a fortnight
for major neighboring constituents and often a month or longer for richer fits.
A thousand noon readings cannot resolve missing early/late tidal phases. Near-term
metadata and repeat locations are more valuable than asking for hundreds of
unstructured drifts.

## Synthetic sampling-design check

`python -m currentmodel.research.design --out /private/research/design.json`
compares an intercept plus sine/cosine M2, S2, K1, O1 and local inertial components
at one fixed position. In this idealized design, a month sampled at one identical
solar hour is rank deficient; changing sample hours improves conditioning.
This does not establish a universal required sample count. It shows why varied
times and repeat locations matter more than accumulating redundant readings.
Do not concatenate different venues to manufacture a longer local harmonic record.
