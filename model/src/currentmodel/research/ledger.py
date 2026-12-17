"""Private immutable-result ledger and regenerated living-paper appendix.

No raw measurements, contributor IDs, coordinates, tokens, or source snapshots
are copied. Results stay private; this module never pushes or publishes them.
"""
from datetime import datetime,timezone
import argparse,hashlib,json,os,platform,re
from pathlib import Path


def atomic(path,text):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(text);os.chmod(temp,0o600);temp.replace(path)


def record(root,job,result):
    root=Path(root);safe=re.sub('[^a-zA-Z0-9_-]','',job['id'])
    # Strict allowlist; never copy the worker lease or input rows.
    payload={'version':1,'runId':safe,'venue':job['venue'],'scope':job['scope'],
             'recordedAt':datetime.now(timezone.utc).isoformat(),'cutoff':job['cutoff'],
             'datasetHash':job['dataHash'],'configHash':job['configHash'],
             'python':platform.python_version(),'workerVersion':result.get('workerVersion'),
             'codeCommit':os.environ.get('CURRENT_RESEARCH_CODE_COMMIT','unknown'),
             'registryHash':os.environ.get('CURRENT_RESEARCH_REGISTRY_HASH','unknown'),
             'coverage':result.get('coverage'), 'research':result.get('research'),
             'primary':{k:result.get(k) for k in ('evaluation','testDays','prospectiveDays','testReadings','baselineKnots','candidateKnots','eligibleForReview','reasons')},
             'independenceAudit':result.get('independenceAudit')}
    path=root/'runs'/f'{safe}.json';text=json.dumps(payload,indent=2,allow_nan=False)
    if path.exists():
        old=json.loads(path.read_text())
        if old['datasetHash']!=payload['datasetHash'] or old['configHash']!=payload['configHash']:raise ValueError('Run ID reused with different evidence')
        return path
    atomic(path,text);return path


def render(root,paper_source=None):
    root=Path(root);runs=[]
    for p in sorted((root/'runs').glob('*.json')):
        data=json.loads(p.read_text());runs.append(data)
    latest={}
    for r in sorted(runs,key=lambda r:r['recordedAt']):latest[r['venue']]=r
    lines=['# Private living research results','',f"Generated {datetime.now(timezone.utc).isoformat()}",'',
           '**Not a publication release.** Aggregated authorized results; raw observations remain in the scoped backend.',
           '','Counts describe evidence, not independent proof of skill. Original UTC-day evaluator is a legacy screening track, not a strict previous-evening benchmark.','',
           '| Venue | Input / usable | Local days (research) | Independent research test days | Status |',
           '|---|---:|---:|---:|---|']
    blockers=[];sections=[]
    for venue,r in sorted(latest.items()):
        cov=r.get('coverage') or {};research=r.get('research') or {};models=research.get('models') or {};tide=models.get('tide',{})
        lines.append(f"| {venue} | {cov.get('input','?')} / {cov.get('usable','?')} | {tide.get('availableDays','?')} | {tide.get('testDays','?')} | {research.get('status','not run')} |")
        if not tide.get('testDays'):blockers.append(f'{venue}: insufficient independent research test days')
        if research.get('status')=='unavailable':blockers.append(f"{venue}: research unavailable ({research.get('error','unknown')})")
        sections+=['',f'## {venue}',f"Run: `{r['runId']}`; dataset `{r['datasetHash']}`; code `{r['codeCommit']}`."]
        oc=research.get('observationCoverage')
        if oc:
            sections.append(f"- Observation archive: {oc['validRecords']} valid records over {oc['localDays']} local days, independent of forecast-match availability. Missing metadata: {json.dumps(oc['missingMetadata'],sort_keys=True)}.")
        for name,m in models.items():
            v=m.get('matchedUnchangedMetrics',{});sections.append(f"- {name}: {v.get('count',0)} matched readings; vector RMSE {v.get('vectorRMSEKnots','not available')} kn; conditional direction sample {v.get('directionCount',0)}. Descriptive, not new-model validation.")
        residual=research.get('frozenResiduals',{}).get('models',{}).get('day-ahead',{})
        if residual:
            sections.append('- Frozen same-day local correction (not next-day skill): '+ '; '.join(f"{name}: {m.get('count',0)} readings, {m['vectorRMSEKnots']:.4f} kn vector RMSE" for name,m in sorted(residual.items()) if m.get('vectorRMSEKnots') is not None))
        sections.append('- Promotion remains subject to explicit reviewed deployment and the stricter research protocol.')
    lines+=sections
    experiments=[]
    for p in sorted((root/'experiments').glob('*.json')):
        e=json.loads(p.read_text());experiments.append(e)
        lines+=['',f"## Experiment {e['id']}: {e['title']}",
                f"Evidence class: **{e['evidenceClass']}**. Registered hypotheses: {', '.join(e['registryIds'])}.",
                e['summary']]
        lines += [f'- {x}' for x in e.get('findings',[])]
        lines += [f'- Limitation: {x}' for x in e.get('limitations',[])]
        lines += [f"- Evidence manifest SHA256: `{e['evidenceManifestHash']}`."]
    lines+=['','## Next evidence needed']+[f'- {x}' for x in blockers]
    lines+=['','## Missingness and limitations','- No automatic causal attribution; no extrapolation to unmeasured venues/seasons.','- Strict day-ahead and transfer experiments require source availability and compatible measurement metadata.','- New sensor availability is not evidence of improved current skill.']
    appendix='\n'.join(lines)+'\n';atomic(root/'results-latest.md',appendix)
    if paper_source:
        atomic(root/'paper-latest.md',Path(paper_source).read_text()+'\n\n---\n\n'+appendix)
    status={'version':1,'updatedAt':datetime.now(timezone.utc).isoformat(),'runCount':len(runs),'experimentCount':len(experiments),'venues':sorted(latest),'blockers':blockers,
            'latestRunIds':{k:v['runId'] for k,v in latest.items()},'resultsSHA256':hashlib.sha256(appendix.encode()).hexdigest()}
    atomic(root/'status.json',json.dumps(status,indent=2));return status


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--paper-source');a=p.parse_args();print(json.dumps(render(a.root,a.paper_source)))
if __name__=='__main__':main()
