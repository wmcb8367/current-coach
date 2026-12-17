import pytest
from currentmodel.research.transfer import evaluate_transfer

def rows():
    out=[]
    for v in ['a','b']:
        for day in range(8):
            t=1797200000+day*86400
            out.append(dict(id=f'{v}-{day}',venue=v,zone='UTC',time=t,availableAt=t+60,
                issued=t-172800,capturedAt=t-172700,features=[[.1,0]],observed=[.15,.02],
                contributor='one',featureSchema='physical-v1',measurementStratum='drogued-1m'))
    return out

def test_target_future_cannot_change_previous_fit():
    a=rows();r=evaluate_transfer(a,'b',[1])
    a[-1]['observed']=[9,9];s=evaluate_transfer(a,'b',[1])
    assert r['folds']==s['folds']
    assert r['eligibleForPromotion'] is False

def test_late_sync_excluded_and_incompatible_observations_rejected():
    a=rows();a[0]['availableAt']=a[-1]['time']+86400
    r=evaluate_transfer(a,'b',[1]);assert r['folds'][0]['sourceVenueDays']==3
    a[0]['measurementStratum']='unknown-boat'
    with pytest.raises(ValueError):evaluate_transfer(a,'b',[1])

def test_hindsight_feature_rejected():
    a=rows();a[0]['capturedAt']=a[0]['time']
    with pytest.raises(ValueError):evaluate_transfer(a,'b',[1])
