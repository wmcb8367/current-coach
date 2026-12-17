"""Capture independent environmental evidence; never silently replace forecasts.

Raw responses are public station data. Capture times distinguish later
hindcast evidence from observations available to a prospective nowcast.
"""
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import urllib.parse
import urllib.request
import numpy as np
from ..hfradar import fetch_ndbc


def trailing_wind(data, at, hours, max_age_s=1200):
    points=[]
    for row in data:
        try:
            t=datetime.fromisoformat(row['t']).replace(tzinfo=timezone.utc).timestamp()
            speed,direction=float(row['s']),float(row['d'])
        except (ValueError,KeyError,TypeError):continue
        if at-hours*3600<=t<=at and math.isfinite(speed) and math.isfinite(direction) and speed>=0 and 0<=direction<=360 and row.get('f','0,0')=='0,0':
            points.append((t,-speed*math.sin(math.radians(direction)),-speed*math.cos(math.radians(direction))))
    points=sorted(set(points))
    if not points or at-points[-1][0]>max_age_s:return None
    t=np.array([p[0] for p in points])
    if len(points)<max(3,int(hours*10*.75)) or t[0]>at-hours*3600+1200 or (len(t)>1 and np.diff(t).max()>1200):return None
    # Six-minute records; require regular coverage before averaging vectors.
    u,v=np.mean(np.array(points)[:,1:],axis=0)
    return {'eastMs':float(u),'northMs':float(v),'samples':len(points),'latest':float(t[-1]),'hours':hours}


def collect_long_beach(folder, now=None):
    now=now or datetime.now(timezone.utc)
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    captured=now.timestamp();start=(now-timedelta(days=1)).strftime('%Y%m%d');end=now.strftime('%Y%m%d')
    requests=[(s,p) for s in ('9410660','9410678') for p in ('predictions','water_level')]+[(s,'wind') for s in ('9410665','9410670','9410647')]
    report={'version':'long-beach-environment-v1','capturedAt':captured,'sources':{},'wind':{},'gauges':{},'radar':{}}
    def fetch(pair):
        station,product=pair
        args=dict(station=station,product=product,begin_date=start,end_date=end,time_zone='gmt',units='metric',format='json',application='current-coach-research')
        if product!='wind':args['datum']='MSL'
        if product=='predictions':args['interval']='6'
        url='https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?'+urllib.parse.urlencode(args)
        with urllib.request.urlopen(url,timeout=25) as f:raw=f.read()
        data=json.loads(raw);(folder/f'{station}-{product}.json').write_bytes(raw)
        return station,product,data,{'url':url,'sha256':hashlib.sha256(raw).hexdigest(),'capturedAt':captured,'error':data.get('error')}
    data={}
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures={executor.submit(fetch,pair):pair for pair in requests}
        for f,pair in futures.items():
            key='-'.join(pair)
            try:
                station,product,body,source=f.result();data[station,product]=body;report['sources'][key]=source
            except Exception as e:report['sources'][key]={'error':type(e).__name__}
    for station in ('9410665','9410670','9410647'):
        rows=data.get((station,'wind'),{}).get('data',[])
        report['wind'][station]={str(h):trailing_wind(rows,captured,h) for h in (1,3,6)}
    for station in ('9410660','9410678'):
        pred={r['t']:float(r['v']) for r in data.get((station,'predictions'),{}).get('predictions',[])}
        residual=[]
        for r in data.get((station,'water_level'),{}).get('data',[]):
            if r['t'] not in pred or not r.get('v'):continue
            residual.append({'time':r['t'],'residualMeters':float(r['v'])-pred[r['t']],'quality':r.get('q'),'flags':r.get('f')})
        report['gauges'][station]={'matched':len(residual),'latest':residual[-1] if residual else None,'interpretation':'Observed minus predicted water level; not a current velocity or cause attribution'}
    try:
        rows,raw=fetch_ndbc(33.62,33.79,-118.31,-118.05,hours=24)
        for name in ('axes','subset','attributes'):(folder/f'radar-{name}.txt').write_text(raw[name])
        report['radar']={'url':raw['url'],'latestTime':raw['latestTime'],'ageSeconds':captured-raw['latestTime'],'acceptedVectors':len(rows),'latestValidTime':max((r.time for r in rows),default=None),'latestHourAcceptedVectors':sum(r.time==raw['latestTime'] for r in rows),'status':('available' if any(r.time==raw['latestTime'] for r in rows) else 'historical-coverage-only') if rows else 'no-valid-coverage','sha256':hashlib.sha256(raw['subset'].encode()).hexdigest(),'use':'independent-diagnostic-only; no harbour extrapolation'}
        (folder/'radar-vectors.json').write_text(json.dumps([r.__dict__ for r in rows]))
    except Exception as e:report['radar']={'status':'unavailable','error':type(e).__name__}
    (folder/'summary.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    return report
