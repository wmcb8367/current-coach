# Current Coach: sailing-venue current research, 2027

**Objective:** by 31 December 2027, demonstrate highly accurate sailing-venue
current forecasts against independent observations and strong operational
baselines. “Among the world's best” is an ambition, not an established ranking.
A claim requires a defined benchmark, comparable lead times and coverage,
independent instruments, uncertainty, and preferably outside replication.

## Start here

1. [Protocol](PROTOCOL.md): targets, frozen forecasts, splits, metrics and claims.
2. [Experiment registry](experiments/registry.json): hypotheses, controls,
   required evidence, failure criteria, status and priority.
3. [Mechanisms and model audit](PHYSICS-AUDIT.md).
4. [Data-source registry](sources/catalog.json) and [acquisition plan](DATA.md).
5. [Field measurement design](FIELDWORK.md).
6. [Living manuscript](paper/manuscript.md), [references](paper/references.md).
7. [Operations](OPERATIONS.md) and [milestones](ROADMAP.md).

## Reproducible layout

- `model/src/currentmodel/research/`: protocol, transfer evaluation, controlled
  physics benchmarks, private evidence ledger and manuscript generation.
- `model/src/currentmodel/tuning/`: existing private scoped worker, immutable
  forecast replay and shadow candidates. Research never auto-promotes a model.
- `model/tests/test_research*.py`: leakage, block independence and numerical checks.
- `research/results/`: **synthetic/public-source** results only, explicitly labelled.
- Private run root: supplied by `CURRENT_RESEARCH_HOME`, outside this repository.
  Contains authorized observation snapshots, hashes, run manifests, figures,
  environmental captures, latest research status and generated results appendix.

Do not commit raw drifts, individual tracks, contributor pseudonyms, private
soundings, credentials or private run snapshots. The public methods manuscript
is not permission to publish participant data. Publication requires a separate
de-identification and release review; even coarse aggregates can be identifying.

## Evidence labels

`planned` → `implemented` → `synthetic-verified` → `hindcast-tested` →
`prospectively-tested` → `replicated`. Rejected and inconclusive results remain
in the ledger. One afternoon cannot establish seasonal, venue-wide or global
skill. Better prediction by a wind proxy does not identify wind as the cause.

## Running

```sh
cd model
python -m pytest tests
# Outputs must be outside the public checkout.
python -m currentmodel.research.benchmarks --out /private/research/benchmark.json
python -m currentmodel.research.ledger --root /private/research --paper-source ../research/paper/manuscript.md
```

No network is needed for unit tests or synthetic benchmarks. Data collectors
are explicit bounded commands, never implicit test dependencies. Failed or stale
sources appear as missing, not zero. See the operations file for the daily and
weekly schedule and the distinction between installed routines and planned work.
