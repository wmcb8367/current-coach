"""Reproducible, forward-only experiments over immutable forecast features.

Factor names can represent whole forecast models or future physical drivers.
Adding a strategy changes the registry, not consent, ingestion, or evaluation.
The baseline is always the first factor. Coefficients never cross data pools.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict, field
import hashlib
import json
import math
from typing import Any
import numpy as np
from ..live import LiveTuner

KNOT_MS = 1852 / 3600

@dataclass(frozen=True)
class Config:
    version: int = 1
    strategy: str = 'ridge-v1'
    factors: tuple[str, ...] = ('physics', 'wind')
    prior: tuple[float, ...] = (1.0, 0.0)
    ridge: float = 20.0
    half_life_days: float = 60.0
    history_days: int = 7
    min_train_days: int = 3
    min_test_days: int = 3
    min_test_readings: int = 20
    min_improvement: float = 0.02
    max_daily_regression: float = 0.20
    # Radial regions: lat, lon, radius_m, ridge (optional). Soft spatial taper.
    zones: tuple[dict, ...] = ()
    tuner: dict = field(default_factory=dict)

    @classmethod
    def parse(cls, data: dict) -> Config:
        allowed = set(cls.__dataclass_fields__)
        if set(data) - allowed:
            raise ValueError('Unknown configuration keys')
        c = cls(**{k: tuple(v) if k in ('factors', 'prior', 'zones') else v for k, v in data.items()})
        if c.version != 1 or c.strategy not in STRATEGIES:
            raise ValueError('Unsupported experiment version or strategy')
        if any(f not in {'physics','tide','global','wind'} for f in c.factors):
            raise ValueError('Factor is not a reviewed untuned provider')
        if not c.factors or len(c.factors) > 12 or len(set(c.factors)) != len(c.factors) or len(c.prior) != len(c.factors):
            raise ValueError('Unique factors and matching priors required')
        numeric = [*c.prior, c.ridge, c.half_life_days, c.min_improvement, c.max_daily_regression]
        if not all(math.isfinite(v) for v in numeric) or not 0 < c.ridge <= 100000 or c.half_life_days <= 0:
            raise ValueError('Invalid numeric configuration')
        if not 1 <= c.history_days <= 730 or c.min_train_days < 2 or c.min_test_days < 2 or c.min_test_readings < 10:
            raise ValueError('Insufficient evaluation/history limits')
        if not 0 <= c.min_improvement < 1 or not 0 <= c.max_daily_regression <= 1:
            raise ValueError('Invalid promotion thresholds')
        if len(c.zones) > 20:
            raise ValueError('Too many spatial zones')
        for z in c.zones:
            if not {'lat', 'lon', 'radius_m'} <= set(z) or set(z) - {'lat', 'lon', 'radius_m', 'ridge'} or not all(math.isfinite(v) for v in z.values()):
                raise ValueError('Invalid zone')
            if not -90 <= z['lat'] <= 90 or not -180 <= z['lon'] <= 180 or z['radius_m'] <= 0 or z.get('ridge', c.ridge) <= 0:
                raise ValueError('Invalid zone bounds')
        if set(c.tuner) - {'noise', 'gate', 'weight_wander_per_day'}:
            raise ValueError('Unsupported tuner option')
        if not all(math.isfinite(v) and v > 0 for v in c.tuner.values()):
            raise ValueError('Invalid tuner option')
        return c

    @property
    def digest(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

@dataclass(frozen=True)
class Reading:
    id: str
    contributor: str
    time: float
    lat: float
    lon: float
    u: float
    v: float
    features: tuple[tuple[float, float], ...]
    sigma: float = 0.05

    @property
    def day(self):
        return int(self.time // 86400)

    def validate(self, n: int):
        values = [self.time, self.lat, self.lon, self.u, self.v, self.sigma, *(v for f in self.features for v in f)]
        if len(self.features) != n or any(len(f) != 2 for f in self.features) or not all(math.isfinite(v) for v in values) or self.sigma <= 0:
            raise ValueError('Invalid training row')


def spatial(row: Reading, zone: dict) -> float:
    x = (row.lon - zone['lon']) * 111320 * math.cos(math.radians(zone['lat']))
    y = (row.lat - zone['lat']) * 111320
    d = math.hypot(x, y) / zone['radius_m']
    return max(0.0, 1 - d) ** 2


def weights(rows, config, at, zone=None):
    # Each contributor/day gets at most one unit of influence, regardless
    # of how many drift uploads they make. Recency and uncertainty then taper it.
    counts = {}
    for r in rows:
        k = (r.contributor, r.day)
        counts[k] = counts.get(k, 0) + 1
    return np.array([
        math.exp2(-(at - r.time) / (86400 * config.half_life_days))
        / counts[r.contributor, r.day] * min(1.0, (0.05 / r.sigma) ** 2)
        * (spatial(r, zone) if zone else 1.0) for r in rows
    ])


def ridge_fit(rows, c, at, zone=None):
    prior = np.array(c.prior)
    if not rows: return prior.tolist()
    x = np.array([r.features for r in rows]).transpose(0, 2, 1).reshape(-1, len(c.factors))
    y = np.array([(r.u, r.v) for r in rows]).reshape(-1)
    w = np.repeat(weights(rows, c, at, zone), 2)
    lam = zone.get('ridge', c.ridge) if zone else c.ridge
    # Reweighted least squares: isolated bad readings cannot dominate the fit.
    coef = prior.copy()
    for _ in range(4):
        miss = np.linalg.norm((y - x @ coef).reshape(-1, 2), axis=1)
        robust = np.repeat(np.minimum(1.0, 0.5 * KNOT_MS / np.maximum(miss, 1e-9)), 2)
        ww = w * robust
        coef = np.linalg.solve(x.T @ (ww[:, None] * x) + lam * np.eye(len(prior)), x.T @ (ww * y) + lam * prior)
        coef = np.clip(coef, -2, 3)
    return coef.tolist()


def kalman_fit(rows, c, at, zone=None):
    # Slow weights only for day-ahead forecasts. The tuner's recent-location
    # pattern is deliberately NOT serialized or carried into tomorrow.
    tuner = LiveTuner(names=list(c.factors), weights=list(c.prior), weight_sd=[0.1] * len(c.factors), **c.tuner)
    influence = weights(rows, c, at, zone)
    for r, w in zip(rows, influence):
        if w <= 0: continue
        tuner.update(r.features, r.time, r.u, r.v, sigma=max(r.sigma, 0.05 / math.sqrt(w)))
    return np.clip(tuner.mean, -2, 3).tolist()

STRATEGIES = {'ridge-v1': ridge_fit, 'kalman-v1': kalman_fit}


def fit(rows: list[Reading], c: Config, at: float) -> dict:
    if len({r.id for r in rows}) != len(rows): raise ValueError('Duplicate training row IDs')
    for r in rows:
        r.validate(len(c.factors))
        if r.time >= at: raise ValueError('Training row is not before forecast cutoff')
    rows = sorted((r for r in rows if r.time >= at - c.history_days * 86400), key=lambda r: (r.time, r.id))
    solver = STRATEGIES[c.strategy]
    return {'format': 1, 'configHash': c.digest, 'trainedBefore': at, 'factors': list(c.factors),
            'weights': solver(rows, c, at), 'zones': [dict(z, weights=solver(rows, c, at, z)) for z in c.zones],
            'trainingReadings': len(rows), 'trainingDays': len({r.day for r in rows})}


def predict(artifact: dict, row: Reading):
    coef = np.array(artifact['weights'])
    local = [(spatial(row, z), np.array(z['weights'])) for z in artifact['zones']]
    total = sum(w for w, _ in local)
    if total:
        blend = sum(w * values for w, values in local) / total
        share = min(1.0, total)
        coef = (1 - share) * coef + share * blend
    return coef @ np.array(row.features)


def evaluate(rows: list[Reading], c: Config, at: float) -> dict[str, Any]:
    """Frozen next-day backtest. Never fit a held-out day's readings to itself."""
    rows = sorted(rows, key=lambda r: (r.time, r.id))
    for r in rows:
        r.validate(len(c.factors))
        if r.time >= at: raise ValueError('Future measurement')
    if len({r.id for r in rows}) != len(rows): raise ValueError('Duplicate measurement')
    rows = [r for r in rows if r.time >= at - c.history_days * 86400]
    days = sorted({r.day for r in rows})
    reports = []
    for day in days:
        train = [r for r in rows if r.day < day]
        if len({r.day for r in train}) < c.min_train_days: continue
        test = [r for r in rows if r.day == day]
        fitted = fit(train, c, day * 86400)
        a = np.array([np.linalg.norm(predict(fitted, r) - [r.u, r.v]) / KNOT_MS for r in test])
        b = np.array([np.linalg.norm(np.array(r.features[0]) - [r.u, r.v]) / KNOT_MS for r in test])
        w = weights(test, c, (day + 1) * 86400)
        reports.append({'day': day, 'count': len(test), 'candidateKnots': float(np.average(a, weights=w)),
                        'baselineKnots': float(np.average(b, weights=w)),
                        'zones': [{'count': sum(spatial(r,z)>0 for r in test),
                                   'candidateKnots': float(np.average(a,weights=w*np.array([spatial(r,z) for r in test]))) if any(spatial(r,z)>0 for r in test) else None,
                                   'baselineKnots': float(np.average(b,weights=w*np.array([spatial(r,z) for r in test]))) if any(spatial(r,z)>0 for r in test) else None} for z in c.zones]})
    count = sum(d['count'] for d in reports)
    baseline = float(np.mean([d['baselineKnots'] for d in reports])) if reports else None
    candidate = float(np.mean([d['candidateKnots'] for d in reports])) if reports else None
    reasons = []
    if len(reports) < c.min_test_days or count < c.min_test_readings: reasons.append('insufficient-held-out-data')
    if baseline is None or baseline <= 1e-6 or candidate > baseline * (1 - c.min_improvement): reasons.append('no-proven-improvement')
    if any(d['candidateKnots'] > d['baselineKnots'] * (1+c.max_daily_regression)+0.01 for d in reports): reasons.append('daily-regression')
    for index in range(len(c.zones)):
        zs = [d['zones'][index] for d in reports if d['zones'][index]['count']]
        if len(zs) < c.min_test_days: reasons.append(f'zone-{index}-insufficient-data')
        elif np.mean([z['candidateKnots'] for z in zs]) > np.mean([z['baselineKnots'] for z in zs]) + 0.01: reasons.append(f'zone-{index}-regression')
    return {'format':1, 'configHash':c.digest, 'eligibleForReview':not reasons, 'reasons':reasons,
            'evaluation':'forward-held-out-utc-days', 'testDays':len(reports), 'testReadings':count,
            'baselineKnots':baseline, 'candidateKnots':candidate, 'days':reports,
            'artifact':fit(rows,c,at)}
