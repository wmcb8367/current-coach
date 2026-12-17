# Initial reproducible mechanism results

16 December 2026. These are synthetic tests, not venue skill claims.

## Boundary transport and geometry

`synthetic-boundary-grid-20261216.json` uses a 6 x 3 km, 10 m deep idealized
basin with a 400 m nominal narrows, common 0.5 m M2 elevation forcing at both
ends, 30 h integration, and diagnostics after hour18. Runs vary one boundary,
resolution, roughness or entrance-width setting at a time.

Compare the **zero-current Flather** and **0.1 m/s harmonic-current Flather**
controls, not just clamped vs Flather. Mean elevation RMS remains close to
0.351 m, while narrows-current RMS changes substantially. Spatial heights and
transport can differ even when spatially averaged height RMS does not. This
establishes sensitivity/non-identifiability, not that a Long Beach boundary is
wrong. The 200/100/50 m grids represent the nominal gap with differing wet-cell
counts; therefore these runs include geometric discretization, not pure numerical
convergence at exactly identical cross-section.

## Existing tidal filter

`filter-response-20261216.json` exercises the actual `fields.edge_flow` on
unit-amplitude known-frequency vectors over72h. In the interior, amplitude ratios
are approximately M2 .984, S2 .951, K1 1.052, O1 .977. A48h non-tidal sinusoid
retains .397 of its amplitude; a96h signal retains .110. Thus this filter is not
pure harmonic tide separation. First/last12h fits show edge distortion; these
short-window phase estimates are descriptive, not tidal-constituent inference.

This effect alone is not evidence for an order-of-magnitude tide-amplitude error.
Test original boundary fields, longer padded windows and constituent-based
alternatives, holding geometry and evaluation periods fixed.

## Reproduction

```sh
PYTHONPATH=model/src python -m currentmodel.research.benchmarks --out /private/benchmark.json
PYTHONPATH=model/src python -m currentmodel.research.filtering --out /private/filter.json
```

Runtime varies by host. Result files preserve configuration, not private drifts.
Raw Long Beach reconstruction and observation comparisons stay in the private
research ledger until a separate publication/data review.
