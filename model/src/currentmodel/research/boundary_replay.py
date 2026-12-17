"""Controlled replay of archived diagnostic forcing, without any upload.

All arms use the same piecewise-linear sampled forcing. Compare scale=1 replay
with original output first: sampled forcing is not an exact serialized callable.
"""
import argparse,json
from pathlib import Path
import numpy as np
from ..physics import Grid
from ..fields import simulate


def main():
    p=argparse.ArgumentParser();p.add_argument('--forcing',required=True);p.add_argument('--out',required=True);p.add_argument('--scales',default='0,1,2');p.add_argument('--spinup-hours',type=float);a=p.parse_args()
    folder=Path(a.forcing);out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((folder/'solver.json').read_text());f=np.load(folder/'forcing.npz')
    g=Grid(float(f['lat0']),float(f['lon0']),float(f['x0']),float(f['y0']),float(f['dx']),f['depth'])
    times=f['times'];levels=f['level'];east=f['east'];north=f['north']
    spinup=cfg['spinupSeconds'] if a.spinup_hours is None else a.spinup_hours*3600
    if not np.isfinite(spinup) or spinup<0 or times[0]>cfg['start']-spinup or times[-1]<cfg['end']:
        raise ValueError('Replay forcing must cover the entire requested spin-up and run')
    scales=[float(x) for x in a.scales.split(',')]
    if not scales or not np.isfinite(scales).all() or min(scales)<0:raise ValueError('Finite nonnegative scales required')
    def at(values,t):
        i=int(np.clip(np.searchsorted(times,t,side='right')-1,0,len(times)-2));w=np.clip((t-times[i])/(times[i+1]-times[i]),0,1);return (1-w)*values[i]+w*values[i+1]
    for scale in scales:
        field=simulate(g,cfg['start'],cfg['end'],boundary=lambda la,lo:lambda t:at(levels,t),
            boundary_flow=lambda la,lo:lambda t:(scale*at(east,t),scale*at(north,t)),
            sample_s=cfg['sampleSeconds'],spinup_s=spinup,**cfg['solverOptions'])
        field.save(out/f'flow-scale-{scale:g}.npz')
        print(json.dumps({'completedScale':scale,'maxSpeedMs':float(np.nanmax(np.hypot(field.u,field.v))),'maxAbsLevelMeters':float(np.nanmax(abs(field.eta)))}),flush=True)
    (out/'run.json').write_text(json.dumps({'status':'controlled-diagnostic-only','source':str(folder),'scales':a.scales,'spinupHours':a.spinup_hours,'interpolation':'piecewise-linear; scale1 replay control required'},indent=2))
if __name__=='__main__':main()
