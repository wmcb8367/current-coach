"""Chronological, leave-one-venue-out coefficient-transfer experiment.

Uses public physical feature definitions, never another pool's private fitted
component. Input caller must authorize every contribution. Coefficients are
shared only for the same declared feature schema and measurement stratum.
No automatic promotion; labels alone cannot establish hydrodynamic similarity.
"""
from collections import Counter
import numpy as np
from .protocol import local_day, evening_cutoff, vector_metrics, paired_block_skill


def fit(rows, prior, ridge=1.):
    prior=np.asarray(prior,float)
    if not rows:return prior.copy()
    x=np.array([r['features'] for r in rows],float)
    y=np.array([r['observed'] for r in rows],float)
    if x.shape!=(len(rows),len(prior),2) or y.shape!=(len(rows),2):raise ValueError('Feature shape mismatch')
    if not np.isfinite(x).all() or not np.isfinite(y).all():raise ValueError('Nonfinite features')
    # First equalize venues, then independent local days, then contributors.
    days={v:{local_day(r['time'],r['zone']) for r in rows if r['venue']==v} for v in {r['venue'] for r in rows}}
    cells=Counter((r['venue'],local_day(r['time'],r['zone']),r['contributor']) for r in rows)
    contributors=Counter((v,d) for v,d,c in cells)
    w=np.array([1/(len(days[r['venue']])*contributors[r['venue'],local_day(r['time'],r['zone'])]*cells[r['venue'],local_day(r['time'],r['zone']),r['contributor']]) for r in rows])
    x=x.transpose(0,2,1).reshape(-1,len(prior));y=y.reshape(-1);w=np.repeat(w,2)
    return np.clip(np.linalg.solve(x.T@(w[:,None]*x)+ridge*np.eye(len(prior)), x.T@(w*y)+ridge*prior),-2,4)


def evaluate_transfer(rows, target, prior, min_source_days=3, ridge=1.):
    """Four preregistered arms, strictly before previous local evening.

    Parameters fixed before seeing target test outcomes. Prior and ridge are
    NOT selected by this evaluation. Feature issue/capture precedes each row's
    day-ahead cutoff; measurement availability precedes every training cutoff.
    """
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate research ID')
    signatures={(r['featureSchema'],r['measurementStratum']) for r in rows}
    if len(signatures)>1:raise ValueError('Incompatible feature or observation semantics')
    for r in rows:
        cutoff=evening_cutoff(r['time'],r['zone'])
        if max(r['issued'],r['capturedAt'])>cutoff:raise ValueError('Feature unavailable at forecast cutoff')
        if r['availableAt']<r['time']:raise ValueError('Observation availability precedes measurement')
    target_rows=[r for r in rows if r['venue']==target]
    predictions={k:[] for k in ('untuned','local-only','pooled-unadapted','pooled-local')}
    obs=[];blocks=[];folds=[]
    for day in sorted({local_day(r['time'],r['zone']) for r in target_rows}):
        test=[r for r in target_rows if local_day(r['time'],r['zone'])==day]
        cutoff=evening_cutoff(test[0]['time'],test[0]['zone'])
        local=[r for r in target_rows if r['time']<cutoff and r['availableAt']<=cutoff]
        source=[r for r in rows if r['venue']!=target and r['time']<cutoff and r['availableAt']<=cutoff]
        source_days={(r['venue'],local_day(r['time'],r['zone'])) for r in source}
        if len(source_days)<min_source_days:continue
        pooled=fit(source,prior,ridge)
        coefs={'untuned':np.asarray(prior),'local-only':fit(local,prior,ridge),
               'pooled-unadapted':pooled,'pooled-local':fit(local,pooled,ridge)}
        folds.append({'day':day,'trainedBefore':cutoff,'sourceVenueDays':len(source_days),
                      'targetTrainDays':len({local_day(r['time'],r['zone']) for r in local}),
                      'coefficients':{k:v.tolist() for k,v in coefs.items()},'testCount':len(test)})
        for r in test:
            obs.append(r['observed']);blocks.append(day)
            for k,c in coefs.items():predictions[k].append((c@np.array(r['features'])).tolist())
    return {'status':'shadow-only','eligibleForPromotion':False,'target':target,'folds':folds,
            'metrics':{k:vector_metrics(obs,p) for k,p in predictions.items()} if obs else {},
            'transferVsLocal':paired_block_skill(obs,predictions['local-only'],predictions['pooled-local'],blocks) if obs else None,
            'limitation':'Repeated development sets are not a locked final benchmark. Prove benefit on later target days and whole held-out venues.'}
