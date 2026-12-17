import json
from currentmodel.research.ledger import record,render

def test_private_ledger_never_copies_lease_or_raw_measurements(tmp_path):
    j=dict(id='run-1',venue='test',scope='admin',cutoff='2026-12-16T00:00:00Z',dataHash='d',configHash='c',leaseToken='SECRET',measurements=[dict(contributor='PERSON',latitude=12.345)])
    r=dict(coverage={'input':1,'usable':0},research={'status':'shadow-only','models':{}},eligibleForReview=False)
    p=record(tmp_path,j,r);text=p.read_text();assert 'SECRET' not in text and 'PERSON' not in text and '12.345' not in text
    record(tmp_path,j,r);status=render(tmp_path);assert status['runCount']==1 and status['venues']==['test']
    assert (tmp_path/'results-latest.md').exists()
