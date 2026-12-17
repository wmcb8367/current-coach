"""Private observation-coverage summary, independent of forecast availability.

Counts are descriptive. Multiple measurements in one local day do not provide
multiple independent days. No IDs, coordinates or individual records returned.
"""
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
from ..measurements import drift_from_app_record
from .protocol import local_day


def summarize(rows,zone):
    usable=[];missing=Counter();hours=Counter();speeds=Counter()
    for r in rows:
        d=drift_from_app_record(r)
        if d is None:continue
        usable.append(d)
        hours[str(datetime.fromtimestamp(d.time,ZoneInfo(zone)).hour)]+=1
        knots=np.hypot(d.u,d.v)/(1852/3600)
        speeds['below-0.1kn' if knots<.1 else '0.1-0.5kn' if knots<.5 else '0.5-1kn' if knots<1 else 'at-least-1kn']+=1
        if not r.get('availableAt'):missing['revisionAvailability']+=1
        if not r.get('firstReceivedAt'):missing['originalReceipt']+=1
        if not r.get('measurementObject'):missing['measurementObject']+=1
        if r.get('sensorDepthMeters') is None:missing['sensorDepth']+=1
        if r.get('confidence') is None:missing['confidence']+=1
    days=Counter(local_day(d.time,zone) for d in usable)
    return {'inputRecords':len(rows),'validRecords':len(usable),'localDays':len(days),'timeZone':zone,
            'readingsPerLocalDay':dict(sorted(days.items())), 'localHourCounts':dict(sorted(hours.items(),key=lambda x:int(x[0]))),
            'speedRegimeCounts':dict(speeds),'missingMetadata':dict(missing),
            'claim':'Sampling coverage only; tidal-phase, season and independent instrument coverage remain unestablished.'}
