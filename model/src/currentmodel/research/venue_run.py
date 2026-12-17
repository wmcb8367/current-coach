"""Raw Long Beach tide reconstruction, explicitly diagnostic and never uploaded.

Uses production geometry settings; source availability may differ from the
original build. Archive forcing and raw fields before studying map processing.
"""
import argparse,json,hashlib,subprocess
from datetime import datetime
from pathlib import Path
from ..build import build_suite
from ..publish import fetch_noaa_charts,fetch_bluetopo,depth_refiner


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--cache',required=True)
    p.add_argument('--model',choices=['venue-tide','venue-weather'],default='venue-tide');p.add_argument('--padding-hours',type=float,default=0);p.add_argument('--wind-file');p.add_argument('--dx',type=float,default=100);p.add_argument('--start',default='2026-12-16T18:00:00+00:00');p.add_argument('--end',default='2026-12-17T04:00:00+00:00')
    p.add_argument('--spinup-hours',type=float,default=12);p.add_argument('--issued-before',default='2026-12-16T05:30:00+00:00');a=p.parse_args()
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True);cache=Path(a.cache)
    cells=['US5LGB'+x for x in ['BC','BD','BE','BF','CC','CD','CE','CF','DC','DD','DE','DF']]+['US4CA1FT','US4CA1FU']
    say=lambda m:print(m,flush=True)
    paths=fetch_noaa_charts(cells,cache/'charts',log=say)
    tiles=fetch_bluetopo(33.705,-118.18,24000,19000,cache/'bluetopo',log=say)
    refine=lambda base:depth_refiner(base,paths,.861,60,min(a.dx,50),say,bluetopo=tiles,bluetopo_datum_m=.799,walls=True)
    config=vars(a)|{'status':'diagnostic-reconstruction-not-operational-validation','geometry':'production settings; data retrieved now, not original cache','models':[a.model]}
    (out/'run.json').write_text(json.dumps(config,indent=2))
    wind=None
    if a.wind_file:
        from ..correction import Conditions
        data=json.loads(Path(a.wind_file).read_text())
        wind=Conditions(times=data['times'],wind_u=data['wind_u'],wind_v=data['wind_v'])
    suite,grid=build_suite(33.705,-118.18,24000,19000,datetime.fromisoformat(a.start).timestamp(),datetime.fromisoformat(a.end).timestamp(),dx=a.dx,cache_dir=cache,refine_depths=refine,models=(a.model,),wind=wind,spinup_s=a.spinup_hours*3600,boundary_padding_s=a.padding_hours*3600,issued_before=datetime.fromisoformat(a.issued_before).timestamp(),diagnostic_dir=out,log=say)
    print(json.dumps({'completed':True,'shape':list(grid.shape),'wetCells':int(grid.wet.sum())}),flush=True)
if __name__=='__main__':main()
