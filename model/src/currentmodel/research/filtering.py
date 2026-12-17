"""Measure the actual edge_flow running-mean filter on known frequencies."""
import argparse,json
import numpy as np
from ..fields import edge_flow
from ..models import LUNAR_DAY_S


def diagnose(hours=72):
    results=[]
    for name,period in [('M2',12.4206012),('S2',12),('K1',23.934472),('O1',25.819342),('weather-48h',48),('weather-96h',96)]:
        omega=2*np.pi/(period*3600)
        class Wave:
            def velocity(self,lat,lon,time):return np.cos(omega*time),np.sin(omega*time)
        flow=edge_flow(Wave(),0,hours*3600,remove_mean_over_s=LUNAR_DAY_S)(np.array([33.7]),np.array([-118.2]))
        t=np.arange(0,hours*3600+1,900);u=np.array([flow(x)[0][0] for x in t]);sections={}
        for label,mask in [('interior',(t>=24*3600)&(t<=(hours-24)*3600)),('first12h',t<=12*3600),('last12h',t>=(hours-12)*3600)]:
            b=np.column_stack([np.cos(omega*t[mask]),np.sin(omega*t[mask]),np.ones(mask.sum())]);coef=np.linalg.lstsq(b,u[mask],rcond=None)[0]
            sections[label]={'amplitudeRatio':float(np.hypot(*coef[:2])),'phaseLagMinutes':float(np.arctan2(coef[1],coef[0])/omega/60),'fitRMSE':float(np.sqrt(np.mean((b@coef-u[mask])**2)))}
        results.append({'signal':name,'periodHours':period,'sections':sections})
    return {'version':1,'status':'synthetic-frequency-response-not-venue-attribution','recordHours':hours,'windowHours':LUNAR_DAY_S/3600,'runs':results}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args();r=diagnose();open(a.out,'w').write(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
