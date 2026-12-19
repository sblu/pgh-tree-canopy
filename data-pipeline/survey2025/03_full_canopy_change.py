"""
03_full_canopy_change.py

Builds the "Full Canopy Layer" vector tiles for each period: every patch of
canopy classified as no change / gain / loss between the period's start and
end year.

Method, per period:
  1. Classify each 1-ft pixel of the combined canopy raster:
        1 = no change (canopy in both years)   2 = gain   3 = loss
     When a survey lies between start and end (2015–2025 has 2020), gain and
     loss are each split by it: a pixel that had already changed by the
     middle survey is tagged with that interval (change_start / change_end =
     2015 / 2020), otherwise with the later one (2020 / 2025). The web app
     colours by change_end (light = 2015–2020, dark = 2020–2025).
  2. Generalize to 2-ft cells by majority vote and sieve away patches
     smaller than 100 sq ft. At the map's maximum zoom one screen pixel is
     about 1.5 ft, so this loses nothing visible while cutting the polygon
     count several-fold.
  3. Polygonize, simplify by 2 ft, reproject to WGS84 and tile with
     tippecanoe (zoom 10–18).

Polygons are cut at processing-tile edges (every 8,192 ft); `acres` is the
area of each piece. For QGIS inspection use the source raster
output_2025/intermediate/canopy_code_2015_2020_2025.tif directly.

Usage:
  python3 data-pipeline/survey2025/03_full_canopy_change.py      # ~40 min
  python3 data-pipeline/survey2025/03_full_canopy_change.py --periods 2015_2025

Outputs (per period P):
  output_2025/P/canopy_change/canopy_change_all.pmtiles
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import shapes, sieve
from rasterio.transform import Affine
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg

WORKERS = 8
CELL_FT = 2                 # generalized cell size
SIEVE_CELLS = 25            # 25 cells × 4 sq ft = 100 sq ft
SIMPLIFY_FT = 2.0
LAYER_NAME = "canopy_change_all"
CHANGE_LABELS = {1: "no_change", 2: "gain", 3: "loss"}
PARTS_DIR = cfg.INTERMEDIATE_DIR / "full_canopy_parts"
PERIODS = list(cfg.PERIODS)          # narrowed by --periods

G = {}


def log(msg: str) -> None:
    print(msg, flush=True)


def _to_wgs84(xy):
    lon, lat = G["tr"].transform(xy[:, 0], xy[:, 1])
    return np.column_stack([np.round(lon, 6), np.round(lat, 6)])


def process_tile(tile):
    c, r, w, h = tile
    if "src" not in G:
        G["src"] = rasterio.open(cfg.CANOPY_CODE_TIF)
        G["tr"] = Transformer.from_crs(cfg.CRS_COMPUTE, cfg.CRS_WEB, always_xy=True)
        G["out"] = {
            pid: open(PARTS_DIR / pid / f"part_{os.getpid()}.geojsonl", "a")
            for pid, _, _ in PERIODS
        }
    src = G["src"]
    code = src.read(1, window=Window(c, r, w, h))
    counts = {pid: 0 for pid, _, _ in PERIODS}
    if not code.any():
        return counts
    x0, y0 = src.transform.c, src.transform.f
    transform = Affine(CELL_FT, 0, x0 + c, 0, -CELL_FT, y0 - r)
    hh, ww = h // CELL_FT, w // CELL_FT

    for pid, start, end in PERIODS:
        s = (code & cfg.YEAR_BIT[start]) > 0
        e = (code & cfg.YEAR_BIT[end]) > 0
        if not (s.any() or e.any()):
            continue
        # Classes: 0 none, 1 no change, 2 gain, 3 loss; with a middle survey
        # 2/3 mean "changed by the middle survey" and 4/5 "changed after it".
        mids = [y for y in cfg.YEARS if start < y < end]
        if mids:
            m_ = (code & cfg.YEAR_BIT[mids[0]]) > 0
            masks = (~s & ~e, s & e, ~s & e & m_, s & ~e & ~m_, ~s & e & ~m_, s & ~e & m_)
            years = {2: (start, mids[0]), 3: (start, mids[0]), 4: (mids[0], end), 5: (mids[0], end)}
        else:
            masks = (~s & ~e, s & e, ~s & e, s & ~e)
            years = {2: (start, end), 3: (start, end)}
        # per-class cell counts → majority class per 2-ft cell (ties → lower class id)
        votes = np.empty((len(masks), hh, ww), np.uint8)
        for k, m in enumerate(masks):
            votes[k] = (m[:hh * CELL_FT, :ww * CELL_FT]
                        .reshape(hh, CELL_FT, ww, CELL_FT).sum(axis=(1, 3)))
        cls = votes.argmax(axis=0).astype(np.uint8)
        cls = sieve(cls, size=SIEVE_CELLS, connectivity=4)

        geoms, vals = [], []
        for geom, val in shapes(cls, mask=cls > 0, connectivity=4, transform=transform):
            geoms.append(geom)
            vals.append(int(val))
        if not geoms:
            continue
        polys = shapely.from_geojson([_json_dumps(g) for g in geoms])
        acres = shapely.area(polys) / cfg.SQ_FT_PER_ACRE
        polys = shapely.simplify(polys, SIMPLIFY_FT, preserve_topology=True)
        polys = shapely.transform(polys, _to_wgs84)
        gj = shapely.to_geojson(polys)
        out = G["out"][pid]
        def props(v):
            if v == 1:
                return '"change":1,"change_class":"no_change"'
            ch = 2 if v in (2, 4) else 3
            cs, ce = years[v]
            return (f'"change":{ch},"change_class":"{CHANGE_LABELS[ch]}",'
                    f'"change_start":{cs},"change_end":{ce}')
        out.write("".join(
            f'{{"type":"Feature","properties":{{{props(v)},'
            f'"acres":{a:.4f}}},"geometry":{g}}}\n'
            for v, a, g in zip(vals, acres, gj)
        ))
        out.flush()
        counts[pid] = len(vals)
    return counts


def _json_dumps(geom_dict):
    import json
    return json.dumps(geom_dict)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--periods", nargs="+", choices=[p for p, _, _ in cfg.PERIODS],
                    help="only rebuild these periods (default: all)")
    args = ap.parse_args()
    if args.periods:
        PERIODS[:] = [p for p in cfg.PERIODS if p[0] in args.periods]
    t0 = time.time()
    if not cfg.CANOPY_CODE_TIF.exists():
        print(f"ERROR: missing input: {cfg.CANOPY_CODE_TIF}", file=sys.stderr)
        sys.exit(1)
    if subprocess.run(["tippecanoe", "--version"], capture_output=True).returncode != 0:
        print("ERROR: tippecanoe not found.", file=sys.stderr)
        sys.exit(1)

    if PARTS_DIR.exists():
        shutil.rmtree(PARTS_DIR)
    for pid, _, _ in PERIODS:
        (PARTS_DIR / pid).mkdir(parents=True)

    with rasterio.open(cfg.CANOPY_CODE_TIF) as src:
        tiles = list(cfg.iter_tiles(src.width, src.height))

    log(f"Polygonizing {len(tiles)} tiles with {WORKERS} workers …")
    totals = {pid: 0 for pid, _, _ in PERIODS}
    with Pool(WORKERS) as pool:
        for i, counts in enumerate(pool.imap_unordered(process_tile, tiles), 1):
            for pid, n in counts.items():
                totals[pid] += n
            if i % 25 == 0 or i == len(tiles):
                el = time.time() - t0
                log(f"  tile {i}/{len(tiles)}  elapsed {el/60:.1f} min  "
                    f"~{el/i*(len(tiles)-i)/60:.1f} min remaining")

    for pid, start, end in PERIODS:
        parts = sorted((PARTS_DIR / pid).glob("*.geojsonl"))
        size = sum(p.stat().st_size for p in parts) / 1e9
        out_dir = cfg.period_dir(pid) / "canopy_change"
        out_dir.mkdir(parents=True, exist_ok=True)
        dest = out_dir / f"{LAYER_NAME}.pmtiles"
        log(f"\n{start}–{end}: {totals[pid]:,} polygons ({size:.1f} GB GeoJSON) → tippecanoe …")
        t = time.time()
        cmd = [
            "tippecanoe", "--output", str(dest), "--layer", LAYER_NAME,
            "--minimum-zoom", "10", "--maximum-zoom", "18",
            "--drop-smallest-as-needed", "--simplification=4",
            "--read-parallel", "--force",
        ] + [str(p) for p in parts]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"ERROR: tippecanoe failed:\n{res.stderr[-3000:]}", file=sys.stderr)
            sys.exit(1)
        log(f"  ✓ {dest.name}  ({dest.stat().st_size / 1e6:.0f} MB, {(time.time()-t)/60:.1f} min)")

    log("\nRemoving intermediate GeoJSON parts …")
    shutil.rmtree(PARTS_DIR)
    log(f"Done in {(time.time()-t0)/60:.1f} min.")


if __name__ == "__main__":
    main()
