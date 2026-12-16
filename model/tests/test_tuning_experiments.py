from dataclasses import replace
import numpy as np
import pytest
from currentmodel.tuning.experiment import Config,Reading,evaluate,fit,predict,weights
from currentmodel.tuning.worker import sample,build_readings
from currentmodel.publish import pack
import json

def data(days=10):
    return [Reading(f'{d}-{i}',f'boat-{i%3}',(20000+d)*86400+1000+i*100,22.2,114.2,.8,.1,((.6,.1),(.2,0.0))) for d in range(days) for i in range(10)]

def config(**kw):
    return Config.parse({'factors':['physics','wind'],'prior':[1,0],'ridge':.1,'history_days':180,**kw})

def test_config_version_and_hash():
    assert config().digest==config().digest
    assert config(ridge=2).digest!=config().digest
    for change in [{'version':2},{'strategy':'eval-code'},{'factors':['a','a']},{'ridge':float('nan')},{'min_train_days':0},{'tuner':{'pattern_memory_s':999}}]:
        with pytest.raises(ValueError):config(**change)

def test_forward_evaluation_and_frozen_heldout_day():
    rows=data();c=config();at=20011*86400
    a=evaluate(rows,c,at)
    assert a['eligibleForReview'] and a['candidateKnots']<a['baselineKnots']
    changed=[replace(r,u=.2) if r.day==20009 else r for r in rows]
    b=evaluate(changed,c,at)
    assert a['days'][:-1]==b['days'][:-1]
    # A held-out day cannot influence its own fitted weights.
    assert fit([r for r in rows if r.day<20009],c,20009*86400)==fit([r for r in changed if r.day<20009],c,20009*86400)
    assert not b['eligibleForReview']

def test_sparse_and_future_data_never_promote():
    assert not evaluate(data(3),config(),20004*86400)['eligibleForReview']
    with pytest.raises(ValueError):evaluate(data(),config(),20005*86400)
    with pytest.raises(ValueError):fit([data()[0]]*2,config(),20011*86400)

def test_contributor_balance_and_recency():
    rows=data(1);c=config();w=weights(rows,c,20001*86400)
    assert max(sum(w[i] for i,r in enumerate(rows) if r.contributor==b) for b in ['boat-0','boat-1','boat-2'])<1
    old=replace(rows[0],id='old',time=rows[0].time-86400*60)
    assert weights([old],c,20001*86400)[0]<weights([rows[0]],c,20001*86400)[0]*.51

def test_spatial_taper_and_baseline_outside_zone():
    artifact={'weights':[1,0],'zones':[{'lat':22.2,'lon':114.2,'radius_m':1000,'weights':[0,1]}]}
    row=data()[0]
    np.testing.assert_allclose(predict(artifact,row),row.features[1])
    far=replace(row,lat=24)
    np.testing.assert_allclose(predict(artifact,far),row.features[0])

def test_kalman_artifact_does_not_export_recent_locations():
    result=fit(data(),config(strategy='kalman-v1'),20011*86400)
    assert 'recent' not in json.dumps(result) and 'contributor' not in json.dumps(result)
    assert np.isfinite(result['weights']).all()

def test_water_sampling_and_missing_data():
    u=np.ones((25,2,2));v=u*0
    grid={'south':0,'north':1,'west':0,'east':1}
    assert sample(u,v,grid,.5,.5,12)==(1,0)
    assert sample(u,v,grid,5,.5,12) is None
    u[:]=np.nan
    assert sample(u,v,grid,.5,.5,12) is None

def test_worker_rejects_reanalysis_as_forecast():
    class Fake:
        def request(self,base):
            return json.dumps({'venue':{'id':'venue'},'models':[{'id':'physics','days':[{'day':'2026-12-01','kind':'analysis','issued':0}]}]}).encode()
    job={'venue':'venue','cutoff':'2026-12-02T00:00:00Z','measurements':[{'id':'x','contributor':'b','timestamp':'2026-12-01T10:00:00Z','durationSeconds':60,'speedMetersPerMinute':10,'fromDirectionDegrees':0,'latitude':.5,'longitude':.5}]}
    rows,_,skips,_=build_readings(job,Fake(),config())
    assert not rows and skips['missing-prior-issued-forecast']==1

def test_worker_end_to_end_and_incumbent_matched_days():
    from datetime import datetime,timezone
    from currentmodel.tuning.worker import run_job
    records=[];days=[]
    for d in range(10):
        start=(20000+d)*86400
        date=datetime.fromtimestamp(start,timezone.utc).strftime('%Y-%m-%d')
        # West-coast evening forecast issued at 02:00 UTC, before 10:00 drifts.
        days.append({'day':date,'kind':'forecast','issued':start+7200})
        for i in range(10):
            records.append({'id':f'{d}-{i}','contributor':f'boat-{i%3}',
              'timestamp':datetime.fromtimestamp(start+36000+i*100,timezone.utc).isoformat(),
              'durationSeconds':60,'speedMetersPerMinute':48,'fromDirectionDegrees':270,'latitude':.5,'longitude':.5})
    class Fake:
        def request(self,base):
            if base.endswith('manifest.json'):
                return json.dumps({'venue':{'id':'venue','south':0,'north':1,'west':0,'east':1},
                  'models':[{'id':f,'days':days} for f in ['physics','wind']]}).encode()
            u=np.full((25,2,2),.6 if '/physics/' in base else .2)
            return pack(u,np.zeros_like(u))
    from dataclasses import asdict
    job={'experimentCreatedAt':'2020-01-01T00:00:00Z','venue':'venue','cutoff':datetime.fromtimestamp(20011*86400,timezone.utc).isoformat(),
      'measurements':records,'config':asdict(config()),'configHash':'experiment','dataHash':'data'}
    a=run_job(job,Fake())
    assert a['eligibleForReview'] and a['coverage']['fraction']==1
    assert len(a['forecasts'])==20 and a['datasetHash']=='data'
    job['incumbent']={'runId':'previous','config':job['config']}
    b=run_job(job,Fake())
    assert b['incumbentRunId']=='previous'
    assert b['incumbentComparison']['days']==7
    assert b['incumbentComparison']['candidateKnots']==b['incumbentComparison']['incumbentKnots']
    job['experimentCreatedAt']=job['cutoff']
    shadow=run_job(job,Fake())
    assert not shadow['eligibleForReview'] and 'awaiting-prospective-shadow-days' in shadow['reasons']
    # A forecast issued AFTER the drifts must not enter training or evaluation.
    for d in days:d['issued']+=86400
    rejected=run_job(job,Fake())
    assert not rejected['eligibleForReview'] and rejected['coverage']['usable']==0

def test_long_history_archive_preserves_versions_and_capture_time():
    from currentmodel.tuning.worker import build_readings
    import hashlib
    from datetime import datetime,timezone
    early=pack(np.full((25,2,2),.6),np.zeros((25,2,2)))
    later=pack(np.full((25,2,2),1.2),np.zeros((25,2,2)))
    start=datetime(2025,1,1,tzinfo=timezone.utc).timestamp()
    grid={'id':'venue','south':0,'north':1,'west':0,'east':1,'rows':2,'cols':2}
    hashes=[hashlib.sha256(b).hexdigest() for b in [early,later]]
    entries=[{'id':str(i),'venue':'venue','model':'physics','day':'2025-01-01','kind':'forecast','issued':start-3600,'capturedAt':start+(0 if i==0 else 72000),'objectHash':h,'grid':grid} for i,h in enumerate(hashes)]
    class Archive:
        def request(self,archive=None,cursor=None,blob=None):
            if archive:return {'entries':entries,'next':None}
            return dict(zip(hashes,[early,later]))[blob]
    job={'archiveRequired':True,'venue':'venue','cutoff':'2025-01-02T00:00:00Z','measurements':[{'id':'old','contributor':'boat','timestamp':'2025-01-01T10:00:00Z','durationSeconds':60,'speedMetersPerMinute':40,'fromDirectionDegrees':270,'latitude':.5,'longitude':.5}]}
    c=Config.parse({'factors':['physics'],'prior':[1]})
    rows,provenance,_,_=build_readings(job,Archive(),c)
    assert len(rows)==1 and rows[0].features[0][0]==pytest.approx(.6,abs=.001)
    assert provenance['0']['sha256']==hashes[0]
    # The old date works without consulting today's rolling manifest at all.
    entries[0]['capturedAt']=start+80000
    rows,_,skips,_=build_readings(job,Archive(),c)
    assert not rows and skips['missing-prior-issued-forecast']==1
    entries[0]['capturedAt']=start
    class Corrupt(Archive):
        def request(self,**kw):return b'corrupt' if kw.get('blob') else super().request(**kw)
    with pytest.raises(ValueError,match='checksum'):build_readings(job,Corrupt(),c)
