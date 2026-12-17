import pytest
from currentmodel.hfradar import parse_csv, subset_url

HEADER = 'time,latitude,longitude,water_u,water_v,hdop,number_of_sites\nUTC,degrees_north,degrees_east,m s-1,m s-1,,count\n'

def test_quality_missing_values_and_direction_are_preserved():
    rows = parse_csv(HEADER + '\n'.join([
        '2026-01-01T00:00:00Z,34,-118,0.1,-0.2,1.2,3',
        '2026-01-01T01:00:00Z,34,-118,NaN,0.2,1,3',
        '2026-01-01T02:00:00Z,34,-118,0.1,0.2,4,3',
        '2026-01-01T03:00:00Z,34,-118,0.1,0.2,1,1',
        '2026-01-01T04:00:00,34,-118,0.1,0.2,1,3',
    ]))
    assert len(rows) == 1
    assert (rows[0].u, rows[0].v, rows[0].sites) == (0.1, -0.2, 3)
    assert rows[0].time == 1767225600

def test_refuse_wrong_units_and_incomplete_quality_data():
    with pytest.raises(ValueError): parse_csv(HEADER.replace('m s-1', 'cm s-1'))
    with pytest.raises(ValueError): parse_csv('time,water_u,water_v\n')

def test_request_bounds_and_utc_normalization():
    url = subset_url('2026-01-01T00:00:00-08:00', '2026-01-01T12:00:00Z', 33,34,-119,-118)
    assert '2026-01-01T08:00:00Z' in url
    for start,end in [('2026-01-01','2026-01-02'),('2026-01-02T00:00:00Z','2026-01-01T00:00:00Z'),('2026-01-01T00:00:00Z','2026-02-01T00:00:00Z')]:
        with pytest.raises(ValueError): subset_url(start,end,33,34,-119,-118)

def test_ndbc_packed_values_fill_and_quality():
    from currentmodel.hfradar import parse_ndbc
    text=''
    for name,values in [('u','10, -32767'),('v','-20, 0'),('hdop','120, 100'),('number_of_sites','3, 2')]:
        text+=f'{name}.{name}[1][1][2]\n[0][0], {values}\n\n'
    text+='u.time[1]\n1767225600\n\nu.lat[1]\n34\n\nu.lon[2]\n-118, -117.98\n\n'
    attrs=''
    for name in ('u','v','hdop','number_of_sites'):
        attrs+=f'\n    {name} {{\n        Int16 _FillValue -32767;\n        Float32 scale_factor {1 if name=="number_of_sites" else .01};\n    }}'
    rows=parse_ndbc(text,attrs)
    assert len(rows)==1
    assert (rows[0].u,rows[0].v,rows[0].hdop)==(.1,-.2,1.2)
