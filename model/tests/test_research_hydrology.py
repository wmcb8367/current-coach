import pytest
from currentmodel.research.hydrology import parse_discharge

def test_units_flags_and_negative_missing():
    p=dict(monitoring_location_id='USGS-1',parameter_code='00060',value='100',unit_of_measure='ft^3/s',time='2026-12-16T10:00:00Z',approval_status='Provisional')
    a=parse_discharge({'features':[{'properties':p},{'properties':dict(p,value='-999999')}]},'USGS-1')
    assert len(a)==1 and a[0]['dischargeM3s']==pytest.approx(2.8316846592)
    assert a[0]['approval']=='Provisional'
    with pytest.raises(ValueError):parse_discharge({'features':[{'properties':dict(p,unit_of_measure='unknown')}]},'USGS-1')
