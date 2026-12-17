from datetime import datetime,timezone,timedelta
import pytest
from currentmodel.tuning.environment import trailing_wind

def test_trailing_window_ignores_future_and_handles_reversal():
    now=datetime(2026,1,2,tzinfo=timezone.utc);at=now.timestamp()
    rows=[{'t':(now-timedelta(minutes=6*k)).strftime('%Y-%m-%d %H:%M'),'s':'3','d':'210','f':'0,0'} for k in range(61)]
    rows+=[{'t':(now+timedelta(minutes=6)).strftime('%Y-%m-%d %H:%M'),'s':'100','d':'30','f':'0,0'}]
    a=trailing_wind(rows,at,1)
    assert a['eastMs']==pytest.approx(1.5)
    assert a['northMs']>0
    assert a['samples']==11
    assert trailing_wind(rows,at+3600,1) is None
    assert trailing_wind(rows[:3],at,6) is None
    assert trailing_wind([dict(r,f='1,0') for r in rows],at,1) is None
