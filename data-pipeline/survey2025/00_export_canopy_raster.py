"""
00_export_canopy_raster.py

Exports the three canopy rasters (Canopy2015, Canopy2020, Canopy2025) from
the 2025 survey geodatabase into ONE aligned GeoTIFF whose pixel value
encodes canopy presence in each year as a bit:

    bit 0 (value 1) = canopy in 2015
    bit 1 (value 2) = canopy in 2020
    bit 2 (value 4) = canopy in 2025

So e.g. 3 = canopy in 2015 and 2020 but gone by 2025; 7 = canopy in all
three surveys. All later scripts (and QGIS) read this one file.

Grid: EPSG:2272, 1 US survey foot per pixel, origin of the 2015/2020
rasters. The 2025 raster's origin differs from that by a fraction of a
pixel (0.09 ft east, 0.67 ft north); it is snapped to the nearest whole
pixel, leaving a residual misalignment of at most 0.33 ft.

Usage:
  python3 data-pipeline/survey2025/00_export_canopy_raster.py     # ~10-20 min

Output:
  data-pipeline/output_2025/intermediate/canopy_code_2015_2020_2025.tif
"""

import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import Affine
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg
from gdb_raster import GdbRaster

WORKERS = 6

_rasters = None
_offsets = None


def grid_definition():
    """Common grid: 2015 origin, large enough to hold all three rasters."""
    ras = {y: GdbRaster(cfg.SOURCE_GDB, cfg.RASTER_NAME[y]) for y in cfg.YEARS}
    x0, _, _, y0, _, _ = ras[2015].geotransform
    offsets = {}
    width = height = 0
    for y, r in ras.items():
        gx, pw, _, gy, _, ph = r.geotransform
        assert abs(pw - 1.0) < 1e-9 and abs(ph + 1.0) < 1e-9, f"{r.name}: expected 1-ft pixels"
        # source col = grid col + dc ; source row = grid row + dr
        dc, dr = int(round(x0 - gx)), int(round(gy - y0))
        offsets[y] = (dc, dr)
        width = max(width, r.width - dc)
        height = max(height, r.height - dr)
    # round up to whole GeoTIFF blocks
    width = -(-width // cfg.BLOCK) * cfg.BLOCK
    height = -(-height // cfg.BLOCK) * cfg.BLOCK
    return (x0, y0), width, height, offsets


def _init(offsets):
    global _rasters, _offsets
    _rasters = {y: GdbRaster(cfg.SOURCE_GDB, cfg.RASTER_NAME[y]) for y in cfg.YEARS}
    _offsets = offsets


def _read_tile(tile):
    c, r, w, h = tile
    code = np.zeros((h, w), np.uint8)
    for y in cfg.YEARS:
        dc, dr = _offsets[y]
        a = _rasters[y].read_boundless(c + dc, r + dr, w, h)
        code |= (a == 1).astype(np.uint8) * cfg.YEAR_BIT[y]
    return tile, code


def main() -> None:
    if not cfg.SOURCE_GDB.exists():
        print(f"ERROR: 2025 survey geodatabase not found:\n  {cfg.SOURCE_GDB}", file=sys.stderr)
        sys.exit(1)

    (x0, y0), width, height, offsets = grid_definition()
    print(f"Source: {cfg.SOURCE_GDB}")
    print(f"Grid:   {width:,} x {height:,} px, origin ({x0:.3f}, {y0:.3f}) {cfg.CRS_COMPUTE}")
    for y in cfg.YEARS:
        print(f"  {cfg.RASTER_NAME[y]}: pixel offset (col,row) = {offsets[y]}")

    cfg.INTERMEDIATE_DIR.mkdir(parents=True, exist_ok=True)
    tiles = list(cfg.iter_tiles(width, height))
    profile = dict(
        driver="GTiff", width=width, height=height, count=1, dtype="uint8",
        crs=cfg.CRS_COMPUTE, transform=Affine(1, 0, x0, 0, -1, y0),
        tiled=True, blockxsize=cfg.BLOCK, blockysize=cfg.BLOCK,
        compress="deflate", zlevel=6, BIGTIFF="YES", NUM_THREADS="ALL_CPUS",
    )
    totals = np.zeros(8, np.int64)
    t0 = time.time()
    tmp = cfg.CANOPY_CODE_TIF.with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **profile) as dst, Pool(WORKERS, _init, (offsets,)) as pool:
        for i, ((c, r, w, h), code) in enumerate(pool.imap(_read_tile, tiles), 1):
            dst.write(code, 1, window=Window(c, r, w, h))
            totals += np.bincount(code.ravel(), minlength=8)
            if i % 20 == 0 or i == len(tiles):
                el = time.time() - t0
                print(f"  tile {i}/{len(tiles)}  elapsed {el/60:.1f} min  "
                      f"~{el/i*(len(tiles)-i)/60:.1f} min remaining", flush=True)
        dst.update_tags(
            description="Canopy presence bits: 1=2015, 2=2020, 4=2025",
            source="TreePittsburghTKCAnalysis.gdb rasters Canopy2015/2020/2025",
        )
    tmp.replace(cfg.CANOPY_CODE_TIF)

    print("\nCounty-wide canopy (whole raster extent):")
    for y in cfg.YEARS:
        px = sum(totals[v] for v in range(8) if v & cfg.YEAR_BIT[y])
        print(f"  {y}: {px / cfg.SQ_FT_PER_ACRE:,.0f} acres")
    size = cfg.CANOPY_CODE_TIF.stat().st_size / 1e6
    print(f"\n  ✓ {cfg.CANOPY_CODE_TIF.name}  ({size:.0f} MB, {(time.time()-t0)/60:.1f} min)")
    print("QGIS tip: style as 'Paletted/Unique values' — 8 classes (0–7).")


if __name__ == "__main__":
    main()
