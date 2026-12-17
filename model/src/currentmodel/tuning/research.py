"""Shadow-only phase versus vector calibration on immutable forecasts.

Daily fits use earlier venue-local days only. The same readings and forecast
versions are used for all five comparisons. No research result is deployable.
"""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import numpy as np
from ..measurements import drift_from_app_record
from ..publish import unpack
from ..research.protocol import VENUE_ZONES, day_start, local_day, evening_cutoff, vector_metrics

OFFSETS = tuple(range(-180, 181, 30))
VERSION = 'phase-vector-shadow-v2'


def calibration(predicted, observed, weights, vector, gain_only=False):
    z = predicted[:, 0] + 1j * predicted[:, 1]
    y = observed[:, 0] + 1j * observed[:, 1]
    if not vector:
        return 1.0 + 0j
    # Prior: no scale/rotation. Bound gain so near-zero currents cannot
    # become huge fitted currents. Weights sum to one unit per day/person.
    ridge = 0.01
    c = (np.sum(weights * np.conj(z) * y) + ridge) / (np.sum(weights * abs(z)**2) + ridge)
    if gain_only:
        return complex(float(np.clip(c.real,0,4)),0)
    if abs(c) > 4:
        c *= 4 / abs(c)
    return c


def evaluate_phase_vectors(rows, offsets=OFFSETS, min_train_days=3, zone="UTC"):
    """Rows: id, contributor, time, observed [u,v], forecasts [offset,u/v]."""
    if 0 not in offsets or len(set(offsets)) != len(offsets):
        raise ValueError('Unique offsets including zero required')
    rows = sorted(rows, key=lambda r: (r['time'], r['id']))
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate reading')
    for r in rows:
        if np.asarray(r['forecasts']).shape != (len(offsets), 2) or not np.isfinite([r['time'], *r['observed'], *np.asarray(r['forecasts']).ravel()]).all():
            raise ValueError('Invalid research sample')
    zero = offsets.index(0)
    block = lambda r: day_start(r['time'], zone)
    days = sorted({block(r) for r in rows})
    results = []
    for day in days:
        train = [r for r in rows if block(r) < day and r.get('availableAt',r['time']) < day]
        test = [r for r in rows if block(r) == day]
        if len({block(r) for r in train}) < min_train_days:
            continue
        counts = {}
        for r in train:
            k = (r['contributor'], block(r)); counts[k] = counts.get(k, 0) + 1
        w = np.array([min(1.,(.05/max(r.get('sigma',.05),.001))**2)/counts[r['contributor'], block(r)] for r in train])
        train_y = np.array([r['observed'] for r in train])
        train_p = np.array([r['forecasts'] for r in train])
        record = {'day': local_day(day,zone), 'count': len(test), 'trainedBefore': day, 'models': {}}
        for name, phase, vector in [('unchanged',False,False),('timing-only',True,False),('amplitude-only',False,True),('vector-only',False,True),('combined',True,True)]:
            choices = []
            for index in range(len(offsets)) if phase else [zero]:
                c = calibration(train_p[:, index], train_y, w, vector, gain_only=name=='amplitude-only')
                p = train_p[:, index, 0] + 1j*train_p[:, index, 1]
                loss = float(np.average(abs(c*p-(train_y[:,0]+1j*train_y[:,1]))**2,weights=w))
                choices.append((loss, abs(offsets[index]), index, c))
            _,_,index,c = min(choices,key=lambda x:x[:3])
            # Test observations cannot affect the fitted lag or vector transform.
            errors = []
            for r in test:
                u,v = r['forecasts'][index]
                errors.append(abs(c*complex(u,v)-complex(*r['observed']))**2)
            record['models'][name] = {'sampleOffsetMinutes':offsets[index], 'gain':float(abs(c)), 'rotationRadians':float(np.angle(c)), 'vectorRMSEKnots':float(np.sqrt(np.mean(errors))/(1852/3600))}
        results.append(record)
    return {'version':VERSION,'status':'shadow-only','eligibleForPromotion':False,'usableReadings':len(rows),'availableDays':len(days),'timeZone':zone,'observationAvailabilityComplete':all('availableAt' in r for r in rows),'testDays':len(results),'days':results,'offsetsMinutes':list(offsets),'reason':'Research requires independent prospective validation and explicit deployment support'}


def run_research(job, api):
    """Compare untuned physics and tide; no cross-pool learned components."""
    from .worker import sample
    from ..research.coverage import summarize
    entries=[];cursor=None
    while True:
        page=api.request(archive=job['venue'],cursor=cursor)
        entries.extend(page['entries']);cursor=page['next']
        if cursor is None:break
    cache={};provenance={};reports={}
    cutoff=datetime.fromisoformat(job['cutoff'].replace('Z','+00:00')).timestamp()
    for model in ('physics','tide'):
        rows=[];skipped=0
        for record in job['measurements']:
            d=drift_from_app_record(record)
            if d is None or d.time+d.duration_s/2>cutoff:continue
            values=[]
            anchor_day=datetime.fromtimestamp(d.time,timezone.utc).strftime('%Y-%m-%d')
            anchors=[e for e in entries if e['model']==model and e['day']==anchor_day and e.get('kind')=='forecast' and e['issued']<=d.time-d.duration_s/2 and e['capturedAt']<=d.time-d.duration_s/2]
            if not anchors:skipped+=1;continue
            issue=max(anchors,key=lambda e:(e['issued'],e['capturedAt'],e['id']))['issued']
            for lag in OFFSETS:
                target=d.time+lag*60
                day=datetime.fromtimestamp(target,timezone.utc).strftime('%Y-%m-%d')
                eligible=[e for e in entries if e['model']==model and e['day']==day and e.get('kind')=='forecast' and e['issued']==issue and e['capturedAt']<=d.time-d.duration_s/2]
                if not eligible:break
                e=max(eligible,key=lambda x:(x['issued'],x['capturedAt'],x['id']))
                key=e['objectHash']
                if key not in cache:
                    raw=api.request(blob=key)
                    if hashlib.sha256(raw).hexdigest()!=key:raise ValueError('Research forecast checksum mismatch')
                    cache[key]=unpack(raw)
                uv=sample(*cache[key],e['grid'],d.lat,d.lon,target%86400/3600)
                if uv is None:break
                values.append(uv);provenance[key]={'issued':e['issued'],'capturedAt':e['capturedAt']}
            if len(values)!=len(OFFSETS):skipped+=1;continue
            rows.append({'id':d.id,'contributor':record['contributor'],'time':d.time,'observed':[d.u,d.v],'sigma':d.sigma,'forecasts':values,**({'availableAt':datetime.fromisoformat(record['availableAt'].replace('Z','+00:00')).timestamp()} if record.get('availableAt') else {})})
        reports[model]=evaluate_phase_vectors(rows,zone=VENUE_ZONES.get(job['venue'],'UTC'))
        zero=OFFSETS.index(0)
        reports[model]['matchedUnchangedMetrics']=vector_metrics([r['observed'] for r in rows],[r['forecasts'][zero] for r in rows]) if rows else {'count':0}
        reports[model]['skippedMissingCommonCoverage']=skipped
    return {'version':VERSION,'status':'shadow-only','observationCoverage':summarize(job['measurements'],VENUE_ZONES.get(job['venue'],'UTC')),'models':reports,'forecasts':provenance,'datasetHash':job['dataHash'],'scope':job['scope'],'venue':job['venue'],'evaluation':'prior-issued-forecast-local-day-shadow; not strict previous-evening forecast'}
