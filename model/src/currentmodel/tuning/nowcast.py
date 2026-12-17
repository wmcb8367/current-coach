"""Prospective wind-window experiments, private and separate from day-ahead.

Freeze wind persistence + unchanged depth-averaged physics for three hours.
Never call observed weather a day-ahead forecast or tune on the scored drifts.
"""
from datetime import datetime,timezone
import hashlib,json
from pathlib import Path
import numpy as np
from ..publish import MapGrid,unpack_mask,shore_for,unpack,pack
from ..measurements import drift_from_app_record


def freeze(api, environment, folder, now=None):
    folder=Path(folder);meta_path=folder/'nowcast.json'
    if meta_path.exists():return json.loads(meta_path.read_text())
    now=now or datetime.now(timezone.utc).timestamp()
    manifest=json.loads(api.request(base='long-beach/manifest.json'));g=manifest['venue']
    grid=MapGrid(**{k:g[k] for k in ('south','north','west','east','rows','cols')})
    shore=shore_for(grid,unpack_mask(g['mask']))
    windows={}
    for hours in ('1','3','6'):
        series=[s[hours] for s in environment['wind'].values() if s.get(hours) and s[hours]['latest']<=now and now-s[hours]['latest']<=1800]
        if len(series)>=2:
            windows[hours]=np.mean([[x['eastMs'],x['northMs']] for x in series],axis=0)
    if not windows:return {'status':'no-fresh-wind-coverage'}
    days=sorted({datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%d') for t in (now,now+10800)})
    result={'version':'wind-persistence-shadow-v1','status':'shadow-only','issuedAt':None,'expiresAt':now+10800,'grid':g,'files':{},'forecastHashes':{},'sourceCapturedAt':environment['capturedAt'],'windowsHours':list(windows),'promotion':False}
    folder.mkdir(parents=True,exist_ok=True)
    for day in days:
        for name in ('physics','day-ahead'):
            entries=[d for m in manifest['models'] if m['id']==name for d in m['days'] if d['day']==day and d['issued']<=now]
            if not entries:continue
            raw=api.request(base=f'long-beach/{name}/{day}.bin')
            filename=f'{name}-{day}.bin';(folder/filename).write_bytes(raw)
            result['files'][f'{name}/{day}']=filename;result['forecastHashes'][filename]=hashlib.sha256(raw).hexdigest()
            if name!='physics':continue
            u,v=unpack(raw)
            for hours,wind in windows.items():
                wu,wv=shore.along(np.full(u.shape,wind[0]*.02),np.full(v.shape,wind[1]*.02))
                data=pack(u+wu,v+wv);filename=f'wind-{hours}h-{day}.bin';(folder/filename).write_bytes(data)
                result['files'][f'wind-{hours}h/{day}']=filename;result['forecastHashes'][filename]=hashlib.sha256(data).hexdigest()
    result['issuedAt']=datetime.now(timezone.utc).timestamp()
    meta_path.write_text(json.dumps(result,indent=2,allow_nan=False))
    return result


def score(records, root):
    from .worker import sample
    ds=[d for r in records if (d:=drift_from_app_record(r)) is not None]
    reports=[]
    for meta in sorted(Path(root).glob('*/nowcast.json')):
        c=json.loads(meta.read_text());errors={};cache={}
        names=['day-ahead']+['wind-'+h+'h' for h in c['windowsHours']]
        for d in ds:
            # Whole drift must begin after the candidate was frozen and end
            # before expiry. A partly-seen measurement is not a holdout.
            if not c['issuedAt']<d.time-d.duration_s/2 or d.time+d.duration_s/2>c['expiresAt']:continue
            day=datetime.fromtimestamp(d.time,timezone.utc).strftime('%Y-%m-%d');predictions={}
            for name in names:
                filename=c['files'].get(f'{name}/{day}')
                if not filename:break
                if filename not in cache:
                    raw=(meta.parent/filename).read_bytes()
                    if hashlib.sha256(raw).hexdigest()!=c['forecastHashes'][filename]:raise ValueError('Frozen nowcast checksum mismatch')
                    cache[filename]=unpack(raw)
                uv=sample(*cache[filename],c['grid'],d.lat,d.lon,d.time%86400/3600)
                if uv is None:break
                predictions[name]=uv
            if len(predictions)!=len(names):continue
            for name,uv in predictions.items():errors.setdefault(name,[]).append(float(np.sum((np.array(uv)-[d.u,d.v])**2)))
        reports.append({'issuedAt':c['issuedAt'],'expiresAt':c['expiresAt'],'evaluation':'prospective-identical-readings','models':{name:{'count':len(values),'vectorRMSEKnots':float(np.sqrt(np.mean(values))/(1852/3600))} for name,values in errors.items()},'eligibleForPromotion':False})
    return reports


def score_residual(records, folder, api=None):
    """Replay previously frozen local residual/phase candidates unchanged."""
    import math
    from .worker import sample
    folder=Path(folder);c=json.loads((folder/'frozen-candidates.json').read_text());g=json.loads((folder/'manifest.json').read_text())['venue']
    cutoff=datetime.fromisoformat(c['frozenAt']).timestamp()
    day_start=int(c['trainingLatestMidpoint']//86400)*86400
    results={};entries=[];provenance={};cache={}
    if api is not None:
        cursor=None
        while True:
            page=api.request(archive=g['id'],cursor=cursor);entries.extend(page['entries']);cursor=page['next']
            if cursor is None:break
    for a in c['artifacts']:
        raw=(folder/f"frozen-{a['baseModel']}.bin").read_bytes()
        if hashlib.sha256(raw).hexdigest()!=a['forecastSHA256']:raise ValueError('Residual candidate checksum mismatch')
        u,v=unpack(raw);errors={k:[] for k in ('unchanged','timing-only','local-residual')};r=a['localResidual']
        # Extend evaluation across UTC midnight using ONLY immutable files
        # captured before freeze and from the same forecast issuance. This
        # repairs coverage, not coefficients, fitting or cutoff policy.
        anchors=[e for e in entries if e['model']==a['baseModel'] and e['objectHash']==a['forecastSHA256'] and e['issued']<=cutoff and e['capturedAt']<=cutoff]
        def value_at(d,t):
            if day_start<=t<=day_start+86400:return sample(u,v,g,d.lat,d.lon,(t-day_start)/3600)
            if not anchors:return None
            day=datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%d')
            eligible=[e for e in entries if e['model']==a['baseModel'] and e['day']==day and e.get('kind')=='forecast' and e['capturedAt']<=cutoff and e['issued'] in {x['issued'] for x in anchors}]
            if not eligible:return None
            e=max(eligible,key=lambda x:(x['issued'],x['capturedAt'],x['id']));key=e['objectHash']
            if key not in cache:
                data=api.request(blob=key)
                if hashlib.sha256(data).hexdigest()!=key:raise ValueError('Residual extension checksum mismatch')
                cache[key]=unpack(data)
            provenance[key]={'day':day,'issued':e['issued'],'capturedAt':e['capturedAt']}
            return sample(*cache[key],e['grid'],d.lat,d.lon,t%86400/3600)
        for record in records:
            d=drift_from_app_record(record)
            if d is None or d.time-d.duration_s/2<=cutoff or d.time+d.duration_s/2>c['trainingLatestMidpoint']+r['expiresAfterSeconds']:continue
            distance=math.hypot((d.lon-c['center']['lon'])*111320*math.cos(math.radians(c['center']['lat'])),(d.lat-c['center']['lat'])*111320)
            if distance>=r['radiusMeters']:continue
            base=value_at(d,d.time);phase=value_at(d,d.time+a['timingOnly']['sampleOffsetMinutes']*60)
            if base is None or phase is None:continue
            share=max(0,1-distance/r['radiusMeters'])*2**(-(d.time-c['trainingLatestMidpoint'])/r['halfLifeSeconds'])
            local=np.array(base)+share*np.array([r['eastMs'],r['northMs']])
            for name,p in [('unchanged',base),('timing-only',phase),('local-residual',local)]:errors[name].append(float(np.sum((np.array(p)-[d.u,d.v])**2)))
        results[a['baseModel']]={k:{'count':len(v),'vectorRMSEKnots':float(np.sqrt(np.mean(v))/(1852/3600)) if v else None} for k,v in errors.items()}
    return {'evaluation':'frozen-before-whole-heldout-drift','eligibleForPromotion':False,'models':results,'archiveExtensions':provenance}
