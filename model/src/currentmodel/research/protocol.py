"""Evaluation primitives: local outings, forecast availability and paired skill.

Units are m/s, vectors east/north. UTC midnight is NOT an independent sailing
session. A source's valid time is not its availability time.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import numpy as np

KNOT_MS = 1852 / 3600
VENUE_ZONES = {'long-beach':'America/Los_Angeles', 'miami':'America/New_York',
               'cape-canaveral':'America/New_York', 'hong-kong':'Asia/Hong_Kong'}


def local_day(stamp, zone):
    return datetime.fromtimestamp(stamp, ZoneInfo(zone)).date().isoformat()


def day_start(stamp, zone):
    d = datetime.fromtimestamp(stamp, ZoneInfo(zone)).date()
    return datetime.combine(d, time(), ZoneInfo(zone)).timestamp()


def evening_cutoff(stamp, zone, hour=18):
    """Previous LOCAL evening, DST-aware; not 'stamp minus 24 hours'."""
    if not 0 <= hour <= 23:
        raise ValueError('Invalid evening hour')
    d = datetime.fromtimestamp(stamp, ZoneInfo(zone)).date() - timedelta(days=1)
    return datetime.combine(d, time(hour), ZoneInfo(zone)).timestamp()


def available(entry, cutoff):
    """Both original issuance and immutable archive receipt must precede cutoff."""
    return (entry.get('kind') == 'forecast' and
            all(np.isfinite(entry.get(k, np.nan)) and entry[k] <= cutoff
                for k in ('issued', 'capturedAt')))


def vector_metrics(observed, predicted, min_direction_knots=.1):
    """Circular direction error is undefined near slack; report its denominator."""
    y, p = np.asarray(observed, float), np.asarray(predicted, float)
    if y.ndim != 2 or y.shape != p.shape or y.shape[1] != 2:
        raise ValueError('Matching Nx2 vectors required')
    if not np.isfinite(y).all() or not np.isfinite(p).all():
        raise ValueError('Preselect common finite coverage; never silently drop a model')
    if len(y) == 0:
        return {'count':0, 'vectorRMSEKnots':None, 'directionCount':0}
    delta = (p-y)/KNOT_MS
    sy, sp = np.linalg.norm(y,axis=1)/KNOT_MS, np.linalg.norm(p,axis=1)/KNOT_MS
    err = np.linalg.norm(delta,axis=1)
    good = (sy >= min_direction_knots) & (sp >= min_direction_knots)
    angles = np.degrees(np.arctan2(p[:,0],p[:,1])-np.arctan2(y[:,0],y[:,1]))
    angles = (angles+180)%360-180
    return {'count':len(y),'vectorRMSEKnots':float(np.sqrt(np.mean(err**2))),
            'meanVectorErrorKnots':float(err.mean()), 'p90VectorErrorKnots':float(np.quantile(err,.9)),
            'speedBiasKnots':float(np.mean(sp-sy)), 'speedMAEKnots':float(np.mean(abs(sp-sy))),
            'eastBiasKnots':float(delta[:,0].mean()), 'northBiasKnots':float(delta[:,1].mean()),
            'directionCount':int(good.sum()),'directionThresholdKnots':min_direction_knots,
            'directionMAEDegrees':float(abs(angles[good]).mean()) if good.any() else None}


def paired_block_skill(observed, baseline, candidate, blocks, seed=20261216, draws=2000):
    """Equal-weight outing/day MSE, paired block bootstrap, NOT independent drifts.

    CI describes this sampled block population, not universal venue skill.
    One block cannot provide a confidence interval. Selection must use other data.
    """
    y,b,c = (np.asarray(a,float) for a in (observed,baseline,candidate))
    for p in (b,c):vector_metrics(y,p)
    if len(blocks)!=len(y) or draws<100:raise ValueError('Invalid blocks/bootstrap')
    groups=sorted(set(blocks));eb=[];ec=[]
    for key in groups:
        mask=np.array([x==key for x in blocks]);eb.append(np.mean(np.sum((b[mask]-y[mask])**2,axis=1)));ec.append(np.mean(np.sum((c[mask]-y[mask])**2,axis=1)))
    if not groups:return {'blocks':0,'pairedRMSEGainKnots':None,'ci95':None}
    eb,ec=np.array(eb),np.array(ec)
    gain=float((np.sqrt(eb.mean())-np.sqrt(ec.mean()))/KNOT_MS)
    result={'blocks':len(groups),'pairedRMSEGainKnots':gain,'ci95':None,'seed':seed,
            'unit':'equal-weight outing/day','claim':'descriptive-only' if len(groups)<10 else 'requires-prospective-and-selection-audit'}
    if len(groups)>1:
        rng=np.random.default_rng(seed);idx=rng.integers(0,len(groups),(draws,len(groups)))
        gains=(np.sqrt(eb[idx].mean(axis=1))-np.sqrt(ec[idx].mean(axis=1)))/KNOT_MS
        result['ci95']=[float(x) for x in np.quantile(gains,[.025,.975])]
    return result


def field_diagnostic(rows, zone):
    """Matched-model summaries plus coverage; input rows already provenance-checked."""
    models=sorted({m for r in rows for m in r['predictions']})
    common=[r for r in rows if all(m in r['predictions'] and np.isfinite(r['predictions'][m]).all() for m in models)]
    return {'input':len(rows),'common':len(common),'localDays':len({local_day(r['time'],zone) for r in common}),
            'timeZone':zone,'models':{m:vector_metrics([r['observed'] for r in common],[r['predictions'][m] for r in common]) for m in models},
            'interpretation':'Matched descriptive diagnostic, not independent model selection or cause attribution'}
