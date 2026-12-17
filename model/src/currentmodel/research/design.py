"""Synthetic sampling identifiability, not a current forecast or skill score."""
import argparse,json
from pathlib import Path
import numpy as np
from ..fields import CONSTITUENTS


def harmonic_design(hours,latitude=33.7):
    h=np.asarray(hours,float)
    rates={k:CONSTITUENTS[k] for k in ('M2','S2','K1','O1')}
    rates['inertial']=np.degrees(2*7.292115e-5*np.sin(np.radians(latitude)))*3600
    columns=[np.ones(len(h))];labels=['mean']
    for name,rate in rates.items():
        phase=np.radians(rate*h)
        columns.extend([np.cos(phase),np.sin(phase)]);labels.extend([name+'-cos',name+'-sin'])
    a=np.column_stack(columns);norm=np.linalg.norm(a,axis=0)
    a=np.divide(a,norm,out=np.zeros_like(a),where=norm>0)
    s=np.linalg.svd(a,compute_uv=False)
    rank=int(np.linalg.matrix_rank(a))
    return {'readings':len(h),'spanHours':float(np.ptp(h)),'parameters':len(labels),'rank':rank,
            'conditionNumber':float(s[0]/s[-1]) if rank==len(labels) else None,
            'smallestSingularValue':float(s[-1]),'columns':labels,
            'warning':'A well-conditioned temporal design is necessary, not sufficient; noise, spatial movement, nonstationarity and physics remain.'}


def scenarios():
    return {'status':'synthetic-only; known frequencies, one fixed location',
            'scenarios':{name:harmonic_design(h) for name,h in {
                'two-hours-every-ten-minutes':np.arange(0,2.001,1/6),
                'full-day-hourly':np.arange(25),
                'month-same-hour-daily':np.arange(30)*24,
                'month-two-hour-window-daily':np.array([d*24+t for d in range(30) for t in np.arange(0,2.01,.5)]),
                'month-varied-hours':np.array([d*24+(d*2)%24+t for d in range(30) for t in (0,.5,1)])}.items()},
            'interpretation':'Use repeated fixed locations across tidal phases and days. Records from different venues cannot simply be concatenated to resolve a single local tidal ellipse.'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(scenarios(),indent=2))
if __name__=='__main__':main()
