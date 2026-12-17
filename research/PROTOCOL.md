# Preregistered evaluation protocol v1 — 16 December 2026

## 1. What is predicted

Maintain separate tracks, never one pooled leaderboard:

1. **Day-ahead water-current forecast:** forecast fixed at 18:00 venue-local time
   on the preceding day. Score valid times 06:00–18:00 local, and separately the
   full day. Record actual lead in hours. A forecast produced at 21:00 cannot be
   relabelled as an 18:00 forecast. Add a separate as-published-evening track.
2. **Nowcast:** freeze at issuance; score whole drifts starting after issuance at
   0–1, 1–3 and 3–6 hour leads. Never fit the evaluation reading first.
3. **Drifter-motion forecast:** explicitly conditional on object, drogue depth,
   freeboard and operation. Unknown-object GPS drifts are not certified water
   velocity. Stratify unknown objects rather than silently assuming zero windage.
4. **Physics diagnosis/hindcast:** best available observations may drive the run,
   but results never enter the operational forecast leaderboard.

Velocity is east/north in m/s. Display knots and direction **towards true north**.
Wind input may be direction **from**: convert once. Drift prediction should be
averaged along the observed trajectory and measurement interval where tracks
exist; midpoint sampling is the documented approximation otherwise. Compare
surface, drogue-depth, ADCP-bin and depth-mean velocities separately.

## 2. Causal and measurement model

Observed drift = depth-specific Eulerian current + wave Stokes drift + object
leeway + unresolved motion + GPS/processing error. Current contains barotropic
tide, density-driven circulation, wind-driven circulation and coastal/basin
background flow; these terms interact. A residual regression does not uniquely
identify them. Use controlled physical interventions, instrument comparisons,
and natural contrasts (same tide/different wind; same wind/different tide).

GPS error is duration-dependent and potentially correlated; validate uncertainty
with paired repeated drifts and stationary tests. Do not interpret a UI confidence
number as a calibrated variance without documentation. Missing quality is unknown,
not good. Keep exclusion reasons and sensitivity analyses.

## 3. Freeze and provenance

Every run records code commit, dirty-tree status, environment/package versions,
configuration and registry hashes, seed, observation snapshot hash, source URLs,
fetch times, forecast issuance/valid times, spatial/depth support, units, datum,
quality flags, license and output hashes. Preserve failed runs too.

For prospective scoring, both issuance and first captured/available timestamp
must precede the stated forecast cutoff. Source observation availability (including
late sync and revisions) must precede any fit using it. Retrospectively downloaded
historical data can diagnose a mechanism but cannot masquerade as information
available to yesterday's forecast. Archive forecasts at publication, never backdate.
Keep revised gauge data separate from originally received provisional values.

## 4. Independence and selection

- Unit of replication: independent **venue-local outing/day**, not each drift.
  UTC midnight must not split one afternoon into two independent days. Where
  excursions span local midnight, explicit outing IDs supersede calendar dates.
- Forward rolling-origin outer test; fit only data available before the cutoff.
  A blocked inner training split chooses lags, regularization and features.
- Hold out entire spatial sectors, contributors/drifter types, weather events,
  spring/neap regimes and seasons as secondary generalization tests.
- Leave one venue completely out to test transfer. Compare no-transfer and
  transfer at matched target training budgets (0, 1, 3, 10, 30 local days).
- Preserve a locked future benchmark after development. Repeatedly looking at
  the same holdout makes it a development set; log each look and new hypothesis.
- Whole storms and correlated consecutive days may need multi-day blocks. Report
  sensitivity to 1-, 3- and 7-day bootstrap blocks once the archive is long enough.
- Do not tune a shared component on data outside the authorized pool. Unknown
  consent, deleted observations and changed sharing must invalidate dependent
  artifacts before further use. Private historical snapshots require retention
  and deletion lineage; no indefinite automatic raw-copy archive.

## 5. Baselines and metrics

Compare identical observations and coverage: zero current, persistence (if
available before cutoff), current production forecast, tide-only, untuned local
physics, available official/regional forecast, and a simple learned harmonic
baseline when records resolve its constituents. Published tidal predictions are
not measurements. A global model assimilating the validation sensor is not an
independent comparator unless that dependence is disclosed.

Primary: equal-day-weight vector RMSE in knots. Also mean vector error, speed
bias/MAE, east/north bias, P90 error, conditional circular direction MAE, reversal
and slack-time error, along/cross-course flow and spatial-gradient error. Direction
scores require observed AND predicted speed ≥0.1 kn (predeclared), report the
retained denominator and sensitivity to threshold. Missing direction at tiny
model speed is itself a speed failure, not evidence of correct direction.

Report paired block-bootstrap confidence intervals, venue/day counts, duration,
measurement uncertainty, coverage and all exclusions. One day gets no
independence-based confidence interval. Report per-venue skill and worst-regime
regressions; a busy venue must not swamp a sparse one. Probability forecasts need
coverage/reliability and proper scores, not merely small error bars.

## 6. Promotion and stopping

Research is shadow-only. Initial review target (not a universal power calculation):
≥10 independent prospective test days, ≥3 spring/neap or weather regimes, ≥80%
matched coverage, ≥10% relative and ≥0.02 kn absolute vector-RMSE improvement,
paired 95% interval above zero, and no material safety-relevant regime regression.
These thresholds are design targets; estimate required sample size from pilot
block variance before registration of each confirmatory experiment. Insufficient
regime coverage means insufficient evidence even with many readings.

Choose one primary contrast per hypothesis; multiple screening tests use
false-discovery control and are explicitly exploratory. Freeze new prospective
confirmation after selection. Stop or simplify experiments that fail measurement
identifiability, numerical convergence, physical budgets or out-of-sample skill.
Do not rescue failed hypotheses by silently changing their endpoint.

## 7. Transfer rules

Share validated software, physical conservation constraints, QA procedures and
measurement-error models first. Share priors (with uncertainty) for wind response,
roughness or residual memory only among compatible regimes and with leave-venue-out
benefit. Fit geometry, tidal phase/ellipse, entrance exchange, river routing and
bathymetry locally. Never copy Hong Kong return-flow weights into Long Beach as
established truth. Near-zero tidal predictions cannot safely be repaired with an
unbounded scalar gain. Hierarchical partial pooling shrinks data-poor venues to
physical/regime priors, not to the most heavily sampled venue.

Current `transfer.py` implements the conservative coefficient-transfer comparison;
full Bayesian hierarchical hydrodynamic inference is a planned later experiment,
not a claim about existing software.
