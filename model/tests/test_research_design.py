from currentmodel.research.design import scenarios

def test_same_hour_cannot_resolve_solar_tide_even_with_many_days():
    s=scenarios()['scenarios']
    assert s['month-same-hour-daily']['rank']<s['month-same-hour-daily']['parameters']
    assert s['month-same-hour-daily']['conditionNumber'] is None
    assert s['month-varied-hours']['rank']==s['month-varied-hours']['parameters']
    assert s['month-varied-hours']['conditionNumber']<s['month-two-hour-window-daily']['conditionNumber']
