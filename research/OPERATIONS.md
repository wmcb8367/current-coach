# Continuing research operations

## Daily computation — 04:00 America/Los_Angeles

Keep the existing private worker schedule, not a new15-minute polling loop.
The installed runner captures Long Beach environmental evidence, including
quality-screened radar and an explicitly unrouted USGS discharge diagnostic;
claims authorized scoped tuning jobs; performs local-day phase/vector research
for **all enabled venues**; scores frozen Long Beach nowcasts; writes an allowlisted
private result ledger; and regenerates the private living-paper appendix/PDF.
No raw observations or credentials enter public Actions or the public repository.

The original7-day tuning experiments remain intact. Separate365-day-history
shadow research experiments retain a longer learning window across four venues.
They require10 training/test days and40 test readings before even a review gate,
and the worker explicitly marks this research track not deployable. Historical
observations without a pre-existing forecast archive cannot be promoted to
prospective evidence by downloading forecasts later.

The legacy primary evaluator still uses UTC-day screening and is **not** the
strict previous-evening research benchmark. An added guard blocks its review flag
when UTC midnight splits a local outing. The new research diagnostic groups
venue-local days. `transfer.py` enforces previous-evening feature availability
and observation availability, but real transfer scoring is blocked until compatible
measurement strata and receipt-time metadata are available. Do not claim that
all protocol upgrades are already implemented in the legacy production gate.

## Weekly scientific review — Monday05:00 Pacific

A separate30-minute bounded review reads the ledger, checks sensor/worker health,
executes one justified experiment, records negative/inconclusive results, updates
the private paper, and proposes tested code/method changes. If data are insufficient,
it works on the highest-value pipeline/physics test and suggests one useful
measurement contrast. Monthly paper snapshots and quarterly milestone audits
are part of this review, not additional daily noise.

Exact host paths and automation IDs are private deployment details. The weekly
instructions live beside the private runner; they use the exposed read tool
before its execution/process tools and include an initialization preflight so a missing file tool
cannot masquerade as completed research. A failed preflight is a visible blocker.

## Result lifecycle

`research.ledger.record` stores only allowlisted metadata/results—no worker lease,
raw rows, contributor IDs or coordinates. Source records remain in the existing
scoped backend, whose snapshots expire after7days except active deployments.
A365-day query window does not extend raw-snapshot retention or override deletion.
Metrics must be marked stale/rebuilt after source/consent changes; the publication
release must review historical aggregates as well. Ledger hashes alone are not
a public reproducibility dataset.

Private `paper-latest.md` combines the versioned methods draft with a generated
results appendix, including separately recorded controlled experiments and negative
results. Public methods changes are reviewed in GitHub. Neither the
routine nor research PR automatically publishes the paper or changes app maps.
The private worker's version manifest records code/registry hashes; installation
and rollback retain the prior wheel and runner.

## Each meaningful experiment

1. Identify registered hypothesis/version and pre-observation cutoff.
2. Verify source/data availability, units, datum, depth and quality.
3. Freeze comparison, seeds, common coverage, selection/test blocks and code.
4. Execute and save output hashes, failures, compute cost and numerical checks.
5. Report effect size, independent sample count, uncertainty and regressions.
6. Update ledger, paper limitations and next test, even for a negative result.
7. Only propose deployment after separate scientific and implementation review.

## Near-term engineering backlog

- Backend snapshots should expose original receipt and current-revision
  availability timestamps, quality flags and measurement-object metadata.
- Strict operational forecast-lead evaluation must replace the legacy UTC-day
  production screening gate before claiming previous-evening skill.
- Archive raw production grid, forcing and solver fields at issuance; the new
  optional `diagnostic_dir` hook supports this, but nightly workflow upload/storage
  policy is not yet wired. Reconstruction retrieved later is a hindcast diagnostic.
- Review existing Miami wetting/drying/nesting PR#13; no silent merge or duplicate.
- Verify connected downstream hydrology and a live regional3D forecast endpoint.
