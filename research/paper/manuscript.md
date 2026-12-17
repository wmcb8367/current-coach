# Learning transferable sailing-venue current forecasts from sparse drift measurements

**Living research manuscript — protocol/development draft, 16 December 2026.**
Not submitted, peer reviewed or a claim of world-leading accuracy. Authorship,
participant/data release and venue-specific results require review before publication.

## Abstract

We propose a physics-guided, multi-venue research program for operational coastal
current prediction using sparse recreational-sailing drift observations and
independent environmental data. The central problem is distinguishing numerical
and forcing errors from timing/amplitude errors, unresolved surface processes
and measurement-object motion. Evaluation separates previous-evening forecasts,
same-day nowcasts and diagnostic hindcasts. A forward, venue-local day-block
protocol compares local calibration with leave-one-venue-out transfer and
reports uncertainty and coverage. This draft specifies methods and executable
controls; prospective multi-season performance is not yet established.

## 1. Introduction

Sailing decisions depend on current direction, magnitude, spatial gradients and
timing at scales smaller than many regional ocean models resolve. Tide height
is easier to observe than current, but correct elevation does not establish
correct transport. Sparse opportunistic drifts can improve local predictions,
yet may confound tidal phase, wind, object leeway and spatial movement. This
program asks which errors can be corrected locally, which require better
physics/forcing, and which learned priors transfer between venues.

## 2. Research questions

RQ1: Does weak predicted current arise from offshore forcing, geometry,
postprocessing, surface/depth mismatch or unresolved processes?
RQ2: Can phase, amplitude and ellipse corrections be identified separately?
RQ3: How much prospective skill comes from same-day observations versus
persistent venue parameters?
RQ4: When do pooled physical priors help a new venue, and when do they harm it?
RQ5: Which additional measurements most efficiently reduce uncertainty?

## 3. Data and observation model

The observation equation distinguishes Eulerian current at instrument depth,
wave Stokes drift, object leeway and measurement error. Current Coach drift
records are normalized to east/north velocity at interval midpoints; where full
tracks become available, use trajectory/time integration. Duration-based GPS
uncertainty is a starting model requiring empirical calibration. Unknown drifter
classes are explicitly stratified. Environmental observations include tidal
levels, wind/pressure, HF radar, discharge, waves, bathymetry and prospective
regional ocean products subject to verified coverage and availability.

The target data contract requires receipt and revision times. Legacy measurement
snapshots do not yet expose all of this metadata; strict transfer evaluation is
blocked until they do. No historical measurement or revised forecast may be
silently substituted for information available at forecast issuance.
Private participant observations remain outside the public repository; aggregate
publication and data sharing require release review.

## 4. Models and experiments

The current physical core is a depth-averaged shallow-water model with C-grid
numerics, tidal and weather boundary forcing, wind stress, bottom friction,
Coriolis, advection and optional river inflow. Its limitations include coarse
entrance geometry, minimum-depth treatment, absence of density structure and
empirical surface correction. See `../PHYSICS-AUDIT.md` for exact audited behavior.

The registered experiments isolate observation bias, phase/amplitude/rotation,
boundary transport, grid/geometry, constituent filtering/spin-up, stratification,
wind history, hydrology, waves/ocean forcing, map processing, transfer and
uncertainty. Synthetic tests validate mechanisms and numerics; they do not
identify the cause of a particular venue error. Factorial comparisons use
matched inputs and explicit control runs. A more elaborate model earns adoption
through independent predictive improvement, not plausible narrative alone.

## 5. Evaluation and statistical analysis

Primary endpoint is equal-local-day-weight vector RMSE on frozen forecasts.
Secondary endpoints include speed bias, P90 error, direction above a predeclared
speed threshold, reversal/slack timing, spatial gradients and uncertainty
reliability. Paired day/event block bootstrap avoids treating repeated drifts as
independent replications. Forward nested selection precedes a locked prospective
benchmark. Entire venues, seasons, weather events and spatial sectors form
secondary tests. Missingness and coverage are reported alongside skill.

Cross-venue experiments compare untuned, target-only, pooled-unadapted and
pooled-plus-local models at matched training budgets. Compatible physical features
and observation semantics are prerequisites. Source observations and forecasts
must be available before each target cutoff. Software/QA lessons can transfer
before numerical coefficients; local tidal geometry and phase remain local.

## 6. Results

Public results here are limited to explicitly synthetic or release-reviewed
external-source experiments. Private operational results are generated into the
private living-paper appendix from the evidence ledger. They are not automatically
published. No multi-season or world-ranking conclusion is supported at this stage.

Initial controlled boundary/geometry runs are reproducible with
`python -m currentmodel.research.benchmarks`. Their purpose is to distinguish
water-level fit from transport sensitivity, not to calibrate Long Beach.

A second synthetic experiment (`research.design`) examines temporal sampling of
four tidal constituents and a local inertial oscillator. With normalized design
columns, a month at one fixed solar hour is rank deficient. The tested varied-hour
monthly design has condition number about 10, compared with about 94 for repeated
two-hour daily windows. This is an idealized identifiability diagnostic, not an
accuracy forecast, a power calculation, or a universal minimum sampling schedule.

## 7. Discussion and limitations

Sparse midday observations cannot identify all tidal constituents. Apparent wind
skill can compensate for missing tidal/background flow; correlation is not causal
identification. Surface drifts and depth-averaged models are not the same target.
Finite-resolution masks, shoreline projection, incomplete sensor coverage,
uncertain object windage and observation selection can all alter results. A
small same-day improvement must not be extrapolated to next-day or other-venue
performance. Negative results and failed sources remain part of the record.

## 8. Reproducibility and data availability

Code, protocol, experiment registry and synthetic tests are public. Authorized
observations and account-linked evidence stay private. Each private run records
code/config/data hashes and source availability. Reproducible publication will
require a reviewed dataset or a documented controlled-access replication route,
versioned release, environment lock and independent analysis. See the linked
protocol and source catalog; references are maintained in `references.md`.

## 9. Conclusions

The program is designed to turn opportunistic drifts into falsifiable, cumulative
coastal-current research. Scientific and operational success will be judged by
prospective error, uncertainty, robustness and transfer—not by in-sample fit.
