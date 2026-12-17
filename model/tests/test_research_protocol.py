from datetime import datetime
import numpy as np
import pytest
from currentmodel.research.protocol import *

def ts(x):return datetime.fromisoformat(x).timestamp()

def test_same_pacific_outing_crosses_utc_midnight():
    a,b=ts('2026-12-16T23:50:00+00:00'),ts('2026-12-17T00:10:00+00:00')
    assert local_day(a,'America/Los_Angeles')==local_day(b,'America/Los_Angeles')=='2026-12-16'
    assert evening_cutoff(b,'America/Los_Angeles')==ts('2026-12-16T02:00:00+00:00')

def test_dst_cutoff_is_wall_clock_not_24_hours():
    x=ts('2027-03-14T12:00:00-07:00')
    assert evening_cutoff(x,'America/Los_Angeles')==ts('2027-03-13T18:00:00-08:00')

def test_capture_time_cannot_be_backdated_by_old_issue():
    assert not available({'kind':'forecast','issued':1,'capturedAt':11},10)
    assert not available({'kind':'hindcast','issued':1,'capturedAt':2},10)
    assert available({'kind':'forecast','issued':1,'capturedAt':2},10)

def test_circular_direction_and_slack_coverage():
    a=np.radians([359,1]);y=np.column_stack([np.sin(a),np.cos(a)])
    p=np.column_stack([np.sin(a[::-1]),np.cos(a[::-1])]);m=vector_metrics(y,p)
    assert m['directionMAEDegrees']==pytest.approx(2)
    assert vector_metrics(y,p*0)['directionCount']==0
    with pytest.raises(ValueError):vector_metrics(y,np.full_like(p,np.nan))

def test_repeated_readings_do_not_create_independent_blocks():
    y=np.zeros((100,2));b=np.ones((100,2));c=b*.5
    m=paired_block_skill(y,b,c,['same-outing']*100)
    assert m['blocks']==1 and m['ci95'] is None
    assert m['pairedRMSEGainKnots']>0


def test_diagnostic_capture_does_not_change_solver_result(tmp_path):
    from currentmodel.physics import Grid
    from currentmodel.fields import simulate,GriddedField
    grid=Grid(0,0,0,0,100,np.full((3,8),10.))
    kw=dict(boundary=lambda la,lo:lambda t:.01*np.cos(t/1000),boundary_flow=lambda la,lo:lambda t:(np.zeros(len(la)),np.zeros(len(la))),spinup_s=0,sample_s=60)
    a=simulate(grid,0,120,**kw);b=simulate(grid,0,120,diagnostic_dir=tmp_path,**kw)
    assert np.allclose(a.u,b.u,equal_nan=True)
    assert (tmp_path/'forcing.npz').exists()
    assert np.allclose(GriddedField.load(tmp_path/'raw-field.npz').u,a.u,equal_nan=True)


def test_spinup_request_extends_forcing_not_just_solver(monkeypatch):
    from currentmodel import build
    from types import SimpleNamespace
    calls={}
    def currents(source,lat,lon,radius,start,end,**kw):
        calls['currents']=(start,end);return object()
    def levels(source,lat,lon,radius,start,end,**kw):
        calls['levels']=(start,end);return SimpleNamespace(at=lambda la,lo:lambda t:0)
    def flow(data,start,end,**kw):
        calls['filter']=(start,end);return lambda la,lo:lambda t:(0,0)
    def simulate(grid,start,end,**kw):
        calls['solver']=kw['spinup_s'];return SimpleNamespace(lat0=0,lon0=0)
    monkeypatch.setattr(build,'build_grid',lambda *a,**k:object())
    monkeypatch.setattr(build.stofs_module,'currents',currents)
    monkeypatch.setattr(build.stofs_module,'levels',levels)
    monkeypatch.setattr(build,'edge_flow',flow)
    monkeypatch.setattr(build,'simulate',simulate)
    build.build_suite(0,0,100,100,200000,210000,depth_source=None,wind=None,models=('venue-tide',),spinup_s=48*3600,boundary_padding_s=12*3600)
    assert calls['currents']==calls['levels']==calls['filter']==(200000-60*3600,210000+12*3600)
    assert calls['solver']==48*3600
