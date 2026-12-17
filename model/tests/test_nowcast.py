import hashlib,json
import numpy as np
from currentmodel.publish import pack
from currentmodel.tuning.nowcast import score

def test_only_wholly_future_matched_readings_are_scored(tmp_path):
    folder=tmp_path/'capture';folder.mkdir()
    raw=pack(np.full((25,2,2),.1),np.full((25,2,2),.2))
    files={};hashes={}
    for name in ('day-ahead','wind-1h'):
        f=name+'.bin';(folder/f).write_bytes(raw);files[name+'/1970-01-01']=f;hashes[f]=hashlib.sha256(raw).hexdigest()
    meta=dict(issuedAt=1000,expiresAt=2000,windowsHours=['1'],grid=dict(south=0,north=1,west=0,east=1),files=files,forecastHashes=hashes)
    (folder/'nowcast.json').write_text(json.dumps(meta))
    def row(t):return dict(timestamp=t,durationSeconds=60,speedMetersPerMinute=6,fromDirectionDegrees=270,latitude=.5,longitude=.5)
    result=score([row(990),row(1100),row(1980)],tmp_path)
    assert result[0]['models']['day-ahead']['count']==1
    assert result[0]['models']['wind-1h']['count']==1
    assert not result[0]['eligibleForPromotion']

def test_residual_phase_crosses_midnight_only_with_prior_captured_same_issue(tmp_path):
    from currentmodel.tuning.nowcast import score_residual
    raw=pack(np.full((25,2,2),.1),np.full((25,2,2),.2));h=hashlib.sha256(raw).hexdigest()
    raw2=pack(np.full((25,2,2),.15),np.full((25,2,2),.2));h2=hashlib.sha256(raw2).hexdigest()
    g=dict(id='test',south=0,north=1,west=0,east=1)
    c=dict(frozenAt='1970-01-01T22:00:00+00:00',trainingLatestMidpoint=21*3600,center=dict(lat=.5,lon=.5),artifacts=[dict(baseModel='day-ahead',forecastSHA256=h,timingOnly=dict(sampleOffsetMinutes=90),localResidual=dict(eastMs=.01,northMs=.01,radiusMeters=2000,halfLifeSeconds=7200,expiresAfterSeconds=21600))])
    (tmp_path/'frozen-candidates.json').write_text(json.dumps(c));(tmp_path/'manifest.json').write_text(json.dumps(dict(venue=g)));(tmp_path/'frozen-day-ahead.bin').write_bytes(raw)
    records=[dict(timestamp=23*3600,durationSeconds=60,speedMetersPerMinute=6,fromDirectionDegrees=270,latitude=.5,longitude=.5)]
    class API:
        def __init__(self,captured,issued=100):self.captured=captured;self.issued=issued
        def request(self,archive=None,cursor=None,blob=None):
            if blob:return raw2
            return dict(next=None,entries=[dict(id='old',model='day-ahead',day='1970-01-01',kind='forecast',objectHash=h,issued=100,capturedAt=200,grid=g),dict(id='next',model='day-ahead',day='1970-01-02',kind='forecast',objectHash=h2,issued=self.issued,capturedAt=self.captured,grid=g)])
    def count(api):return score_residual(records,tmp_path,api)['models']['day-ahead']['unchanged']['count']
    assert count(None)==0
    assert count(API(200))==1
    assert count(API(23*3600))==0
    assert count(API(200,issued=101))==0
