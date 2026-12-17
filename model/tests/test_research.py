import copy
import numpy as np
import pytest
from currentmodel.tuning.research import evaluate_phase_vectors

def rows():
    out=[]
    for day in range(8):
        for k in range(5):
            phase=k*.5+day*.3
            f=[[np.sin(phase+x),np.cos(phase+x)] for x in (-.3,0,.3)]
            out.append(dict(id=f'{day}-{k}',contributor='synthetic',time=day*86400+k*600,observed=f[2],forecasts=f))
    return out

def test_timing_found_only_using_earlier_days():
    result=evaluate_phase_vectors(rows(),offsets=(-30,0,30))
    assert result['testDays']==5
    for day in result['days']:
        assert day['models']['timing-only']['sampleOffsetMinutes']==30
        assert day['models']['timing-only']['vectorRMSEKnots']<1e-12
    changed=copy.deepcopy(rows())
    for r in changed:
        if r['time']//86400==3:r['observed']=[100,-200]
    other=evaluate_phase_vectors(changed,offsets=(-30,0,30))
    for name in result['days'][0]['models']:
        a=result['days'][0]['models'][name];b=other['days'][0]['models'][name]
        assert (a['gain'],a['rotationRadians'],a['sampleOffsetMinutes'])==(b['gain'],b['rotationRadians'],b['sampleOffsetMinutes'])

def test_sparse_data_cannot_claim_validation_or_promotion():
    result=evaluate_phase_vectors(rows()[:5],offsets=(-30,0,30))
    assert result['testDays']==0 and not result['eligibleForPromotion']

def test_duplicate_and_invalid_data_rejected():
    with pytest.raises(ValueError):evaluate_phase_vectors(rows()+rows()[:1],offsets=(-30,0,30))
    bad=rows();bad[0]['forecasts'][0][0]=float('nan')
    with pytest.raises(ValueError):evaluate_phase_vectors(bad,offsets=(-30,0,30))

def test_archive_coverage_does_not_use_late_captured_maps():
    import hashlib
    from currentmodel.publish import pack
    from currentmodel.tuning.research import run_research
    raw=pack(np.full((25,2,2),.1),np.full((25,2,2),.2));h=hashlib.sha256(raw).hexdigest()
    class API:
        def __init__(self,captured):self.captured=captured
        def request(self,archive=None,cursor=None,blob=None):
            if blob:return raw
            return {'entries':[dict(id=model,model=model,day='1970-01-02',kind='forecast',issued=0,capturedAt=self.captured,objectHash=h,grid=dict(south=0,north=1,west=0,east=1)) for model in ('physics','tide')],'next':None}
    job=dict(venue='synthetic',scope='admin',cutoff='1970-01-03T00:00:00Z',dataHash='synthetic',measurements=[dict(id='a',contributor='synthetic',timestamp='1970-01-02T12:00:00Z',durationSeconds=60,speedMetersPerMinute=6,fromDirectionDegrees=270,latitude=.5,longitude=.5)])
    assert run_research(job,API(0))['models']['tide']['usableReadings']==1
    assert run_research(job,API(200000))['models']['tide']['usableReadings']==0


def test_local_day_does_not_split_afternoon_at_utc_midnight():
    from datetime import datetime
    a=rows()[:2]
    a[0]['time']=datetime.fromisoformat('2026-12-16T23:50:00+00:00').timestamp()
    a[1]['time']=datetime.fromisoformat('2026-12-17T00:10:00+00:00').timestamp()
    r=evaluate_phase_vectors(a,offsets=(-30,0,30),zone='America/Los_Angeles')
    assert r['availableDays']==1 and r['testDays']==0
