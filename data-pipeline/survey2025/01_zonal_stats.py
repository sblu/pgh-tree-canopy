"""
01_zonal_stats.py

Computes canopy statistics for every boundary feature and every named
street, for all three periods at once, by counting pixels of the combined
canopy raster (see 00_export_canopy_raster.py) inside each zone.

Because the raster encodes 2015/2020/2025 canopy presence per pixel, one
8-bin histogram per zone yields everything: canopy acreage in each year
and gain / loss / no-change for any pair of years.

Zones (geometry + land area are reused from the default pipeline output):
  * 7 boundary layers        data-pipeline/output/boundary_layers/*.geojson
  * named streets (50 ft)    data-pipeline/output/streets/street_segments_buffered.gpkg

For boundary layers a second histogram restricted to the 50 ft street
buffer produces the street_* ("street trees only") columns.

A pixel is counted in a zone when its centre falls inside the zone.

Usage:
  python3 data-pipeline/survey2025/01_zonal_stats.py        # ~10-20 min

Outputs (per period P in 2015_2020, 2020_2025, 2015_2025):
  output_2025/P/boundary_layers/<layer>.geojson
  output_2025/P/streets/street_stats.geojson
  output_2025/intermediate/zonal_histograms.json   (raw pixel counts, for QA)
"""

import json
import sys
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg

WORKERS = 8

BOUNDARY_FILES = [
    "neighborhoods.geojson",
    "parks_municipal.geojson",
    "parks_county.geojson",
    "city_council_districts.geojson",
    "county_council_districts.geojson",
    "municipalities.geojson",
    "census_tracts.geojson",
]

# Columns of the default-pipeline files that are period-specific statistics.
# Everything else (name, ids, land_area_acres, geometry …) is carried over.
STAT_COLUMNS = {
    "no_change_acres", "gain_acres", "loss_acres",
    "canopy_2015_acres", "canopy_2020_acres",
    "loss_pct_of_area", "loss_pct_of_2015_canopy",
    "net_change_acres", "net_pct_of_area", "net_pct_of_2015_canopy",
}
STAT_PREFIXES = ("street_", "exemplar_")

# Globals shared with worker processes via fork
G = {}


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------------------
# Tile worker
# ---------------------------------------------------------------------------

def _window_of(bounds, tx0, ty0, w, h):
    """Pixel window (c0, r0, c1, r1) of geometry bounds clipped to the tile."""
    minx, miny, maxx, maxy = bounds
    c0 = max(int(np.floor(minx - tx0)), 0)
    c1 = min(int(np.ceil(maxx - tx0)), w)
    r0 = max(int(np.floor(ty0 - maxy)), 0)
    r1 = min(int(np.ceil(ty0 - miny)), h)
    return c0, r0, c1, r1


def _mask(geoms, c0, r0, c1, r1, tx0, ty0):
    return geometry_mask(
        geoms, out_shape=(r1 - r0, c1 - c0),
        transform=Affine(1, 0, tx0 + c0, 0, -1, ty0 - r0), invert=True,
    )


def process_tile(tile):
    c, r, w, h = tile
    if "src" not in G:
        G["src"] = rasterio.open(cfg.CANOPY_CODE_TIF)
    x0, y0 = G["origin"]
    tx0, ty0 = x0 + c, y0 - r
    box = shapely.box(tx0, ty0 - h, tx0 + w, ty0)

    code = G["src"].read(1, window=Window(c, r, w, h))
    out_layers = {}
    out_streets = {}
    if not code.any():
        return out_layers, out_streets

    # --- street buffer mask + per-street histograms ------------------------
    seg_idx = G["seg_tree"].query(box, predicate="intersects")
    combined = code
    if len(seg_idx):
        seg_geoms = G["seg_geoms"][seg_idx]
        buf = _mask(list(seg_geoms), 0, 0, w, h, tx0, ty0)
        combined = code | (buf.astype(np.uint8) << 3)      # bit 3 = in street buffer
        names = G["seg_names"][seg_idx]
        order = np.argsort(names, kind="stable")
        names, seg_geoms = names[order], seg_geoms[order]
        starts = np.flatnonzero(np.r_[True, names[1:] != names[:-1]])
        ends = np.r_[starts[1:], len(names)]
        for s, e in zip(starts, ends):
            geoms = seg_geoms[s:e]
            b = shapely.total_bounds(geoms)
            c0, r0, c1, r1 = _window_of(b, tx0, ty0, w, h)
            if c1 <= c0 or r1 <= r0:
                continue
            m = _mask(list(geoms), c0, r0, c1, r1, tx0, ty0)
            hist = np.bincount(code[r0:r1, c0:c1][m], minlength=8)
            if hist[1:].any():
                out_streets[names[s]] = hist

    # --- boundary layers ---------------------------------------------------
    for layer, (tree, geoms) in G["layers"].items():
        idx = tree.query(box, predicate="intersects")
        res = {}
        for i in idx:
            geom = geoms[i]
            if shapely.contains_properly(geom, box):
                hist = np.bincount(combined.ravel(), minlength=16)
            else:
                c0, r0, c1, r1 = _window_of(shapely.bounds(geom), tx0, ty0, w, h)
                if c1 <= c0 or r1 <= r0:
                    continue
                m = _mask([geom], c0, r0, c1, r1, tx0, ty0)
                hist = np.bincount(combined[r0:r1, c0:c1][m], minlength=16)
            res[int(i)] = hist
        if res:
            out_layers[layer] = res
    return out_layers, out_streets


# ---------------------------------------------------------------------------
# Histogram → statistics
# ---------------------------------------------------------------------------

def acres_with(hist8, bits_set=0, bits_clear=0):
    px = sum(int(hist8[v]) for v in range(8)
             if (v & bits_set) == bits_set and (v & bits_clear) == 0)
    return px / cfg.SQ_FT_PER_ACRE


def stats_from_hist(hist8, area_acres, start, end, prefix=""):
    """Dict of period statistics from an 8-bin canopy-code histogram."""
    bs, be = cfg.YEAR_BIT[start], cfg.YEAR_BIT[end]
    no_change = acres_with(hist8, bs | be)
    gain = acres_with(hist8, be, bs)
    loss = acres_with(hist8, bs, be)
    c_start, c_end = no_change + loss, no_change + gain
    net = gain - loss
    pct = lambda num, den: round(num / den * 100, 4) if den and den > 0 else 0.0
    d = {f"canopy_{y}_acres": round(acres_with(hist8, cfg.YEAR_BIT[y]), 4) for y in cfg.YEARS}
    d.update({
        "no_change_acres": round(no_change, 4),
        "gain_acres": round(gain, 4),
        "loss_acres": round(loss, 4),
        "canopy_start_acres": round(c_start, 4),
        "canopy_end_acres": round(c_end, 4),
        "net_change_acres": round(net, 4),
        "loss_pct_of_area": pct(loss, area_acres),
        "loss_pct_of_start_canopy": pct(loss, c_start),
        "net_pct_of_area": pct(net, area_acres),
        "net_pct_of_start_canopy": pct(net, c_start),
    })
    return {prefix + k: v for k, v in d.items()}


def base_columns(gdf):
    return [c for c in gdf.columns
            if c not in STAT_COLUMNS and not c.startswith(STAT_PREFIXES)]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    t0 = time.time()
    seg_path = cfg.BASE_STREETS_DIR / "street_segments_buffered.gpkg"
    for p in (cfg.CANOPY_CODE_TIF, seg_path, cfg.BASE_BOUNDARY_DIR):
        if not p.exists():
            print(f"ERROR: missing input: {p}", file=sys.stderr)
            print("Run 00_export_canopy_raster.py and default-pipeline scripts 01 + 04 first.", file=sys.stderr)
            sys.exit(1)

    with rasterio.open(cfg.CANOPY_CODE_TIF) as src:
        width, height = src.width, src.height
        G["origin"] = (src.transform.c, src.transform.f)

    log("Loading boundary layers …")
    boundaries = {}
    G["layers"] = {}
    for fn in BOUNDARY_FILES:
        gdf = gpd.read_file(cfg.BASE_BOUNDARY_DIR / fn)
        geoms = shapely.make_valid(gdf.to_crs(cfg.CRS_COMPUTE).geometry.values)
        shapely.prepare(geoms)
        boundaries[fn] = gdf
        G["layers"][fn] = (shapely.STRtree(geoms), geoms)
        log(f"  {fn}: {len(gdf)} features")

    log("Loading street segment buffers …")
    seg = gpd.read_file(seg_path)
    seg = seg[seg["FULLNAME"].notna() & ~seg.geometry.is_empty]
    G["seg_geoms"] = seg.geometry.values
    G["seg_names"] = seg["FULLNAME"].values.astype(object)
    G["seg_tree"] = shapely.STRtree(G["seg_geoms"])
    log(f"  {len(seg):,} segments, {seg['FULLNAME'].nunique():,} street names")

    tiles = list(cfg.iter_tiles(width, height))
    log(f"\nCounting pixels over {len(tiles)} tiles with {WORKERS} workers …")
    layer_hist = {fn: defaultdict(lambda: np.zeros(16, np.int64)) for fn in BOUNDARY_FILES}
    street_hist = defaultdict(lambda: np.zeros(8, np.int64))
    with Pool(WORKERS) as pool:
        for i, (out_layers, out_streets) in enumerate(pool.imap_unordered(process_tile, tiles), 1):
            for fn, res in out_layers.items():
                for idx, hist in res.items():
                    layer_hist[fn][idx] += hist
            for name, hist in out_streets.items():
                street_hist[name] += hist
            if i % 25 == 0 or i == len(tiles):
                el = time.time() - t0
                log(f"  tile {i}/{len(tiles)}  elapsed {el/60:.1f} min  "
                    f"~{el/i*(len(tiles)-i)/60:.1f} min remaining")

    # Raw counts for QA / reproducibility
    cfg.INTERMEDIATE_DIR.mkdir(parents=True, exist_ok=True)
    raw = {fn: {str(boundaries[fn]["name"].iloc[i]): h.tolist() for i, h in d.items()}
           for fn, d in layer_hist.items()}
    (cfg.INTERMEDIATE_DIR / "zonal_histograms.json").write_text(json.dumps(raw))

    # ------------------------------------------------------------------
    # Write per-period outputs
    # ------------------------------------------------------------------
    streets_base = gpd.read_file(cfg.BASE_STREETS_DIR / "street_stats.geojson")
    streets_base = streets_base[["name", "buffer_area_acres", "land_area_acres", "geometry"]]

    for pid, start, end in cfg.PERIODS:
        log(f"\nPeriod {start}–{end}")
        bdir = cfg.period_dir(pid) / "boundary_layers"
        sdir = cfg.period_dir(pid) / "streets"
        bdir.mkdir(parents=True, exist_ok=True)
        sdir.mkdir(parents=True, exist_ok=True)

        for fn in BOUNDARY_FILES:
            gdf = boundaries[fn]
            out = gdf[base_columns(gdf)].copy()
            rows = []
            for i in range(len(out)):
                h16 = layer_hist[fn][i]
                area = out["land_area_acres"].iloc[i]
                row = {"start_year": start, "end_year": end}
                row.update(stats_from_hist(h16[:8] + h16[8:], area, start, end))
                row.update(stats_from_hist(h16[8:], area, start, end, prefix="street_"))
                rows.append(row)
            stats = pd.DataFrame(rows, index=out.index)
            geom = out.pop("geometry")
            out = gpd.GeoDataFrame(pd.concat([out, stats], axis=1), geometry=geom, crs=gdf.crs)
            out.to_file(bdir / fn, driver="GeoJSON")
            log(f"  ✓ boundary_layers/{fn}: {len(out)} features")

        rows = []
        for name, area in zip(streets_base["name"], streets_base["buffer_area_acres"]):
            row = {"start_year": start, "end_year": end}
            row.update(stats_from_hist(street_hist[name], area, start, end))
            rows.append(row)
        stats = pd.DataFrame(rows, index=streets_base.index)
        out = gpd.GeoDataFrame(
            pd.concat([streets_base.drop(columns="geometry"), stats], axis=1),
            geometry=streets_base.geometry, crs=streets_base.crs,
        )
        out.to_file(sdir / "street_stats.geojson", driver="GeoJSON")
        log(f"  ✓ streets/street_stats.geojson: {len(out):,} streets")

    log(f"\nDone in {(time.time()-t0)/60:.1f} min.")
    log("QGIS tip: load any output_2025/<period>/boundary_layers/*.geojson and")
    log("  style by net_pct_of_start_canopy.")


if __name__ == "__main__":
    main()
