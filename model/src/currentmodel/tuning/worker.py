"""Private worker: fetch a scoped snapshot, replay forecasts, report a candidate.

Run from the configured daily PRIVATE runner. No credentials or raw data in CLI
arguments, logs, public Actions artifacts, or the public source repository.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import urllib.request
import urllib.parse
import urllib.error
import numpy as np
from ..measurements import drift_from_app_record
from ..publish import unpack
from .experiment import Config, Reading, evaluate

class API:
    def __init__(self, url, token):
        parsed=urllib.parse.urlsplit(url)
        if parsed.scheme!='https' or not parsed.netloc or parsed.username or parsed.query or parsed.fragment:
            raise ValueError('HTTPS backend origin required')
        self.url=url.rstrip('/')+'/api/internal/current-tuning'
        self.token=token
    def request(self, body=None, base=None, archive=None, cursor=None, blob=None):
        params={k:v for k,v in {'base':base,'archive':archive,'cursor':cursor,'blob':blob}.items() if v is not None}
        url=self.url+('?'+urllib.parse.urlencode(params) if params else '')
        req=urllib.request.Request(url,data=json.dumps(body,allow_nan=False).encode() if body is not None else None,headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
        # Redirects must not forward the worker secret to another host.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        with urllib.request.build_opener(NoRedirect).open(req,timeout=90) as response:
            raw=response.read()
        return raw if base or blob else json.loads(raw)


def sample(u,v,grid,lat,lon,hours):
    if not grid['south']<=lat<=grid['north'] or not grid['west']<=lon<=grid['east'] or not 0<=hours<=u.shape[0]-1:
        return None
    x=(lon-grid['west'])/(grid['east']-grid['west'])*(u.shape[2]-1)
    y=(lat-grid['south'])/(grid['north']-grid['south'])*(u.shape[1]-1)
    col=min(int(x),u.shape[2]-2);row=min(int(y),u.shape[1]-2);t=min(int(hours),u.shape[0]-1)
    answer=np.zeros(2);total=0.0
    for frame,ft in [(t,1-(hours-t)),(min(t+1,u.shape[0]-1),hours-t)]:
        for dy,fy in [(0,1-(y-row)),(1,y-row)]:
            for dx,fx in [(0,1-(x-col)),(1,x-col)]:
                weight=ft*fy*fx;uv=np.array([u[frame,row+dy,col+dx],v[frame,row+dy,col+dx]])
                if weight>0 and np.isfinite(uv).all():answer+=weight*uv;total+=weight
    return tuple(answer/total) if total>=.5 else None


def build_readings(job, api, config):
    archived=job.get('archiveRequired',False)
    if archived:
        entries=[];cursor=None
        while True:
            page=api.request(archive=job['venue'],cursor=cursor);entries.extend(page['entries']);cursor=page['next']
            if cursor is None:break
        models={}
        for e in entries:models.setdefault(e['model'],{'days':[]})['days'].append(e)
        manifest=None
    else:
        raw=api.request(base=job['venue']+'/manifest.json');manifest=json.loads(raw)
        if manifest['venue']['id']!=job['venue']:raise ValueError('Wrong venue manifest')
        models={x['id']:x for x in manifest['models']}
    cache={};hashes={};provenance={};rows=[];skipped={}
    cutoff=datetime.fromisoformat(job['cutoff'].replace('Z','+00:00')).timestamp()
    for record in job['measurements']:
        drift=drift_from_app_record(record)
        if drift is None or drift.time+drift.duration_s/2>cutoff:
            skipped['invalid-or-future']=skipped.get('invalid-or-future',0)+1;continue
        day=datetime.fromtimestamp(drift.time,timezone.utc).strftime('%Y-%m-%d');start=int(drift.time//86400)*86400
        features=[];reason=None
        for factor in config.factors:
            eligible=[e for e in models.get(factor,{}).get('days',[]) if e['day']==day and e.get('kind')=='forecast' and e['issued']<=drift.time-drift.duration_s/2 and (not archived or e['capturedAt']<=drift.time-drift.duration_s/2)]
            entry=max(eligible,key=lambda e:(e['issued'],e.get('capturedAt',0),e.get('id',''))) if eligible else None
            # Forecast issuance must precede the observation. West-coast evening
            # runs can fall after UTC midnight; fitting still freezes each day.
            if not entry or entry.get('kind')!='forecast' or entry['issued']>drift.time:
                reason='missing-prior-issued-forecast';break
            path=entry["objectHash"] if archived else f"{job['venue']}/{factor}/{day}.bin"
            if path not in cache:
                try: data=api.request(blob=path) if archived else api.request(base=path)
                except urllib.error.HTTPError as e:
                    if e.code!=404:raise
                    reason='missing-map';break
                content_hash=hashlib.sha256(data).hexdigest()
                if archived and content_hash!=entry['objectHash']:raise ValueError('Archive checksum mismatch')
                cache[path]=unpack(data);hashes[path]=content_hash
            provenance[entry.get('id',path)]={'sha256':hashes[path],'issued':entry['issued'],**({'capturedAt':entry['capturedAt'],'grid':entry['grid']} if archived else {})}
            u,v=cache[path];uv=sample(u,v,entry['grid'] if archived else manifest['venue'],drift.lat,drift.lon,(drift.time-start)/3600)
            if uv is None:reason='outside-water-coverage';break
            features.append(uv)
        if reason:skipped[reason]=skipped.get(reason,0)+1;continue
        rows.append(Reading(record['id'],record['contributor'],drift.time,drift.lat,drift.lon,drift.u,drift.v,tuple(features),drift.sigma))
    return rows,provenance,skipped,cutoff


def run_job(job,api):
    c=Config.parse(job['config']);rows,provenance,skipped,cutoff=build_readings(job,api,c)
    result=evaluate(rows,c,cutoff)
    incumbent=job.get('incumbent')
    result['incumbentRunId']=incumbent['runId'] if incumbent else None
    if incumbent:
        other_config=Config.parse(incumbent['config'])
        other_rows,other_provenance,_,_=build_readings(job,api,other_config)
        common={r.id for r in rows}&{r.id for r in other_rows}
        rows=[r for r in rows if r.id in common]
        result=evaluate(rows,c,cutoff)
        reference=evaluate([r for r in other_rows if r.id in common],other_config,cutoff)
        # Compare the very same held-out days, even when configurations have
        # different training warm-up periods. No mismatched-score promotion.
        by_day={d['day']:d for d in reference['days']}
        pairs=[(d,by_day[d['day']]) for d in result['days'] if d['day'] in by_day]
        result['incumbentRunId']=incumbent['runId']
        result['incumbentComparison']={'days':len(pairs),'candidateKnots':float(np.mean([a['candidateKnots'] for a,b in pairs])) if pairs else None,'incumbentKnots':float(np.mean([b['candidateKnots'] for a,b in pairs])) if pairs else None}
        result['incumbentForecasts']=other_provenance
        comparison=result['incumbentComparison']
        if len(pairs)<c.min_test_days or comparison['candidateKnots']>comparison['incumbentKnots']:
            result['eligibleForReview']=False;result['reasons'].append('incumbent-not-beaten-on-matched-days')
    if c.history_days>=365:
        result['eligibleForReview']=False;result['reasons'].append('research-long-horizon-shadow-only')
    created=datetime.fromisoformat(job['experimentCreatedAt'].replace('Z','+00:00')).timestamp()
    prospective=[d for d in result['days'] if d['day']*86400>created]
    result['prospectiveDays']=len(prospective)
    if len(prospective)<c.min_test_days:
        result['eligibleForReview']=False;result['reasons'].append('awaiting-prospective-shadow-days')
    elif np.mean([d['candidateKnots'] for d in prospective])>np.mean([d['baselineKnots'] for d in prospective])*(1-c.min_improvement):
        result['eligibleForReview']=False;result['reasons'].append('no-prospective-improvement')
    from ..research.protocol import VENUE_ZONES, local_day
    zone=VENUE_ZONES.get(job['venue'])
    if zone:
        local_to_utc={}
        for r in rows:local_to_utc.setdefault(local_day(r.time,zone),set()).add(r.day)
        split=sum(len(v)>1 for v in local_to_utc.values())
        result['independenceAudit']={'timeZone':zone,'localDays':len(local_to_utc),'splitLocalDays':split,'strictPreviousEveningValidated':False}
        if split:
            result['eligibleForReview']=False;result['reasons'].append('utc-fold-splits-local-outing-requires-local-day-evaluation')
    total=len(job['measurements']);coverage={'input':total,'usable':len(rows),'skipped':skipped,'fraction':len(rows)/total if total else 0}
    result.update({'coverage':coverage,'experimentHash':job['configHash'],'datasetHash':job['dataHash'],'forecasts':provenance,'workerVersion':'tuning-v1'})
    if coverage['fraction']<.8:
        result['eligibleForReview']=False;result['reasons'].append('insufficient-forecast-coverage')
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--max-jobs',type=int,default=20)
    parser.add_argument('--capture-current',metavar='VENUE',help='Archive currently indexed files, without backdating their capture time')
    args=parser.parse_args()
    token=os.environ['CURRENT_TUNING_WORKER_TOKEN']
    if len(token)<32:raise ValueError('Worker token too short')
    api=API(os.environ['CURRENT_TUNING_SERVER'],token)
    if args.capture_current:
        venue=args.capture_current
        import re
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}',venue):raise ValueError('Invalid venue')
        manifest=json.loads(api.request(base=venue+'/manifest.json'))
        count=0
        for model in manifest['models']:
            for entry in model['days']:
                api.request({'action':'capture','venue':venue,'model':model['id'],'day':entry['day']});count+=1
        print(json.dumps({'archivedEntries':count}));return
    api.request({'action':'tick'})
    for _ in range(args.max_jobs):
        job=api.request({'action':'claim'})['job']
        if job is None:break
        if job.get('unchanged'):continue
        try:
            result=run_job(job,api)
            research_dir=os.environ.get('CURRENT_TUNING_RESEARCH_DIR')
            if research_dir and job['scope']=='admin':
                # Diagnostic comparisons are never deployment artifacts. They
                # use this job's authorized pool and preserve existing gates.
                try:
                    from .research import run_research
                    from .nowcast import score
                    result['research']=run_research(job,api)
                    if job['venue']=='long-beach':
                        result['research']['windNowcasts']=score(job['measurements'],research_dir)
                    legacy=os.environ.get('CURRENT_TUNING_FROZEN_RESIDUAL_DIR')
                    if legacy and job['venue']=='long-beach':
                        from .nowcast import score_residual
                        result['research']['frozenResiduals']=score_residual(job['measurements'],legacy,api=api)
                    from pathlib import Path
                    safe_id=''.join(c for c in job['id'] if c.isalnum() or c in '-_')
                    Path(research_dir).mkdir(parents=True,exist_ok=True)
                    Path(research_dir,f'evaluation-{safe_id}.json').write_text(json.dumps(result['research'],allow_nan=False))
                except Exception as exc:
                    result['research']={'status':'unavailable','error':type(exc).__name__}
            ledger_root=os.environ.get('CURRENT_RESEARCH_HOME')
            if ledger_root:
                from ..research.ledger import record
                record(ledger_root,job,result)
            api.request({'action':'complete','id':job['id'],'leaseToken':job['leaseToken'],'result':result})
            print(json.dumps({'run':job['id'],'scope':job['scope'],'testDays':result['testDays'],'eligibleForReview':result['eligibleForReview']}))
        except Exception as exc:
            # Never emit exception bodies that could contain data or signed URLs.
            api.request({'action':'complete','id':job['id'],'leaseToken':job['leaseToken'],'error':type(exc).__name__})
            raise SystemExit('Tuning job failed: '+type(exc).__name__) from None

if __name__=='__main__':main()
