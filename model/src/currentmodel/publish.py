"""Publish the models as maps the app can draw.

The app shows a venue's current as an animated map and lets the sailor
switch between models. It cannot run the models, so each evening this module
runs them and writes what the app needs: for every model and every day, the
current on a regular grid of latitude and longitude at each hour, packed
small; and one manifest that says which models and days exist.

Each day's file is built the evening before from forecasts, the same way
:mod:`currentmodel.dayahead` does. That is what makes the app's validation
honest: when a reading is compared with a model, it is compared with what
the model said before the day began.

The models published:

``day-ahead``   the venue physics model run on the forecasts, plus the share
                of the surface water that follows the wind (the default)
``physics``     the venue physics model alone: tide, weather-driven level,
                coastal drift, local wind on the whole water column
``tide``        the venue physics model with the tide only
``global``      NOAA's global ocean model as published
``wind``        the wind-following share alone, the same everywhere
``wind-memory`` Current Coach's return-flow model: physics plus the wind
                share, plus water flowing back after days of wind ease
                (:class:`~currentmodel.variants.WindMemory`), with the
                weights the Hong Kong readings gave

File format (little-endian), one file per model and UTC day::

    bytes 0-3    "CCM1"
    4-5          rows (south to north)        uint16
    6-7          columns (west to east)       uint16
    8-9          frames                       uint16
    10-11        flags; bit 0: the rest is raw DEFLATE   uint16
    12-15        metres per second per unit   float32
    16-          for each frame: east-going plane, then north-going plane,
                 each rows x columns int16, row 0 the southernmost;
                 -32768 where there is no water or no answer

Frames are hourly from 00:00 to 24:00 UTC (25 of them), so a file answers
for any time of its day on its own.

The manifest also carries the venue's coastline, finer than the map, so the
app can end the colour at the shore and not at the edge of a 300 m cell:
``venue.mask`` holds ``detail`` (points per map cell each way), ``rows`` and
``cols`` (``(map rows - 1) * detail + 1`` and likewise), and ``data``: one
bit per point, 1 for water, rows from the south, each row padded to a whole
byte with the most significant bit first, then raw DEFLATE, then base64.

No map sends water through that coastline. Before a day is packed, the part
of every model's current that crosses the shore is taken out close to land
(:mod:`currentmodel.shore`); the wind-following share and the global model
know nothing of this venue's coast otherwise.

Run it each evening, to a folder or to the server that hands the maps to
the app::

    python -m currentmodel.publish --venue hong-kong --name "Hong Kong" \\
        --lat 22.28 --lon 114.36 --width-km 44 --height-km 38 --out maps --cache cache

    CURRENT_MODELS_UPLOAD_TOKEN=... python -m currentmodel.publish ... --server https://example.com

``--days 2026-11-23,2026-11-24`` builds past days instead, each from what
had been issued the evening before it.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import struct
import time as _time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence

import numpy as np

from .build import SPINUP_S, build_suite
from .correction import Conditions
from .dayahead import WIND_AVERAGE_S, WIND_FRACTION, WIND_SOURCES, assemble
from .models import Blend, WindDrift
from .variants import WindMemory
from .shore import REACH_M, Shore
from .venue import elevation, keep_coast
from .geo import to_xy
from .wind import forecast_wind

HOUR_S = 3600.0
DAY_S = 86400.0
MAGIC = b"CCM1"
MISSING = -32768
SCALE = 0.005  # m/s per unit: steps of 0.01 kn, a tenth of what a reading can resolve, and a third the size of finer steps
FRAMES_PER_DAY = 25
FLAG_DEFLATE = 1
KEEP_DAYS = 10
LEAD_IN_S = 12 * HOUR_S
LAND_ABOVE_M = 0.5
MASK_DETAIL = 4  # coastline points per map cell, each way: 75 m for a 300 m map
MASK_SPACING_M = 75.0  # finer maps take fewer coastline points per cell, so the coastline stays about this fine
API_PATH = "/api/current-models"

ATTRIBUTION = [
    "NOAA STOFS-2D-Global ocean model",
    "ECMWF open data (IFS, AIFS), CC BY 4.0",
    "NOAA GFS weather model",
    "GEBCO 2026 Grid depths",
    "Coastline from Mapzen terrain tiles",
]


@dataclass(frozen=True)
class ModelInfo:
    id: str
    name: str
    summary: str
    factors: tuple[str, ...]


MODELS = (
    ModelInfo(
        "day-ahead",
        "Physics + wind",
        "Our physics model of the venue run on the evening's forecasts, plus the surface water the wind pushes along.",
        ("tide", "coastline and depths", "weather-driven sea level", "coastal drift", "forecast wind"),
    ),
    ModelInfo(
        "physics",
        "Physics only",
        "Our physics model of the venue without the wind-pushed surface layer.",
        ("tide", "coastline and depths", "weather-driven sea level", "coastal drift"),
    ),
    ModelInfo(
        "tide",
        "Tide only",
        "Our physics model driven by the tide alone. What a tide atlas would show.",
        ("tide", "coastline and depths"),
    ),
    ModelInfo(
        "global",
        "NOAA global",
        "NOAA's worldwide ocean model as published, about 3 km between points outside the United States.",
        ("tide", "wind", "air pressure"),
    ),
    ModelInfo(
        "wind",
        "Wind drift only",
        "Two percent of the forecast wind, the same everywhere. The simplest model that follows the wind.",
        ("forecast wind",),
    ),
    ModelInfo(
        "wind-memory",
        "Physics + wind + return flow",
        "Physics + wind, plus the water that flows back when days of wind ease, as the readings showed after the late-November northerlies.",
        ("tide", "coastline and depths", "weather-driven sea level", "coastal drift", "forecast wind", "wind of the last 3 days"),
    ),
)

# Weights of the wind-memory model, fitted to 96 readings east of Clearwater Bay (15 to 26 Nov 2026).
MEMORY_WEIGHTS = {"physics": 1.06, "wind": 0.015, "memory": -0.033}
MEMORY_S = 72 * HOUR_S
DEFAULT_MODEL = "day-ahead"


@dataclass(frozen=True)
class MapGrid:
    """A regular grid of latitude and longitude: cell centres from south-west to north-east."""

    south: float
    north: float
    west: float
    east: float
    rows: int
    cols: int

    @classmethod
    def around(cls, lat: float, lon: float, width_m: float, height_m: float, step_m: float = 300.0) -> "MapGrid":
        half_lat = 0.5 * height_m / 111_320.0
        half_lon = 0.5 * width_m / (111_320.0 * np.cos(np.radians(lat)))
        rows = max(2, int(round(height_m / step_m)) + 1)
        cols = max(2, int(round(width_m / step_m)) + 1)
        return cls(lat - half_lat, lat + half_lat, lon - half_lon, lon + half_lon, rows, cols)

    def points(self):
        """Latitude and longitude of every point, each of shape (rows, cols)."""
        lats = np.linspace(self.south, self.north, self.rows)
        lons = np.linspace(self.west, self.east, self.cols)
        return np.meshgrid(lats, lons, indexing="ij")

    def as_dict(self) -> dict:
        return {
            "south": round(self.south, 6), "north": round(self.north, 6),
            "west": round(self.west, 6), "east": round(self.east, 6),
            "rows": self.rows, "cols": self.cols,
        }


def day_start(day: str) -> float:
    """Epoch seconds of 00:00 UTC on ``day`` (YYYY-MM-DD)."""
    return dt.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp()


def day_name(time: float) -> str:
    return dt.datetime.fromtimestamp(time, dt.timezone.utc).strftime("%Y-%m-%d")


def frame_times(day: str) -> np.ndarray:
    return day_start(day) + HOUR_S * np.arange(FRAMES_PER_DAY)


def sample(model, grid: MapGrid, times: Sequence[float], water: np.ndarray | None = None):
    """The model's current on the map grid at each time: two arrays (times, rows, cols) in m/s, NaN where none."""
    lats, lons = grid.points()
    u = np.full((len(times), grid.rows, grid.cols), np.nan)
    v = np.full_like(u, np.nan)
    for index, time in enumerate(times):
        a, b = model.velocity(lats, lons, np.full(lats.shape, float(time)))
        u[index], v[index] = a, b
    if water is not None:
        u[:, ~water] = np.nan
        v[:, ~water] = np.nan
    return u, v


def pack(u: np.ndarray, v: np.ndarray, compress: bool = True) -> bytes:
    """One day's file from arrays of shape (frames, rows, cols) in m/s."""
    if u.shape != v.shape or u.ndim != 3:
        raise ValueError("u and v must both have shape (frames, rows, cols)")
    frames, rows, cols = u.shape
    planes = np.stack([u, v], axis=1)  # frame, (u, v), row, col
    missing = ~np.isfinite(planes)
    units = np.clip(np.rint(np.where(missing, 0.0, planes) / SCALE), MISSING + 1, 32767).astype("<i2")
    units[missing] = MISSING
    body = units.tobytes()
    if compress:
        packer = zlib.compressobj(9, zlib.DEFLATED, -15)
        body = packer.compress(body) + packer.flush()
    header = MAGIC + struct.pack("<HHHHf", rows, cols, frames, FLAG_DEFLATE if compress else 0, SCALE)
    return header + body


def unpack(data: bytes):
    """The arrays (frames, rows, cols) in m/s, NaN where missing, from one day's file."""
    if data[:4] != MAGIC:
        raise ValueError("not a current map file")
    rows, cols, frames, flags, scale = struct.unpack("<HHHHf", data[4:16])
    body = data[16:]
    if flags & FLAG_DEFLATE:
        body = zlib.decompress(body, -15)
    units = np.frombuffer(body, dtype="<i2").reshape(frames, 2, rows, cols)
    values = np.where(units == MISSING, np.nan, units * float(scale))
    return values[:, 0], values[:, 1]


def water_mask(grid: MapGrid, detail: int = MASK_DETAIL, cache_dir: str | Path | None = None, charted=None, barriers=None) -> np.ndarray:
    """Where the sea is, ``detail`` times finer than the map: True for water, row 0 the southernmost.

    From the same elevation tiles that give the physics model its coast
    (about 30 m at their finest), so the two agree; where ``charted(lat, lon)``
    (a chart depth source's ``water``) knows better, from the charts.
    ``barriers`` (a chart depth source's ``barriers``) adds the breakwaters
    and small islands, which are too narrow to show up otherwise.
    """
    lats = np.linspace(grid.south, grid.north, (grid.rows - 1) * detail + 1)
    lons = np.linspace(grid.west, grid.east, (grid.cols - 1) * detail + 1)
    lat, lon = np.meshgrid(lats, lons, indexing="ij")
    # The same threshold as the physics grid: water reads zero in these tiles, give or take specks of noise.
    water = np.asarray(elevation(lat, lon, 12, cache_dir)) <= LAND_ABOVE_M
    if charted is not None:
        verdict = np.asarray(charted(lat, lon), dtype=float)
        water = np.where(np.isnan(verdict), water, verdict > 0.5)
    if barriers is not None:
        lat0, lon0 = 0.5 * (grid.south + grid.north), 0.5 * (grid.west + grid.east)
        x, y = to_xy(lat, lon, lat0, lon0)
        cell = float(min(np.diff(lats).min() * 111_195.0, np.diff(x[0]).min()))
        x0, y0 = float(x.min()), float(y.min())
        rows, columns = int(np.ceil((y.max() - y0) / cell)) + 1, int(np.ceil((x.max() - x0) / cell)) + 1
        blocked = np.asarray(barriers(lat0, lon0, x0, y0, cell, rows, columns), dtype=bool)
        row = np.clip(np.rint((y - y0) / cell).astype(int), 0, rows - 1)
        column = np.clip(np.rint((x - x0) / cell).astype(int), 0, columns - 1)
        water = water & ~blocked[row, column]
    return water


def mask_detail(step_m: float) -> int:
    """Coastline points per map cell, each way: :data:`MASK_DETAIL` for a 300 m map, fewer for a finer one."""
    return max(1, min(MASK_DETAIL, int(np.ceil(step_m / MASK_SPACING_M - 1e-9))))


def shore_for(grid: MapGrid, water: np.ndarray, detail: int = MASK_DETAIL, reach_m: float | None = None) -> Shore:
    """The coast as each point of the map sees it, from the coastline :func:`water_mask` drew.

    ``reach_m`` is how far from land the shore steers the current: by
    default two of the map's steps, which is :data:`~currentmodel.shore.REACH_M`
    for a 300 m map. A finer map shows the physics model's own flow closer
    in, where it follows the coast already.
    """
    step_north = (grid.north - grid.south) * 111_320.0 / max(water.shape[0] - 1, 1)
    step_east = (grid.east - grid.west) * 111_320.0 * np.cos(np.radians(0.5 * (grid.south + grid.north))) / max(water.shape[1] - 1, 1)
    if reach_m is None:
        reach_m = 2.0 * detail * min(step_north, step_east) if water.shape[0] > 1 else REACH_M
    return Shore.from_mask(water, detail, step_north, step_east, reach_m=reach_m)


def pack_mask(water: np.ndarray, detail: int) -> dict:
    """The coastline as the manifest carries it (see the top of this module)."""
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    bits = np.packbits(np.asarray(water, dtype=bool), axis=1).tobytes()
    data = packer.compress(bits) + packer.flush()
    return {"detail": int(detail), "rows": int(water.shape[0]), "cols": int(water.shape[1]), "data": base64.b64encode(data).decode("ascii")}


def unpack_mask(entry: Mapping) -> np.ndarray:
    bits = np.frombuffer(zlib.decompress(base64.b64decode(entry["data"]), -15), dtype=np.uint8)
    return np.unpackbits(bits.reshape(entry["rows"], -1), axis=1)[:, : entry["cols"]].astype(bool)


GRID_KEYS = ("south", "north", "west", "east", "rows", "cols")


def same_grid(a: Mapping, b: Mapping) -> bool:
    """Whether two manifests' venues describe the same map grid."""
    return all(a.get(key) == b.get(key) for key in GRID_KEYS)


def merge_manifest(old: Mapping | None, new: Mapping, keep_days: int = KEEP_DAYS, today: str | None = None) -> dict:
    """The new manifest with the days of the old one that it does not replace.

    Days more than ``keep_days`` before ``today`` drop out: the app
    validates against the last week, and the store should not grow for ever.
    If the venue's map grid changed (a new box or spacing), the old days
    drop out too: their files are on the old grid and the manifest describes
    one grid for all of them.
    """
    merged = json.loads(json.dumps(new))
    before = {model["id"]: model for model in (old or {}).get("models", [])}
    if old and not same_grid(old.get("venue", {}), new.get("venue", {})):
        before = {}
    first = day_name(day_start(today or day_name(_time.time())) - keep_days * DAY_S)
    for model in merged["models"]:
        days = {entry["day"]: entry for entry in before.get(model["id"], {}).get("days", [])}
        days.update({entry["day"]: entry for entry in model["days"]})
        model["days"] = [days[day] for day in sorted(days) if day >= first]
    return merged


def merge_index(old: Mapping | None, venue: Mapping) -> dict:
    """The list of venues with this one added or replaced."""
    venues = [entry for entry in (old or {}).get("venues", []) if entry.get("id") != venue["id"]]
    return {"version": 1, "venues": sorted(venues + [dict(venue)], key=lambda entry: entry["id"])}


class Folder:
    """Publish into a folder on disk, laid out as the server lays it out."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def get(self, path: str) -> bytes | None:
        file = self.root / path
        return file.read_bytes() if file.exists() else None

    def put(self, path: str, data: bytes) -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)


class Server:
    """Publish to the server that hands the maps to the app. ``token`` is its publishing token."""

    def __init__(self, base_url: str, token: str, tries: int = 4):
        self.base = base_url.rstrip("/") + API_PATH
        self.token = token
        self.tries = tries

    def _request(self, method: str, path: str, data: bytes | None = None) -> bytes | None:
        headers = {"Authorization": f"Bearer {self.token}"}
        if data is not None:
            headers["Content-Type"] = "application/json" if path.endswith(".json") else "application/octet-stream"
        for attempt in range(self.tries):
            request = urllib.request.Request(f"{self.base}/{path}", data=data, method=method, headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    return response.read()
            except urllib.error.HTTPError as problem:
                if problem.code == 404 and method == "GET":
                    return None
                if problem.code < 500 or attempt == self.tries - 1:
                    raise RuntimeError(f"{method} {path}: the server answered {problem.code}") from None
            except (urllib.error.URLError, TimeoutError):
                if attempt == self.tries - 1:
                    raise
            _time.sleep(2.0 * 2**attempt)
        return None

    def get(self, path: str) -> bytes | None:
        return self._request("GET", path)

    def put(self, path: str, data: bytes) -> None:
        self._request("PUT", path, data)


def models_for(suite, wind: Conditions, lat: float, lon: float) -> dict:
    """The published models from a built suite and the wind forecast."""
    return {
        "day-ahead": assemble(suite["venue-weather"], wind, lat, lon),
        "physics": suite["venue-weather"],
        "tide": suite["venue-tide"],
        "global": suite["global"],
        "wind": WindDrift(wind, lat, lon, WIND_FRACTION, average_s=WIND_AVERAGE_S),
        "wind-memory": Blend(
            [suite["venue-weather"], WindDrift(wind, lat, lon, 1.0, average_s=WIND_AVERAGE_S), WindMemory(wind, lat, lon, memory_s=MEMORY_S)],
            [MEMORY_WEIGHTS["physics"], MEMORY_WEIGHTS["wind"], MEMORY_WEIGHTS["memory"]],
            ["physics", "wind", "memory"],
        ),
    }


def corrected_suite(suite, stations: Mapping[str, tuple[float, float]], start: float, end: float, log: Callable[[str], None] | None = None):
    """The suite's physics models corrected near NOAA current stations, as a plain mapping; the suite unchanged if the predictions cannot be read."""
    from .baseline import load_noaa_current_predictions
    from .corrections import StationCorrected, fit_station_corrections

    log = log or (lambda message: None)
    models = {name: suite[name] for name in ("global", "venue-tide", "venue-weather")}
    try:
        reference = load_noaa_current_predictions(dict(stations), start - DAY_S, end + DAY_S)
    except Exception as problem:  # the maps still work uncorrected
        log(f"  NOAA current predictions not available ({problem}); physics left uncorrected")
        return models
    fits = fit_station_corrections(models["venue-tide"], reference, start + SPINUP_S / 2, end, list(stations))
    for c in fits:
        log(f"  {c.name}: physics x{c.gain:.2f}, {c.shift_s / 60:+.0f} min to match NOAA")
    for name in ("venue-tide", "venue-weather"):
        models[name] = StationCorrected(models[name], fits)
    return models


def issue_hour_utc(lon: float) -> int:
    """The UTC hour that is about 18:00 by the sun at this longitude: the evening's build."""
    return int(round(18.0 - lon / 15.0)) % 24


def issued_for(day: str, lon: float) -> float:
    """When the forecast for UTC day ``day`` is built: about 18:00 by the sun on the venue's evening before it.

    East of about 90 degrees west that evening falls on the UTC day before
    (Hong Kong 10:00, Miami 23:00). Further west it falls after midnight UTC
    on ``day`` itself (Long Beach 02:00), since that UTC day holds the
    venue's next afternoon and its sailing.
    """
    return day_start(day) - DAY_S + round(18.0 - lon / 15.0) * HOUR_S


def next_forecast_day(now: float, lon: float) -> str:
    """The first UTC day whose forecast is due at ``now``: the one :func:`issued_for` builds on this evening."""
    return day_name(now - round(18.0 - lon / 15.0) * HOUR_S + DAY_S)


def build_days(
    lat: float,
    lon: float,
    width_m: float,
    height_m: float,
    days: Sequence[str],
    grid: MapGrid,
    issued_before: float | None = None,
    cache_dir: str | Path | None = None,
    wind_sources: Sequence[str] = WIND_SOURCES,
    log: Callable[[str], None] | None = None,
    shore: Shore | None = None,
    current_stations: Mapping[str, tuple[float, float]] | None = None,
    **build_options,
) -> dict[str, dict[str, bytes]]:
    """Each model's file for each of ``days`` (consecutive UTC days), from one run of the models.

    Returns ``{model id: {day: file bytes}}``. With ``issued_before`` only
    forecasts issued by then are used. With ``shore`` no model's current
    crosses the coast. With ``current_stations`` (NOAA current prediction
    stations, id to (lat, lon)) the physics models are corrected near each
    station to NOAA's predicted strength and timing (see
    :mod:`currentmodel.corrections`).
    """
    log = log or (lambda message: None)
    cache = Path(cache_dir) if cache_dir else None
    start = day_start(days[0]) - LEAD_IN_S
    end = day_start(days[-1]) + DAY_S
    log(f"reading the wind forecast ({', '.join(wind_sources)})")
    first = start - SPINUP_S - max(WIND_AVERAGE_S, MEMORY_S)
    try:
        wind = forecast_wind(lat, lon, first, end, tuple(wind_sources), cache / "wind" if cache else None, issued_before, log)
    except FileNotFoundError:
        log("  none of them could be read; using GFS")
        wind = forecast_wind(lat, lon, first, end, ("gfs",), cache / "wind" if cache else None, issued_before, log)
    suite, _ = build_suite(
        lat, lon, width_m, height_m, start, end,
        cache_dir=cache, wind=wind, models=("global", "venue-tide", "venue-weather"),
        log=log, issued_before=issued_before, **build_options,
    )
    if current_stations:
        suite = corrected_suite(suite, current_stations, start, end, log)
    models = models_for(suite, wind, lat, lon)
    lats, lons = grid.points()
    probe = day_start(days[0]) + 12 * HOUR_S
    water = np.isfinite(suite["venue-weather"].velocity(lats, lons, np.full(lats.shape, probe))[0])
    files: dict[str, dict[str, bytes]] = {info.id: {} for info in MODELS}
    for day in days:
        for info in MODELS:
            u, v = sample(models[info.id], grid, frame_times(day), water)
            if shore is not None:
                u, v = shore.along(u, v)
            files[info.id][day] = pack(u, v)
    return files


def manifest_for(
    venue: Mapping,
    grid: MapGrid,
    files: Mapping[str, Mapping[str, bytes]],
    kinds: Mapping[str, str],
    issued: Mapping[str, float],
    mask: Mapping | None = None,
    sources: Sequence[str] = (),
) -> dict:
    return {
        "version": 1,
        "venue": {**venue, **grid.as_dict(), **({"mask": dict(mask)} if mask else {})},
        "frameSeconds": int(HOUR_S),
        "framesPerDay": FRAMES_PER_DAY,
        "updated": int(_time.time()),
        "default": DEFAULT_MODEL,
        "models": [
            {
                "id": info.id, "name": info.name, "summary": info.summary, "factors": list(info.factors),
                "days": [
                    {"day": day, "kind": kinds[day], "issued": int(issued[day]), "bytes": len(data)}
                    for day, data in sorted(files[info.id].items())
                ],
            }
            for info in MODELS
        ],
        "attribution": ATTRIBUTION + [s for s in sources if s not in ATTRIBUTION],
    }


def publish(target, venue: Mapping, manifest: Mapping, files: Mapping[str, Mapping[str, bytes]], log: Callable[[str], None] | None = None, today: str | None = None) -> dict:
    """Write the day files, then the venue's manifest and the list of venues. Returns the merged manifest."""
    log = log or (lambda message: None)
    for model, by_day in files.items():
        for day, data in sorted(by_day.items()):
            target.put(f"{venue['id']}/{model}/{day}.bin", data)
            log(f"  {model} {day}: {len(data) / 1000:.0f} kB")
    path = f"{venue['id']}/manifest.json"
    old = target.get(path)
    merged = merge_manifest(json.loads(old) if old else None, manifest, today=today)
    target.put(path, json.dumps(merged, separators=(",", ":")).encode())
    old = target.get("index.json")
    listed = {key: value for key, value in merged["venue"].items() if key != "mask"}
    index = merge_index(json.loads(old) if old else None, listed)
    target.put("index.json", json.dumps(index, separators=(",", ":")).encode())
    return merged


def run(
    target,
    venue_id: str,
    name: str,
    lat: float,
    lon: float,
    width_m: float,
    height_m: float,
    days: Sequence[str] | None = None,
    now: float | None = None,
    step_m: float = 300.0,
    time_zone: str | None = None,
    cache_dir: str | Path | None = None,
    log: Callable[[str], None] | None = None,
    charted_water: Callable | None = None,
    charted_barriers: Callable | None = None,
    depth_sources: Sequence[str] = (),
    **build_options,
) -> dict:
    """Build and publish a venue.

    Without ``days`` this is the evening's run: tomorrow and the day after
    from the forecasts in hand now (and today too, the first time, marked as
    built after the fact). With ``days`` each past day is built from what
    had been issued the evening before it.
    """
    log = log or (lambda message: None)
    now = _time.time() if now is None else now
    grid = MapGrid.around(lat, lon, width_m, height_m, step_m)
    venue = {"id": venue_id, "name": name, "lat": lat, "lon": lon}
    if time_zone:
        venue["timeZone"] = time_zone
    mask = shore = None
    try:
        log("drawing the coastline")
        detail = mask_detail(step_m)
        coast = water_mask(grid, detail, Path(cache_dir) / "tiles" if cache_dir else None, charted_water, charted_barriers)
        mask, shore = pack_mask(coast, detail), shore_for(grid, coast, detail)
    except Exception as problem:  # the map still works without it, with a coarser shore
        log(f"  coastline not available ({problem})")
    common = dict(cache_dir=cache_dir, log=log, shore=shore, **build_options)
    files: dict[str, dict[str, bytes]] = {info.id: {} for info in MODELS}
    kinds: dict[str, str] = {}
    issued: dict[str, float] = {}
    if days:
        for day in days:
            at = issued_for(day, lon)
            log(f"{day}: from forecasts issued before {dt.datetime.fromtimestamp(at, dt.timezone.utc):%Y-%m-%d %H:%M} UTC")
            built = build_days(lat, lon, width_m, height_m, [day], grid, issued_before=min(at, now), **common)
            for model, by_day in built.items():
                files[model].update(by_day)
            kinds[day], issued[day] = "forecast", min(at, now)
    else:
        today = day_name(now)
        first = next_forecast_day(now, lon)
        ahead = [first, day_name(day_start(first) + DAY_S)]
        old = target.get(f"{venue_id}/manifest.json")
        previous = json.loads(old) if old else None
        if previous and not same_grid(previous.get("venue", {}), grid.as_dict()):
            previous = None  # a new grid: today's file must be rebuilt on it as well
        have = {entry["day"] for model in (previous["models"] if previous else []) for entry in model["days"]}
        wanted = ([] if today in have or today in ahead else [today]) + ahead
        log(f"building {', '.join(wanted)} from the forecasts in hand")
        files = build_days(lat, lon, width_m, height_m, wanted, grid, **common)
        for day in wanted:
            kinds[day], issued[day] = ("analysis" if day == today and day not in ahead else "forecast"), now
    sources = list(depth_sources) + (["NOAA electronic navigational charts (depths and coastline)"] if charted_water is not None else []) + (
        ["NOAA tidal current predictions"] if build_options.get("current_stations") else []
    )
    return publish(target, venue, manifest_for(venue, grid, files, kinds, issued, mask, sources), files, log, today=day_name(now))


NOAA_CHARTS = "https://charts.noaa.gov/ENCs/{cell}.zip"


def fetch_noaa_charts(cells: Sequence[str], folder: Path, log: Callable[[str], None] | None = None) -> list[Path]:
    """Download free NOAA chart cells (US ENC, public domain) into ``folder``, keeping copies already there."""
    import urllib.request

    log = log or (lambda message: None)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for cell in cells:
        path = folder / f"{cell}.zip"
        if not path.exists():
            log(f"fetching chart {cell}")
            request = urllib.request.Request(NOAA_CHARTS.format(cell=cell), headers={"User-Agent": "currentmodel"})
            path.write_bytes(urllib.request.urlopen(request, timeout=300).read())
        paths.append(path)
    return paths


def fetch_bluetopo(lat: float, lon: float, width_m: float, height_m: float, folder: Path, log: Callable[[str], None] | None = None) -> list[Path]:
    """NOAA BlueTopo survey tiles over the venue box (and a little beyond), finest first; kept in ``folder`` between runs."""
    from .bluetopo import fetch_tiles, tile_scheme

    reach_lat = 0.5 * height_m / 111_000.0 + 0.01
    reach_lon = 0.5 * width_m / (111_000.0 * np.cos(np.radians(lat))) + 0.01
    scheme = tile_scheme(folder)
    return fetch_tiles(scheme, lat - reach_lat, lat + reach_lat, lon - reach_lon, lon + reach_lon, folder, log=log)


def depth_refiner(
    base, charts: Sequence[Path], datum_m: float, max_depth_m: float | None, cell_m: float, log=None,
    bluetopo: Sequence[Path] = (), bluetopo_datum_m: float = 0.0, walls: bool = False, shallowest_m: float = 1.0,
):
    """GEBCO with charts laid over it, then BlueTopo's surveys over those, capped at ``max_depth_m``; the charts' coastline is kept.

    ``bluetopo_datum_m`` is how far mean sea level is above BlueTopo's
    datum (NAVD 88 on the US mainland); see :mod:`currentmodel.bluetopo`.
    ``walls`` closes the charts' breakwaters and small islands.
    ``shallowest_m`` is the least depth any water is given (see ``--drying``).
    """
    from .build import better_depths

    source = better_depths(base, charts, datum_m, cell_m=cell_m, log=log, walls=walls, shallowest_m=shallowest_m) if charts else base
    if bluetopo:
        from .bluetopo import bluetopo_depth_source

        (log or print)(f"depths from {len(bluetopo)} BlueTopo tiles")
        source = bluetopo_depth_source(bluetopo, source, bluetopo_datum_m, block_m=min(cell_m, 25.0), shallowest_m=shallowest_m)
    if source is None or max_depth_m is None:
        return source

    def capped(lat, lon):
        return np.minimum(np.asarray(source(lat, lon), dtype=float), max_depth_m)

    keep_coast(source, capped)
    return capped


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build a venue's current models and publish them as maps for the app.")
    parser.add_argument("--venue", required=True, help="short id, lower case letters, digits and dashes (hong-kong)")
    parser.add_argument("--name", required=True, help="the venue's name as the app shows it")
    parser.add_argument("--lat", type=float, required=True)
    parser.add_argument("--lon", type=float, required=True)
    parser.add_argument("--width-km", type=float, required=True)
    parser.add_argument("--height-km", type=float, required=True)
    parser.add_argument("--time-zone", default=None, help="the venue's time zone (Asia/Hong_Kong)")
    parser.add_argument("--days", default=None, help="past UTC days to build, comma separated (YYYY-MM-DD); default is the evening's run")
    parser.add_argument("--step-m", type=float, default=300.0, help="spacing of the published map in metres")
    parser.add_argument("--dx", type=float, default=200.0, help="cell size of the venue physics model in metres")
    parser.add_argument("--out", default=None, help="folder to publish into")
    parser.add_argument("--server", default=None, help="server to publish to; its token is read from CURRENT_MODELS_UPLOAD_TOKEN")
    parser.add_argument("--cache", default=None, help="folder to keep downloaded data in")
    parser.add_argument("--charts", default=None,
                        help="free NOAA chart cells to lay over GEBCO's depths, comma separated (US5MIACC,...); fetched from charts.noaa.gov")
    parser.add_argument("--chart-datum", type=float, default=0.0, help="how far mean sea level is above the charts' datum, in metres")
    parser.add_argument("--walls", action="store_true",
                        help="close the charts' breakwaters, moles and small islands cell by cell (they are narrower than a cell, so water would pass)")
    parser.add_argument("--bluetopo", type=float, default=None, metavar="MSL_ABOVE_NAVD88",
                        help="lay NOAA BlueTopo survey depths (US waters) over the charts; the value is how far mean sea level is above NAVD 88 there, in metres")
    parser.add_argument("--max-depth", type=float, default=None,
                        help="cap the model's depths here (m): water deeper than this hardly matters to the venue and slows the run")
    parser.add_argument("--manning", type=float, default=None, help="bottom roughness of the venue physics model (Manning n; default 0.025)")
    parser.add_argument("--drying", type=float, default=None, metavar="LEAST_DEPTH",
                        help="let shallow flats keep their real depth (down to this many metres below mean sea level) and dry out "
                             "at low water, instead of deepening every cell to 2 m; for venues with flats and channels cut through them")
    parser.add_argument("--nest", default=None,
                        help="finer grids inside the venue for channels narrower than its cells, as lat:lon:width_km:height_km:dx_m, "
                             "comma separated (25.6275:-80.175:8.03:16.1:50)")
    parser.add_argument("--closed", default=None,
                        help="water to close off, such as a lock the charts draw open, as lat:lon:radius_m, comma separated (28.4092:-80.6335:120)")
    parser.add_argument("--current-stations", default=None,
                        help="NOAA current prediction stations to correct the physics to, as ID:lat:lon, comma separated (MIH0901:25.764:-80.134)")
    args = parser.parse_args(argv)

    if bool(args.out) == bool(args.server):
        parser.error("give either --out or --server")
    if args.server:
        token = os.environ.get("CURRENT_MODELS_UPLOAD_TOKEN", "")
        if not token:
            parser.error("CURRENT_MODELS_UPLOAD_TOKEN is not set")
        target = Server(args.server, token)
    else:
        target = Folder(args.out)
    days = [day.strip() for day in args.days.split(",") if day.strip()] if args.days else None
    extra = {}
    cells = [c.strip() for c in args.charts.split(",") if c.strip()] if args.charts else []
    shallowest = 1.0
    if args.drying is not None:
        shallowest = max(float(args.drying), 0.01)
        extra.update(drying=True, min_depth=shallowest, shallowest_m=shallowest)
    if cells or args.max_depth or args.bluetopo is not None:
        paths = fetch_noaa_charts(cells, Path(args.cache or ".") / "charts", log=print) if cells else []
        if paths:
            from .charts import chart_depth_source, read_charts

            charted = chart_depth_source(
                read_charts(paths), None, args.chart_datum, cell_m=min(args.dx, 50.0), shallowest_m=shallowest, walls=args.walls
            )
            extra["charted_water"], extra["charted_barriers"] = charted.water, getattr(charted, "barriers", None)
        tiles = []
        if args.bluetopo is not None:
            tiles = fetch_bluetopo(args.lat, args.lon, args.width_km * 1000.0, args.height_km * 1000.0, Path(args.cache or ".") / "bluetopo", log=print)
            extra["depth_sources"] = ["NOAA BlueTopo survey depths"]
        extra["refine_depths"] = lambda base: depth_refiner(
            base, paths, args.chart_datum, args.max_depth, min(args.dx, 50.0), print, bluetopo=tiles, bluetopo_datum_m=args.bluetopo or 0.0, walls=args.walls,
            shallowest_m=shallowest,
        )
    if args.closed:
        from .venue import with_closures

        closures = [tuple(float(part) for part in item.strip().split(":")) for item in args.closed.split(",") if item.strip()]
        refine = extra.get("refine_depths")
        extra["refine_depths"] = lambda base: with_closures(refine(base) if refine else base, closures)
    if args.nest:
        extra["nests"] = [
            (float(la), float(lo), float(w) * 1000.0, float(h) * 1000.0, float(dx))
            for la, lo, w, h, dx in (item.strip().split(":") for item in args.nest.split(",") if item.strip())
        ]
    if args.manning is not None:
        extra["manning"] = args.manning
    if args.current_stations:
        stations = {}
        for item in args.current_stations.split(","):
            sid, la, lo = item.strip().split(":")
            stations[sid] = (float(la), float(lo))
        extra["current_stations"] = stations
    manifest = run(
        target, args.venue, args.name, args.lat, args.lon, args.width_km * 1000.0, args.height_km * 1000.0,
        days=days, step_m=args.step_m, time_zone=args.time_zone, cache_dir=args.cache, dx=args.dx, log=print, **extra,
    )
    count = sum(len(model["days"]) for model in manifest["models"])
    print(f"published {args.venue}: {len(manifest['models'])} models, {count} day files in the manifest")


if __name__ == "__main__":
    main()
