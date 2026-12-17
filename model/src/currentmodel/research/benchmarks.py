"""Small, reproducible mechanism tests. Synthetic, NOT venue calibration.

Run: python -m currentmodel.research.benchmarks --out /private/path.json
"""
import argparse,json,time
import numpy as np
from ..physics import Grid,ShallowWater
from .protocol import KNOT_MS


def experiment(dx=100, gap=400, flow=None, manning=.025, hours=30):
    # Fixed 6 x 3 km domain; wall at x=3km, a narrow entrance at centre.
    x=np.arange(0,6000+dx/2,dx);y=np.arange(0,3000+dx/2,dx)
    xx,yy=np.meshgrid(x,y);depth=np.full(xx.shape,10.)
    depth[(yy==0)|(yy==3000)]=0
    depth[(abs(xx-3000)<dx/2)&(abs(yy-1500)>=gap/2)]=0
    solver=ShallowWater(Grid(33.7,-118.2,0,0,dx,depth),manning=manning,viscosity=2,coriolis=True)
    lat,lon=solver.boundary_latlon();west=lon<lon.mean();omega=2*np.pi/(12.4206012*3600)
    # Both edges have a 0.5m common tide; optional external current is .10m/s.
    solver.set_boundary(lambda t:.5*np.cos(omega*t),
        (lambda t:(np.full(len(lat),flow*np.cos(omega*t)),np.zeros(len(lat)))) if flow is not None else None)
    solver.start(0,ramp_s=6*3600);series=[]
    def sample(s):
        u,v=s.centre_velocity();wet=s.interior
        gate=wet&(abs(xx-3000)<=dx)&(abs(yy-1500)<gap/2)
        series.append([s.time,float(np.mean(s.eta[wet])),float(np.nanmean(np.hypot(u[gate],v[gate]))),float(np.nanmean(u[wet]))])
    began=time.monotonic();solver.run(hours*3600,sample_every=600,on_sample=sample)
    a=np.array(series);a=a[a[:,0]>18*3600]
    return {'dxMeters':dx,'nominalGapMeters':gap,'wetGapCells':int(np.sum((depth[:,len(x)//2]>0))),
            'externalCurrent':flow,'manning':manning,'hours':hours,
            'gateRMSKnots':float(np.sqrt(np.mean(a[:,2]**2))/KNOT_MS),
            'levelRMSMeters':float(np.sqrt(np.mean(a[:,1]**2))),
            'elapsedSeconds':time.monotonic()-began,'series':a.tolist()}


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);args=p.parse_args()
    specs=[(200,400,None,.025),(100,400,None,.025),(50,400,None,.025),
           (100,400,0.,.025),(100,400,.10,.025),(100,400,None,.015),(100,400,None,.04),
           (100,200,None,.025),(100,800,None,.025)]
    results=[]
    for dx,gap,flow,n in specs:
        r=experiment(dx,gap,flow,n);results.append(r)
        with open(args.out,'w') as f:json.dump({'version':1,'status':'synthetic-mechanism-test-not-venue-validation','runs':results},f,indent=2)
        print(json.dumps({k:v for k,v in r.items() if k!='series'}),flush=True)

if __name__=='__main__':main()
