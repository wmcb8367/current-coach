# Versioned current-model tuning

`currentmodel.tuning` is a private-data worker with a public, synthetic-tested implementation. It is separate from map publishing. Never run measurement training in this public repository's Actions, upload private observations, or commit credentials, account identities, fitted private state, or worker output here.

## Experiment contract

A versioned configuration selects `ridge-v1` (robust regularized factor weights) or `kalman-v1` (slow online factor weights), factor model IDs, starting coefficients, recency half-life, training history, minimum training/test days and readings, improvement thresholds, and optional soft radial zones. Adding a different strategy extends `STRATEGIES`, rather than replacing ingestion, consent, or evaluation. Use a new strategy version when changing its behavior.

Each backend experiment fixes venue bounds and configuration. Personal, admin, and community pools have independent snapshots, histories, fitted coefficients, deployments, and permissions; the backend, not this worker, determines membership. All scopes start with configured priors, never another pool's fitted weights.

Example synthetic configuration:

```json
{
  "version": 1,
  "strategy": "ridge-v1",
  "factors": ["physics", "wind"],
  "prior": [1, 0],
  "ridge": 20,
  "half_life_days": 60,
  "history_days": 7,
  "min_train_days": 3,
  "min_test_days": 3,
  "min_test_readings": 20,
  "min_improvement": 0.02,
  "max_daily_regression": 0.2,
  "zones": [],
  "tuner": {}
}
```

The first factor is the fixed baseline for that experiment. Factors may initially be complete model outputs; future provider versions may expose individual physical terms. Zones taper smoothly into global venue weights; they do not transfer learned state across venues. Observations are weighted by contributor/day, recency, and uncertainty. Robust residual weighting and regularization reduce outlier and sparse-data effects. These are hypotheses to evaluate, not guaranteed improvements.

## Honest evaluation

Forward validation fits only earlier UTC days and freezes coefficients for the held-out day. Observations sample forecast files with issuance before the observation, not analysis/reanalysis files. Western venues may issue forecasts after UTC midnight but before sailing. Inputs are hashed and issuance is retained for provenance.

Promotion eligibility requires sufficient held-out data, improvement over baseline, bounded daily regression, spatial-zone data/nonregression, and 80% input coverage. The backend experiment must also accumulate fresh prospective days after configuration creation. Previously promoted strategies are replayed on matched IDs and test days. Historical scores alone cannot immediately promote a newly tuned experiment.

The worker reports eligibility; it never promotes a model. The private backend additionally checks source/consent freshness, experiment hash and unchanged incumbent. Sparse or missing forecast history yields an explicit blocked result, not an invented score. The existing publisher retains ten indexed days, so the pilot uses a seven-day window. The private archive supports longer windows as verified capture history accumulates. The 30-day contribution eligibility rule is separate from training history.

`kalman-v1` exports only slow coefficients: no recent-position residual state, contributor IDs or raw locations in its serving artifact. Spatial zone definitions are intentional operator configuration, not inferred user tracks. Artifacts remain private nevertheless.

## Running

Only a trusted PRIVATE runner should set `CURRENT_TUNING_SERVER` (HTTPS backend origin) and `CURRENT_TUNING_WORKER_TOKEN` (dedicated secret). The worker refuses redirects to avoid forwarding its token. No secrets in command arguments.

```sh
python -m currentmodel.tuning.worker --max-jobs 20
python -m pytest model/tests
```

The private backend provides idempotent ticks, leases, scoped snapshots, private base map reads and result submission. A private workflow pins the full source SHA. No scheduler is installed by this module. Logs contain run IDs and aggregate status only.

## Further iterations

Keep reproducible configuration/data/forecast/code provenance; compare candidates on matched samples, and assess prospective results before promotion. Add richer confidence intervals, independent locked validation cohorts, archive retention, and better coverage diagnostics as data grows. Native app overlay integration, policy administration, and automatic prospective champion/challenger promotion are separate stages; this module does not claim those are deployed.

## Reviewed feature lineage

Only `physics`, `tide`, `global`, and `wind` providers are allowed initially. The existing `wind-memory` blend contains coefficients fitted from private measurements; it is intentionally rejected so personal/community models cannot inherit other users' learned corrections indirectly. Adding a provider requires reviewing its training lineage and updating both validators/tests. Known fixed physical priors and external ocean/weather sources are allowed; fitted Current Coach user corrections are not.


## Archive-backed replay

Publisher manifest entries now carry SHA-256 hashes. The private backend captures blobs and version metadata before rolling publication; the app manifest can expire without deleting the archive. Training jobs marked `archiveRequired` page through private version metadata and fetch content-addressed binaries, checking hashes. A forecast must be both issued and captured before the observed drift. Its own archived grid is used. Later corrections/analyses cannot replace earlier inputs.

Use `python -m currentmodel.tuning.worker --capture-current VENUE` on a private runner to import still-indexed files. This does not backdate capture or recover missing originals. Existing historical measurements cannot be used for honest prospective validation with forecasts captured only today. Keep synthetic tests and implementation public; archive contents, credentials and experiment outputs private. Training history may be configured up to 730 days; storage retention is independent and currently has no automatic deletion. Backend deployment and the archive-enabled flag are required before collection starts.

## Environmental and phase/vector shadow research

The private runner may set `CURRENT_TUNING_RESEARCH_DIR`. Admin Long Beach
jobs then additionally compare unchanged, timing-only, vector-only and
combined corrections for the **untuned** physics and tide providers.
`research.py` requires the same observations for every variant, verifies
archived bytes, requires issuance and capture before each observation, and
loads adjacent UTC-day files when a time offset crosses midnight. Each fit
uses earlier UTC days only, with at least three training days. Gain is
bounded; contributor/day balance and measurement uncertainty limit influence.
These diagnostics are not deployment artifacts and cannot be promoted.

`environment.collect_long_beach` saves timestamped public NOAA responses:
three PORTS wind stations (1/3/6-hour vector windows), two tide gauges and
predictions (same datum), and a bounded HF-radar subset. The NDBC DAP reader
honors packed scales, missing values, number of sites and dilution of
precision. Historical coverage is distinguished from valid latest-hour
coverage. Radar is an independent surface observation, not an astronomical
tidal stream and not evidence for extrapolation through harbour walls.
Gauge residuals are not converted directly into current velocity.

`nowcast.freeze` preserves three-hour prospective wind-persistence candidates
with fixed 2% surface-wind response plus unchanged physics, using only fresh
station observations. These test response windows, not fitted wind gains.
They are separate from day-ahead performance. Scoring requires the **whole**
drift to occur after issue and before expiry and compares identical readings
against the frozen original forecast. An optional
`CURRENT_TUNING_FROZEN_RESIDUAL_DIR` scores an existing residual/phase
experiment without modifying it. Research can run locally without backend
schema changes; its result is attached to the private worker result, with a
private metrics copy for review. No native map is changed by these modules.

External-source failures are recorded, not interpreted as calm water. No
research diagnostic bypasses the existing prospective promotion gates.
