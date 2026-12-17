"""Observed discharge evidence, not a river-mouth forcing or forecast.

Modern USGS OGC API. Catchment routing and gates must be established before
coupling an upstream gauge to a venue. Preserve provisional flags and receipt.
"""
from datetime import datetime,timezone,timedelta
import hashlib,json,math
from pathlib import Path
import urllib.parse,urllib.request


def parse_discharge(body, station):
    rows=[]
    for feature in body.get('features',[]):
        p=feature.get('properties',{})
        if p.get('monitoring_location_id')!=station or p.get('parameter_code')!='00060':continue
        try:
            value=float(p['value']);t=datetime.fromisoformat(p['time'].replace('Z','+00:00')).timestamp()
        except (TypeError,ValueError,KeyError):continue
        units=p.get('unit_of_measure');factor={'ft^3/s':.028316846592,'m^3/s':1.}.get(units)
        if factor is None:raise ValueError('Unknown discharge units')
        if not math.isfinite(value) or value<0:continue
        rows.append({'time':t,'dischargeM3s':value*factor,'approval':p.get('approval_status'),
                     'qualifier':p.get('qualifier'),'lastModified':p.get('last_modified')})
    return sorted(rows,key=lambda r:r['time'])


def collect(folder, station='USGS-11087020', now=None):
    now=now or datetime.now(timezone.utc);folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    args={'f':'json','monitoring_location_id':station,'parameter_code':'00060','limit':1000,
          'datetime':(now-timedelta(days=2)).strftime('%Y-%m-%dT%H:%M:%SZ')+'/'+now.strftime('%Y-%m-%dT%H:%M:%SZ')}
    url='https://api.waterdata.usgs.gov/ogcapi/v0/collections/continuous/items?'+urllib.parse.urlencode(args)
    try:
        with urllib.request.urlopen(url,timeout=25) as f:raw=f.read(4_000_000)
        data=json.loads(raw);rows=parse_discharge(data,station)
        truncated=any(x.get('rel')=='next' for x in data.get('links',[]))
        (folder/'usgs-discharge-raw.json').write_bytes(raw)
        age=now.timestamp()-rows[-1]['time'] if rows else None
        result={'station':station,'url':url,'capturedAt':now.timestamp(),'sha256':hashlib.sha256(raw).hexdigest(),
                'status':'truncated' if truncated else 'available' if rows and age<=7200 else 'stale-or-empty',
                'count':len(rows),'ageSeconds':age,'latest':rows[-1] if rows else None,
                'role':'upstream diagnostic only; not routed ocean discharge; not forecast',
                'routingVerified':False,'forecastEligible':False}
        (folder/'usgs-discharge-normalized.json').write_text(json.dumps(rows))
    except Exception as e:result={'station':station,'url':url,'status':'unavailable','error':type(e).__name__,'forecastEligible':False}
    (folder/'hydrology-summary.json').write_text(json.dumps(result,indent=2));return result
