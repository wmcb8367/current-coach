"""Building a venue grid from elevation tiles, with the tiles replaced by a made-up coast."""

import numpy as np

from currentmodel import venue
from currentmodel.geo import to_xy

LAT0, LON0 = 22.3, 114.2


def _fake_tiles(soundings_in_fine_tiles):
    """Land east of x = 3 km, a pond ashore, sea elsewhere, 20 m deep away from the coast."""

    def elevation(lat, lon, zoom=12, cache_dir=None):
        x, y = to_xy(lat, lon, LAT0, LON0)
        land = x > 3000.0
        pond = np.hypot(x - 4500.0, y) < 300.0
        true_depth = np.clip(2.0 + (3000.0 - x) / 100.0, 2.0, 20.0)
        if zoom >= 11:
            water = -true_depth if soundings_in_fine_tiles else np.zeros_like(x)
            return np.where(land & ~pond, 30.0, water)
        # The coarse grid puts the coast 800 m too far west and ramps up to it.
        return np.clip((x - 2200.0) / 50.0, -20.0, 30.0)

    return elevation


def test_coast_comes_from_fine_tiles_and_depth_from_beyond_the_coarse_ramp(monkeypatch):
    monkeypatch.setattr(venue, "elevation", _fake_tiles(soundings_in_fine_tiles=False))
    grid = venue.build_grid(LAT0, LON0, 12_000.0, 6_000.0, dx=100.0)
    x, y = grid.centres_xy()
    assert grid.wet[(x < 2900.0)].all()  # sea right up to the true coast
    assert not grid.wet[(x > 3100.0)].any()  # the pond ashore is not part of the sea
    assert np.allclose(grid.depth[x < 0.0], 20.0)
    # The strip the coarse grid calls land or shallow takes the open-water depth, not the ramp.
    assert grid.depth[(x > 1300.0) & (x < 2900.0)].min() > 15.0


def test_surveyed_depths_in_fine_tiles_are_used_as_they_are(monkeypatch):
    monkeypatch.setattr(venue, "elevation", _fake_tiles(soundings_in_fine_tiles=True))
    grid = venue.build_grid(LAT0, LON0, 12_000.0, 6_000.0, dx=100.0)
    x, y = grid.centres_xy()
    near_shore = (x > 2500.0) & (x < 2900.0)
    assert np.allclose(grid.depth[near_shore], np.clip(2.0 + (3000.0 - x[near_shore]) / 100.0, 2.0, 20.0), atol=0.6)


def test_better_local_depths_replace_the_global_ones(monkeypatch):
    monkeypatch.setattr(venue, "elevation", _fake_tiles(soundings_in_fine_tiles=False))

    def chart(lat, lon):
        x, y = to_xy(lat, lon, LAT0, LON0)
        return np.where(np.abs(y) < 500.0, 35.0, np.nan)  # a dredged channel the global grid lacks

    grid = venue.build_grid(LAT0, LON0, 12_000.0, 6_000.0, dx=100.0, depth_source=chart)
    x, y = grid.centres_xy()
    assert np.allclose(grid.depth[(np.abs(y) < 400.0) & grid.wet], 35.0)
    assert np.allclose(grid.depth[(y > 1000.0) & (x < 0.0)], 20.0)


def test_a_channel_meeting_only_at_corners_is_opened():
    from currentmodel.venue import open_diagonals

    water = np.eye(5, dtype=bool)  # a staircase from corner to corner
    opened = open_diagonals(water)
    assert opened[water].all()
    from scipy import ndimage

    labels, count = ndimage.label(opened)  # four-neighbour connection
    assert count == 1
    assert opened.sum() == 9


def test_a_closed_gate_cuts_a_basin_off_from_the_sea(monkeypatch):
    """A lock the chart draws as open water: closed, the basin behind it is no longer part of the sea."""
    monkeypatch.setattr(venue, "elevation", _fake_tiles(soundings_in_fine_tiles=False))

    def chart(lat, lon):
        x, y = to_xy(lat, lon, LAT0, LON0)
        return np.where(x > 3000.0, np.nan, 20.0)

    def chart_water(lat, lon):
        x, y = to_xy(lat, lon, LAT0, LON0)
        canal = (np.abs(y) < 150.0) & (x > 2900.0) & (x < 4300.0)  # from the sea to the pond ashore
        return np.where(canal | (np.hypot(x - 4500.0, y) < 300.0), 1.0, np.nan)

    chart.water = chart_water
    open_grid = venue.build_grid(LAT0, LON0, 12_000.0, 6_000.0, dx=100.0, depth_source=chart)
    x, y = open_grid.centres_xy()
    pond = np.hypot(x - 4500.0, y) < 200.0
    assert open_grid.wet[pond].all()  # through the canal, the pond is sea

    lock_lat, lock_lon = venue.to_latlon(3600.0, 0.0, LAT0, LON0)
    shut = venue.with_closures(chart, [(lock_lat, lock_lon, 250.0)])
    closed_grid = venue.build_grid(LAT0, LON0, 12_000.0, 6_000.0, dx=100.0, depth_source=shut)
    assert not closed_grid.wet[pond].any()  # cut off at the lock, and dropped
    assert closed_grid.wet[x < 2900.0].all()  # the sea is untouched
    assert np.allclose(shut(*venue.to_latlon(-1000.0, 0.0, LAT0, LON0)), 20.0)


def test_walls_close_cells_but_never_cut_water_off_from_the_sea():
    from currentmodel.venue import close_barriers

    water = np.ones((20, 20), dtype=bool)
    wall = np.zeros_like(water)
    wall[10, :15] = True  # a breakwater with a gap at the east end
    after = close_barriers(water, wall)
    assert not after[10, :15].any() and after[10, 15:].all()
    assert after[15:].all()  # inside the breakwater is still sea, through the gap
    # Two jetties narrower than a cell would close a harbour's mouth outright: the mouth is reopened.
    water = np.zeros((20, 20), dtype=bool)
    water[:8] = True  # the sea
    water[8:12, 9:11] = True  # a channel two cells wide
    water[12:18, 2:18] = True  # the harbour behind it, away from the grid's edges
    jetties = np.zeros_like(water)
    jetties[8:12, 9:11] = True
    after = close_barriers(water, jetties)
    assert after[12:18, 2:18].all()
    assert after[8:12, 9:11].any()
