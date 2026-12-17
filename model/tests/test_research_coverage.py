from currentmodel.research.coverage import summarize

def record(t):
    return dict(id=t,contributor='PRIVATE',timestamp=t,durationSeconds=60,speedMetersPerMinute=6,fromDirectionDegrees=270,latitude=33.7,longitude=-118.1)

def test_coverage_survives_missing_forecasts_and_groups_local_midnight():
    r=summarize([record('2026-12-16T23:50:00Z'),record('2026-12-17T00:10:00Z')],'America/Los_Angeles')
    assert r['validRecords']==2 and r['localDays']==1
    assert r['missingMetadata']['revisionAvailability']==2
    assert r['localHourCounts']=={'15':1,'16':1}
    assert 'PRIVATE' not in str(r) and '118.1' not in str(r)
