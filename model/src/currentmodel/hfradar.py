"""Independent surface-current observations from NOAA's HF-radar network.

ERDDAP handles packed-value scaling. These are observations, not forecasts;
never use later observations in a day-ahead replay. A two-kilometre grid
must not be treated as a measurement inside a nearby harbour or across land.
"""
from __future__ import annotations
import csv
from dataclasses import dataclass
from datetime import datetime
import io
import math
import urllib.parse
import urllib.request

ENDPOINT = 'https://upwell.pfeg.noaa.gov/erddap/griddap/ucsdHfrW2.csv'

@dataclass(frozen=True)
class RadarCurrent:
    time: float
    lat: float
    lon: float
    u: float
    v: float
    hdop: float
    sites: int


def parse_csv(text: str, max_hdop: float = 2.0, min_sites: int = 2) -> list[RadarCurrent]:
    """Keep finite vectors with usable geometry and at least two radar sites.

    The geometry threshold is an explicit diagnostic policy, not a claim
    that all retained observations have a known error. Preserve provenance
    and timestamps separately when storing a response.
    """
    rows = csv.DictReader(io.StringIO(text))
    required = {'time', 'latitude', 'longitude', 'water_u', 'water_v', 'hdop', 'number_of_sites'}
    if not required.issubset(rows.fieldnames or []):
        raise ValueError('Missing HF-radar vector or quality columns')
    result = []
    for row in rows:
        if row['time'] == 'UTC':  # ERDDAP units row
            if row['water_u'] != 'm s-1' or row['water_v'] != 'm s-1':
                raise ValueError('Expected surface velocities in m s-1')
            continue
        try:
            time = datetime.fromisoformat(row['time'].replace('Z', '+00:00'))
            values = [float(row[k]) for k in ['latitude', 'longitude', 'water_u', 'water_v', 'hdop', 'number_of_sites']]
        except (ValueError, TypeError):
            continue
        lat, lon, u, v, hdop, sites = values
        if time.tzinfo is None or not all(math.isfinite(x) for x in values):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 <= hdop <= max_hdop and sites >= min_sites and sites.is_integer()):
            continue
        result.append(RadarCurrent(time.timestamp(), lat, lon, u, v, hdop, int(sites)))
    return result


def subset_url(start: str, end: str, south: float, north: float, west: float, east: float) -> str:
    """Bounded hourly subset; ISO timestamps must include a time zone."""
    stamps = [datetime.fromisoformat(t.replace('Z', '+00:00')) for t in (start, end)]
    if any(t.tzinfo is None for t in stamps) or stamps[1] < stamps[0]:
        raise ValueError('Ordered timezone-aware times required')
    if (stamps[1] - stamps[0]).total_seconds() > 7 * 86400:
        raise ValueError('Fetch at most seven days per request')
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
        raise ValueError('Invalid geographic bounds')
    from datetime import timezone
    a, b = [t.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') for t in stamps]
    selection = f'[({a}):1:({b})][({south}):1:({north})][({west}):1:({east})]'
    query = ','.join(k + selection for k in ['water_u', 'water_v', 'hdop', 'number_of_sites'])
    return ENDPOINT + '?' + urllib.parse.quote(query, safe=',():')


def fetch_csv(url: str, timeout: float = 45) -> str:
    if not url.startswith(ENDPOINT + '?'):
        raise ValueError('Expected NOAA ERDDAP subset URL')
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode('utf-8')

NDBC = 'https://dods.ndbc.noaa.gov/thredds/dodsC/hfradar_uswc_2km'


def parse_ndbc(text: str, attributes: str, max_hdop: float = 2.0) -> list[RadarCurrent]:
    """Decode packed DAP ASCII, honoring per-variable fill and scaling."""
    import re
    import numpy as np
    blocks = {}
    pattern = r'^([a-z_]+)\.([a-z_]+)((?:\[\d+\])+)\s*\n(.*?)(?=\n\n|\Z)'
    for match in re.finditer(pattern, text, re.M | re.S):
        parent,name,dims,body=match.groups()
        shape=tuple(int(n) for n in re.findall(r'\d+', dims))
        lines=[re.sub(r'^(?:\[\d+\])+\s*,\s*','',line) for line in body.strip().splitlines()]
        values=np.fromstring(','.join(lines),sep=',')
        if values.size != math.prod(shape): raise ValueError('Invalid radar array shape')
        blocks[parent,name]=values.reshape(shape)
    required=[('u',n) for n in ('u','time','lat','lon')]+[('v','v'),('hdop','hdop'),('number_of_sites','number_of_sites')]
    if any(k not in blocks for k in required): raise ValueError('Missing radar arrays')
    arrays={}
    for name in ('u','v','hdop','number_of_sites'):
        match=re.search(r'\n    '+name+r' \{(.*?)\n    \}',attributes,re.S)
        if not match: raise ValueError('Missing radar encoding metadata')
        meta=match.group(1)
        fill=re.search(r'_FillValue\s+([-\d.]+)',meta)
        scale=re.search(r'scale_factor\s+([-\d.eE]+)',meta)
        offset=re.search(r'add_offset\s+([-\d.eE]+)',meta)
        if not fill: raise ValueError('Missing radar fill value')
        raw=blocks[name,name]
        arrays[name]=np.where(raw==float(fill.group(1)),np.nan,raw*(float(scale.group(1)) if scale else 1)+(float(offset.group(1)) if offset else 0))
    if any(arrays[n].shape != arrays['u'].shape for n in arrays): raise ValueError('Mismatched radar arrays')
    valid=np.logical_and.reduce([np.isfinite(a) for a in arrays.values()]) & (arrays['hdop']>=0) & (arrays['hdop']<=max_hdop) & (arrays['number_of_sites']>=2)
    return [RadarCurrent(float(blocks['u','time'][t]),float(blocks['u','lat'][y]),float(blocks['u','lon'][x]),float(arrays['u'][t,y,x]),float(arrays['v'][t,y,x]),float(arrays['hdop'][t,y,x]),int(arrays['number_of_sites'][t,y,x])) for t,y,x in zip(*np.nonzero(valid))]


def fetch_ndbc(south, north, west, east, hours=24, timeout=35):
    """Small latest-data subset plus exact raw responses for provenance.

    Missing coverage remains missing, never calm water. The caller must
    check age and proximity before using these as independent observations.
    """
    import re
    import numpy as np
    if not (-90<=south<north<=90 and -180<=west<east<=180 and 1<=hours<=168):raise ValueError('Invalid radar bounds')
    def get(suffix):
        with urllib.request.urlopen(NDBC+suffix,timeout=timeout) as f:return f.read().decode()
    axes=get('.ascii?lat,lon,time')
    def axis(name):
        match=re.search(r'^'+name+r'\[\d+\]\s*\n([^\n]+)',axes,re.M)
        if not match:raise ValueError('Missing radar axis')
        return np.fromstring(match.group(1),sep=',')
    lat,lon,times=(axis(n) for n in ('lat','lon','time'))
    yi=np.flatnonzero((lat>=south)&(lat<=north));xi=np.flatnonzero((lon>=west)&(lon<=east))
    if not len(yi) or not len(xi):raise ValueError('No radar grid points in bounds')
    t0=max(0,len(times)-hours)
    selection=f'[{t0}:1:{len(times)-1}][{yi[0]}:1:{yi[-1]}][{xi[0]}:1:{xi[-1]}]'
    query=urllib.parse.quote(','.join(n+selection for n in ('u','v','hdop','number_of_sites')),safe=',:')
    text=get('.ascii?'+query);attributes=get('.das')
    return parse_ndbc(text,attributes),{'axes':axes,'subset':text,'attributes':attributes,'url':NDBC+'.ascii?'+query,'latestTime':float(times[-1])}
