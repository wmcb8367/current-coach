# Physics audit and competing explanations

Audited source: `physics.py`, `build.py`, `fields.py`, `stofs.py`, `dayahead.py`,
`publish.py`, `shore.py`, measurements and scoped tuning worker, 16 Dec 2026.
Check the exact run commit before assuming the operational build matches HEAD.

## What the present model actually does

Regular C-grid depth-averaged shallow-water equations; explicit forward/backward
stepping, first-order upwind advection, implicit Manning friction, constant
horizontal viscosity, Coriolis, optional wind stress, optional steady river source.
Wet cells are deepened to a minimum; mainline has no vertical density structure
or wetting/drying. Open edges receive STOFS tide/water levels and (when enabled)
Flather current forcing. Tide-only edge current is approximated by subtracting a
running lunar-day mean from full current: **this is not a harmonic separation**
and can distort diurnal constituents or retain weather/inertial variability.
Weather-level residuals are fitted to a spatial plane; small-scale gradients
are intentionally removed. Wind is one series per venue. Published maps are
coarser than physics and projected along shore near land. The six-hour wind
fraction and return-flow coefficients are additional empirical components,
not resolved vertical physics. Solver river capability is not proof any venue
has a connected discharge feed; current workflow supplies no river arguments.

## Prioritized explanations and discriminating tests

| Mechanism | Why discrepancy is possible | Distinguishing experiment |
|---|---|---|
| Measurement/windage | Object drifts relative to water; GPS noise, boat manoeuvre, true/magnetic conventions, start/end anchors | Paired drogued drifter/boat/ADCP; stationary GPS; compare interval-integrated vectors; predeclare exclusions |
| Offshore current forcing | Correct level does not constrain alongshore transport or pressure gradient sufficiently | Same geometry/level with measured/regional currents vs zero/current boundary; compare gradients, transport and gauges |
| Tide phase vs amplitude/ellipse | Flow can rotate correctly with wrong major/minor axes; one scalar gain inadequate | Frozen lag-only, scalar amplitude, complex rotation/gain, harmonic ellipse and combined arms; prior days only |
| Tidal constituent separation | Short moving-mean removal is not a true tidal filter | Synthetic constituent transfer functions and long-record harmonic fit; retain constituents resolvable by record span |
| Entrance geometry/topology | A few wet cells change exchange area; diagonal-only paths, blocked basins, islands/walls | Physical width/depth cross-sections, wet-cell connectivity; 200/100/50 m and nested refinement; conservation and convergence |
| Bathymetry/datum | Different chart/survey epochs and vertical references alter cross-sections and friction | Provenance map; datum alternatives within uncertainty; survey age/uncertainty ensemble; no arbitrary deepening |
| Surface vs depth mean | Shear, stratification, buoyant plume, internal tide | Surface/drogued/depth-bin pairs; salinity/temperature profiles; 2D vs regional 3D boundary/nesting |
| Wind and history | Spatial shelter, stress, inertia and coastal setup differ from instant downwind fraction | 1/3/6/24/72 h causal kernels; spatial stations; pressure+wind controls; held-out wind-change events |
| Rain/river/outfalls | Freshwater plume, density gradients and lagged discharge; managed gates/pumps | Connected-basin discharge with routing lag; upstream rain as predictor only; wet/dry and gate-release contrasts |
| Waves | Stokes drift, wave-driven setup and nearshore circulation | Directional spectra/buoy observations; Eulerian-vs-Lagrangian comparison; held-out swell events |
| Larger ocean | Coastal pressure gradient, eddies, remote forcing, upwelling/relaxation | HF radar, regional ROMS/RTOFS benchmark; same lead/assimilated-data audit; boundary perturbations |
| Numerics/spin-up | Numerical viscosity, clipped depths, cold start, short memory, boundary reflection | Time-step/grid/spin-up convergence, mass/momentum/energy budgets, restart sensitivity and analytic solutions |
| Map processing | 300 m resampling, shoreline projection, quantization, spatial/temporal interpolation | Raw solver → sampled → shore-adjusted → binary → app round trip on identical points; boundary-aware sampling |
| Sampling confounding | Changing position with time can look like rotation; midday-only data aliases tide | Repeat fixed stations plus reciprocal transects; compare common locations and phase bins |

## Controlled experiments must not overclaim

`research.benchmarks` holds a synthetic basin geometry fixed while varying
boundary current, entrance width, grid and roughness. It demonstrates sensitivity,
not the cause in Long Beach. The clamped vs zero-current Flather control separates
boundary formulation from adding an external current. Compare **spatial level
fields and transport**, not only mean elevation RMS. Finer grids need enough
spin-up and equal physical geometry; changed wet-cell widths must be reported.

A full-resolution Long Beach convergence experiment requires the actual solver
grid, raw velocity/height fields and boundary forcing from the production build.
Current packed maps alone cannot reconstruct these. Archive diagnostic build
artifacts before claiming this experiment is executed.

## Existing related work

[PR #13](https://github.com/wmcb8367/current-coach/pull/13) proposes Miami
wetting/drying, BlueTopo, a 50 m nest and finer published maps. It is not merged
as of this audit. Review its conservation tests and observational validation as
part of the geometry experiment; do not duplicate it or assume published maps
already use it. Modeled current increases in that PR are not measured skill.

## Additional audit findings

- The chart reader warned that 14 chart update files were not applied during
  the reconstruction: base-cell geometry is used. BlueTopo improves depths but
  does not automatically update breakwater/topology geometry. Treat chart-update
  support and survey epochs as a distinct geometry uncertainty.
- Steady wind plus a rotating current does not uniquely prove tidal forcing.
  Free inertial motion also rotates clockwise in the Northern Hemisphere; at
  Long Beach its period is about 21.6 hours. A two-hour arc cannot reliably
  distinguish that from a mixed tidal/background vector. Test phase coherence
  across different days/tidal phases and prior wind conditions (P06).
- An order-of-magnitude geostrophic balance at Long Beach puts a 0.25 kn current
  near a 1 cm sea-level difference over 10 km. This is an illustration, not a
  local balance diagnosis; friction/acceleration matter. It explains why small
  spatial-gradient errors can matter even when absolute gauge heights look good.
