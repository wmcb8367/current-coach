"""Water depths from NOAA BlueTopo: the survey depths behind US charts, as a grid.

BlueTopo is NOAA Office of Coast Survey's compilation of the best depths it
holds for US waters: its own multibeam surveys, port authorities' and the
Army Corps of Engineers' channel surveys, airborne lidar near the shore and,
where nothing better exists, older surveys interpolated. It comes as
GeoTIFF tiles 2 to 16 m apart, each with its uncertainty and, per pixel,
the survey it came from. It is public domain and free on AWS
(https://registry.opendata.aws/bluetopo/, bucket ``noaa-ocs-nationalbathymetry-pds``,
no key), refreshed as new surveys come in.

Where it covers a venue it beats both GEBCO and the charts: a chart keeps
a few soundings picked to keep ships off the bottom, BlueTopo keeps the
whole survey. Its tiles exist only for US waters.

Depths in BlueTopo are heights (negative under water) above the land
survey datum (NAVD 88 on the US mainland), not below chart datum. The
caller says how far mean sea level is above that datum: NOAA's tide
station datums list both (Los Angeles 9410660: MSL 2.028 m and NAVD88
1.229 m on station datum, so 0.799 m).

Reading the tiles needs ``tifffile`` (in the ``data`` extras).
"""

from __future__ import annotations

import re
import sqlite3
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

from .venue import keep_coast

BUCKET = "https://noaa-ocs-nationalbathymetry-pds.s3.amazonaws.com"
SCHEME_PREFIX = "BlueTopo/_BlueTopo_Tile_Scheme/"


def _get(url: str, timeout: float = 300.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "currentmodel"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return answer.read()


def tile_scheme(cache_dir: str | Path) -> Path:
    """The newest BlueTopo tile index (a GeoPackage of every tile with its link), fetched once into ``cache_dir``."""
    folder = Path(cache_dir)
    folder.mkdir(parents=True, exist_ok=True)
    listing = _get(f"{BUCKET}/?list-type=2&prefix={SCHEME_PREFIX}").decode("utf-8", "replace")
    names = sorted(re.findall(r"<Key>([^<]+\.gpkg)</Key>", listing))
    if not names:
        raise RuntimeError("BlueTopo's tile index was not found in the bucket")
    path = folder / names[-1].rsplit("/", 1)[-1]
    if not path.exists():
        for old in folder.glob("BlueTopo_Tile_Scheme_*.gpkg"):
            old.unlink()
        path.write_bytes(_get(f"{BUCKET}/{names[-1]}"))
    return path


def tiles_in(scheme: str | Path, south: float, north: float, west: float, east: float) -> list[tuple[str, str, str]]:
    """(tile, resolution, link) of every published tile that overlaps the box, finest first."""
    with sqlite3.connect(str(scheme)) as db:
        (table,) = db.execute("select table_name from gpkg_contents where data_type = 'features'").fetchone()
        rows = db.execute(
            f'select t.tile, t.Resolution, t.GeoTIFF_Link from "{table}" t join "rtree_{table}_geom" r on r.id = t.fid '
            "where r.maxx > ? and r.minx < ? and r.maxy > ? and r.miny < ? and t.GeoTIFF_Link is not null",
            (west, east, south, north),
        ).fetchall()
    return sorted(rows, key=lambda row: (float(re.sub(r"[^0-9.]", "", row[1] or "99") or 99), row[0]))


def fetch_tiles(scheme: str | Path, south: float, north: float, west: float, east: float, cache_dir: str | Path, log=None) -> list[Path]:
    """Download the tiles over the box into ``cache_dir`` (kept between runs), finest first."""
    log = log or (lambda message: None)
    folder = Path(cache_dir)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for tile, resolution, link in tiles_in(scheme, south, north, west, east):
        path = folder / link.rsplit("/", 1)[-1]
        if not path.exists():
            for old in folder.glob(f"BlueTopo_{tile}_*.tiff"):
                old.unlink()  # an older issue of the same tile
            log(f"fetching BlueTopo tile {tile} ({resolution})")
            path.write_bytes(_get(link))
        paths.append(path)
    return paths


# --- UTM on the GRS 80 ellipsoid (NAD 83), Krüger's series: millimetres across a zone.
_A, _F = 6378137.0, 1 / 298.257222101
_N = _F / (2 - _F)
_A_HAT = _A / (1 + _N) * (1 + _N**2 / 4 + _N**4 / 64)
_ALPHA = (
    _N / 2 - 2 * _N**2 / 3 + 5 * _N**3 / 16,
    13 * _N**2 / 48 - 3 * _N**3 / 5,
    61 * _N**3 / 240,
)
_E = np.sqrt(_F * (2 - _F))


def to_utm(lat, lon, zone: int) -> tuple[np.ndarray, np.ndarray]:
    """Easting and northing in metres of points in the northern hemisphere's UTM ``zone``."""
    phi, lam = np.radians(np.asarray(lat, dtype=float)), np.radians(np.asarray(lon, dtype=float) - (6 * zone - 183))
    t = np.sinh(np.arctanh(np.sin(phi)) - _E * np.arctanh(_E * np.sin(phi)))
    xi, eta = np.arctan2(t, np.cos(lam)), np.arctanh(np.sin(lam) / np.sqrt(1 + t**2))
    x, y = eta.copy(), xi.copy()
    for j, alpha in enumerate(_ALPHA, start=1):
        x += alpha * np.cos(2 * j * xi) * np.sinh(2 * j * eta)
        y += alpha * np.sin(2 * j * xi) * np.cosh(2 * j * eta)
    return 500000.0 + 0.9996 * _A_HAT * x, 0.9996 * _A_HAT * y


@dataclass
class Tile:
    """One tile's heights, averaged into blocks: ``heights[row, column]`` at easting ``east0 + step * column``, northing ``north0 - step * row``."""

    name: str
    zone: int
    east0: float
    north0: float
    step: float
    heights: np.ndarray  # metres above the land datum, NaN where the tile has no data

    def at(self, east: np.ndarray, north: np.ndarray) -> np.ndarray:
        column = np.floor((east - self.east0) / self.step).astype(int)
        row = np.floor((self.north0 - north) / self.step).astype(int)
        rows, columns = self.heights.shape
        inside = (row >= 0) & (row < rows) & (column >= 0) & (column < columns)
        out = np.full(np.shape(east), np.nan)
        out[inside] = self.heights[row[inside], column[inside]]
        return out


def read_tile(path: str | Path, block_m: float = 25.0) -> Tile:
    """A BlueTopo GeoTIFF's heights, averaged over blocks about ``block_m`` across (the gaps left out of each mean)."""
    import tifffile

    with tifffile.TiffFile(str(path)) as tiff:
        page = tiff.pages[0]
        scale = page.tags["ModelPixelScaleTag"].value
        tie = page.tags["ModelTiepointTag"].value
        keys = page.tags["GeoKeyDirectoryTag"].value
        projected = [keys[i + 3] for i in range(4, len(keys), 4) if keys[i] == 3072]
        if not projected or not 26901 <= projected[0] <= 26923:
            raise ValueError(f"{path}: expected a NAD83 UTM tile, found projection {projected}")
        heights = page.asarray()
        heights = np.asarray(heights[..., 0] if heights.ndim == 3 else heights, dtype=np.float32)
    pixel = float(scale[0])
    factor = max(1, int(round(block_m / pixel)))
    rows, columns = (heights.shape[0] // factor) * factor, (heights.shape[1] // factor) * factor
    blocks = heights[:rows, :columns].reshape(rows // factor, factor, columns // factor, factor)
    good = np.isfinite(blocks) & (np.abs(blocks) < 1e5)
    total = np.where(good, blocks, 0.0).sum(axis=(1, 3))
    count = good.sum(axis=(1, 3))
    # A block needs most of its pixels: a block half on the breakwater, half on the sea floor would be neither.
    mean = np.where(count >= 0.5 * factor * factor, total / np.maximum(count, 1), np.nan)
    return Tile(Path(path).stem, projected[0] - 26900, float(tie[3]), float(tie[4]), pixel * factor, mean)


def bluetopo_depth_source(
    tiles: Sequence[Tile | str | Path],
    base: Callable | None = None,
    mean_sea_level_above_datum_m: float = 0.0,
    block_m: float = 25.0,
    shallowest_m: float = 1.0,
) -> Callable:
    """A ``depth_source`` from BlueTopo tiles, laid over ``base`` (charts or GEBCO) where the tiles have nothing.

    Tiles are tried in the order given, finest first (as :func:`fetch_tiles`
    returns them). Points the tiles put above mean sea level (a breakwater's
    crest, a beach) are left to ``base``, whose coastline (``water`` and
    ``barriers``, see :mod:`currentmodel.charts`) the source keeps.
    """
    tiles = [tile if isinstance(tile, Tile) else read_tile(tile, block_m) for tile in tiles]
    if not tiles:
        raise ValueError("no BlueTopo tiles")
    rise = float(mean_sea_level_above_datum_m)

    def source(lat, lon):
        lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
        height = np.full(lat.shape, np.nan)
        for zone in sorted({tile.zone for tile in tiles}):
            east, north = to_utm(lat, lon, zone)
            for tile in tiles:
                if tile.zone == zone:
                    height = np.where(np.isnan(height), tile.at(east, north), height)
        depth = rise - height
        depth = np.where(depth > 0.0, np.maximum(depth, shallowest_m), np.nan)
        if base is not None:
            depth = np.where(np.isnan(depth), np.asarray(base(lat, lon), dtype=float), depth)
        return depth

    source.tiles = tiles
    return keep_coast(base, source)
