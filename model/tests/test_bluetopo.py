"""BlueTopo: NOAA's survey depths as GeoTIFF tiles, read without GDAL."""

import numpy as np
import pytest

from currentmodel.bluetopo import Tile, bluetopo_depth_source, read_tile, to_utm

tifffile = pytest.importorskip("tifffile")


def test_utm_matches_the_reference_projection():
    # From PROJ (EPSG:4269 to EPSG:26911): the Port of Long Beach, and a point on the zone's central meridian.
    east, north = to_utm(np.array([33.75, 33.0]), np.array([-118.2, -117.0]), 11)
    assert east == pytest.approx([388855.881, 500000.0], abs=0.01)
    assert north == pytest.approx([3735083.721, 3651286.944], abs=0.01)


def write_tile(path, heights, east0, north0, pixel):
    keys = (1, 1, 1, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 26911)
    stack = np.dstack([heights, np.full(heights.shape, 0.5), np.ones(heights.shape)]).astype(np.float32)
    tifffile.imwrite(
        path, stack, tile=(16, 16), compression="zlib", photometric="minisblack", planarconfig="contig",
        extratags=[
            (33550, "d", 3, (pixel, pixel, 0.0)),
            (33922, "d", 6, (0.0, 0.0, 0.0, east0, north0, 0.0)),
            (34735, "H", len(keys), keys),
        ],
    )


def test_a_tile_is_averaged_into_blocks_with_its_gaps_left_out(tmp_path):
    heights = np.full((64, 64), -10.0, dtype=np.float32)
    heights[:32, :32] = np.nan  # no survey in the north-west block
    heights[32:, 32:] = -20.0
    heights[40, 40] = np.nan  # a missing pixel among many does not matter
    write_tile(tmp_path / "t.tiff", heights, 388000.0, 3735000.0, 2.0)
    tile = read_tile(tmp_path / "t.tiff", block_m=64.0)
    assert tile.zone == 11 and tile.step == 64.0
    assert np.isnan(tile.heights[0, 0])
    assert tile.heights[1, 1] == pytest.approx(-20.0)
    assert tile.heights[0, 1] == pytest.approx(-10.0)


def test_depths_are_below_mean_sea_level_and_the_base_fills_the_rest():
    east, north = to_utm(np.array([33.75]), np.array([-118.2]), 11)
    heights = np.array([[-12.0, 3.0], [-5.0, np.nan]])  # the 3 m is a breakwater's crest
    tile = Tile("t", 11, float(east[0]) - 50.0, float(north[0]) + 50.0, 50.0, heights)

    def base(lat, lon):
        return np.full(np.shape(lat), 99.0)

    base.water = lambda lat, lon: np.ones(np.shape(lat))
    source = bluetopo_depth_source([tile], base, mean_sea_level_above_datum_m=0.8)
    from currentmodel.geo import to_latlon

    lat, lon = to_latlon(np.array([-25.0, 25.0, -25.0, 25.0, 500.0]), np.array([25.0, 25.0, -25.0, -25.0, 0.0]), 33.75, -118.2)
    depth = source(lat, lon)
    assert depth[0] == pytest.approx(12.8)  # north-west pixel
    assert depth[1] == 99.0  # above the sea: left to the base
    assert depth[2] == pytest.approx(5.8)
    assert depth[3] == 99.0 and depth[4] == 99.0  # no survey, and outside the tile
    assert source.water is base.water
