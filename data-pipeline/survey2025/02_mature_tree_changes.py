"""
02_mature_tree_changes.py

Derives "mature tree" loss and gain polygons for each period from the
combined canopy raster, and writes them as GeoJSON (QGIS) + PMTiles (web).

Method, per period (start year → end year):
  1. loss mask = canopy at start AND NOT at end   (gain mask = the reverse)
  2. Morphological opening with a 7 ft square removes crown-edge slivers
     narrower than ~7 ft. Slivers are dominated by mapping disagreement
     between surveys rather than real change, and would otherwise chain
     unrelated trees together into long thin "losses".
  3. Connected patches (4-connectivity) of what remains are measured:
        >= 0.04 acres → size_category "tree"
        >= 0.07 acres → size_category "grove"
     Smaller patches are discarded (same thresholds as the default pipeline).
  4. Patches are polygonized, simplified by 1 ft, tagged with
     in_street_buffer (touches the 50 ft street buffer) and written out.
  5. Each patch gets change_start / change_end: the pair of consecutive
     surveys between which it changed. For a single-interval period that is
     just the period itself. For 2015–2025 the 2020 survey decides: a loss
     patch whose pixels were mostly already gone in 2020 is tagged 2015–2020,
     otherwise 2020–2025 (gains likewise). The web app colours patches and
     picks Street View dates by these fields.

The raster is processed in tiles; patches touching a tile edge are merged
across tiles before the size threshold is applied.

Usage:
  python3 data-pipeline/survey2025/02_mature_tree_changes.py     # ~75 min
  python3 data-pipeline/survey2025/02_mature_tree_changes.py --tag-only
      # recompute only change_start / change_end on existing outputs (~10 min)

Outputs (per period P):
  output_2025/P/canopy_change/mature_tree_losses.geojson + .pmtiles
  output_2025/P/canopy_change/mature_tree_gains.geojson  + .pmtiles
"""

import argparse
import subprocess
import sys
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from rasterio.features import geometry_mask, shapes
from rasterio.transform import Affine
from rasterio.windows import Window
from scipy import ndimage as ndi
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as cfg

WORKERS = 8
HALO = 8                       # px of context around each tile for the opening
MIN_PX = int(np.ceil(cfg.THRESHOLD_TREE * cfg.SQ_FT_PER_ACRE))
SIMPLIFY_FT = 1.0
KINDS = ("loss", "gain")

G = {}


def log(msg: str) -> None:
    print(msg, flush=True)


def open_mask(mask: np.ndarray) -> np.ndarray:
    """Morphological opening with a SLIVER_OPEN_FT square (separable, fast)."""
    k = cfg.SLIVER_OPEN_FT
    m = mask.view(np.uint8)
    eroded = ndi.minimum_filter(m, size=k, mode="constant", cval=0)
    return ndi.maximum_filter(eroded, size=k, mode="constant", cval=0).astype(bool) & mask


def _polygons(label_arr, transform):
    """Yield (label, shapely polygon) for each labelled patch."""
    for geom, val in shapes(label_arr, mask=label_arr > 0, connectivity=4, transform=transform):
        yield int(val), shape(geom)


def process_tile(tile):
    c, r, w, h = tile
    if "src" not in G:
        G["src"] = rasterio.open(cfg.CANOPY_CODE_TIF)
    src = G["src"]
    code = src.read(
        1, window=Window(c - HALO, r - HALO, w + 2 * HALO, h + 2 * HALO),
        boundless=True, fill_value=0,
    )
    result = {}
    if not code.any():
        return result
    x0, y0 = src.transform.c, src.transform.f
    transform = Affine(1, 0, x0 + c, 0, -1, y0 - r)
    core = (slice(HALO, HALO + h), slice(HALO, HALO + w))

    for pid, start, end in cfg.PERIODS:
        at_start = (code & cfg.YEAR_BIT[start]) > 0
        at_end = (code & cfg.YEAR_BIT[end]) > 0
        for kind in KINDS:
            mask = (at_start & ~at_end) if kind == "loss" else (at_end & ~at_start)
            if not mask.any():
                continue
            opened = open_mask(mask)[core]
            labels, n = ndi.label(opened)
            if n == 0:
                continue
            sizes = np.bincount(labels.ravel(), minlength=n + 1)
            on_edge = np.zeros(n + 1, bool)
            for edge in (labels[0], labels[-1], labels[:, 0], labels[:, -1]):
                on_edge[edge] = True
            on_edge[0] = False
            keep = (sizes >= MIN_PX) & ~on_edge
            keep[0] = False

            interior, edge_pieces = [], []
            if keep.any():
                lut = np.where(keep, np.arange(n + 1), 0).astype(np.int32)
                for lab, poly in _polygons(lut[labels], transform):
                    poly = poly.simplify(SIMPLIFY_FT, preserve_topology=True)
                    interior.append((shapely.to_wkb(poly), int(sizes[lab])))
            if on_edge.any():
                lut = np.where(on_edge, np.arange(n + 1), 0).astype(np.int32)
                edge_pieces = [shapely.to_wkb(p) for _, p in _polygons(lut[labels], transform)]
            if interior or edge_pieces:
                result[(pid, kind)] = (interior, edge_pieces)
    return result


def _early_fractions(args):
    """For each patch, the share of its changed pixels that had already
    changed by the intermediate survey `mid`."""
    wkbs, kind, start, mid, end = args
    if "src" not in G:
        G["src"] = rasterio.open(cfg.CANOPY_CODE_TIF)
    src = G["src"]
    x0, y0 = src.transform.c, src.transform.f
    bs, bm, be = cfg.YEAR_BIT[start], cfg.YEAR_BIT[mid], cfg.YEAR_BIT[end]
    out = []
    for geom in shapely.from_wkb(wkbs):
        minx, miny, maxx, maxy = geom.bounds
        c0, r0 = int(np.floor(minx - x0)), int(np.floor(y0 - maxy))
        w = max(int(np.ceil(maxx - x0)) - c0, 1)
        h = max(int(np.ceil(y0 - miny)) - r0, 1)
        code = src.read(1, window=Window(c0, r0, w, h), boundless=True, fill_value=0)
        inside = geometry_mask(
            [geom], out_shape=(h, w), transform=Affine(1, 0, x0 + c0, 0, -1, y0 - r0),
            invert=True, all_touched=True,
        )
        s, m, e = (code & bs) > 0, (code & bm) > 0, (code & be) > 0
        if kind == "loss":
            changed, early = inside & s & ~e, ~m
        else:
            changed, early = inside & e & ~s, m
        n = int(changed.sum())
        out.append(float((changed & early).sum()) / n if n else np.nan)
    return out


def change_years(geoms, kind, start, end, pool):
    """Return (change_start, change_end) arrays for patches in CRS_COMPUTE."""
    mids = [y for y in cfg.YEARS if start < y < end]
    n = len(geoms)
    if not mids or n == 0:
        return np.full(n, start), np.full(n, end)
    mid = mids[0]
    wkbs = shapely.to_wkb(np.asarray(geoms))
    chunks = [(wkbs[i:i + 500], kind, start, mid, end) for i in range(0, n, 500)]
    frac = np.array([v for part in pool.imap(_early_fractions, chunks) for v in part])
    early = frac >= 0.5          # NaN (no changed pixel found) counts as late
    return np.where(early, start, mid), np.where(early, mid, end)


def tag_only() -> None:
    """Recompute change_start / change_end on existing GeoJSON, rebuild PMTiles."""
    t0 = time.time()
    with Pool(WORKERS) as pool:
        for pid, start, end in cfg.PERIODS:
            out_dir = cfg.period_dir(pid) / "canopy_change"
            for kind in KINDS:
                name = f"mature_tree_{'losses' if kind == 'loss' else 'gains'}"
                path = out_dir / f"{name}.geojson"
                if not path.exists():
                    print(f"ERROR: missing {path} — run without --tag-only", file=sys.stderr)
                    sys.exit(1)
                gdf = gpd.read_file(path)
                cs, ce = change_years(gdf.geometry.to_crs(cfg.CRS_COMPUTE).values, kind, start, end, pool)
                gdf["change_start"], gdf["change_end"] = cs, ce
                gdf.to_file(path, driver="GeoJSON", COORDINATE_PRECISION=6)
                log(f"\n  {start}–{end} {kind}: {len(gdf):,} patches, "
                    f"{int((ce < end).sum()):,} changed by an earlier survey  "
                    f"({(time.time()-t0)/60:.1f} min)")
                build_pmtiles(path, out_dir / f"{name}.pmtiles", name)
    log(f"\nDone in {(time.time()-t0)/60:.1f} min.")


def build_pmtiles(src: Path, dest: Path, layer: str) -> None:
    cmd = [
        "tippecanoe", "--output", str(dest), "--layer", layer,
        "--minimum-zoom", "12", "--maximum-zoom", "18",
        "--drop-smallest-as-needed", "--simplification=2", "--force", str(src),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"ERROR: tippecanoe failed:\n{res.stderr}", file=sys.stderr)
        sys.exit(1)
    log(f"    ✓ {dest.name}  ({dest.stat().st_size / 1e6:.1f} MB)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tag-only", action="store_true",
                    help="only recompute change_start/change_end on existing outputs")
    if ap.parse_args().tag_only:
        tag_only()
        return
    t0 = time.time()
    seg_path = cfg.BASE_STREETS_DIR / "street_segments_buffered.gpkg"
    for p in (cfg.CANOPY_CODE_TIF, seg_path):
        if not p.exists():
            print(f"ERROR: missing input: {p}", file=sys.stderr)
            sys.exit(1)

    with rasterio.open(cfg.CANOPY_CODE_TIF) as src:
        tiles = list(cfg.iter_tiles(src.width, src.height))

    log(f"Extracting loss/gain patches >= {cfg.THRESHOLD_TREE} acres "
        f"({MIN_PX} px) over {len(tiles)} tiles with {WORKERS} workers …")
    interior = defaultdict(list)     # (pid, kind) → [(wkb, px)]
    edges = defaultdict(list)        # (pid, kind) → [wkb]
    with Pool(WORKERS) as pool:
        for i, res in enumerate(pool.imap_unordered(process_tile, tiles), 1):
            for key, (inner, edge) in res.items():
                interior[key].extend(inner)
                edges[key].extend(edge)
            if i % 25 == 0 or i == len(tiles):
                el = time.time() - t0
                log(f"  tile {i}/{len(tiles)}  elapsed {el/60:.1f} min  "
                    f"~{el/i*(len(tiles)-i)/60:.1f} min remaining")

    log("\nLoading street segment buffers for in_street_buffer tagging …")
    seg = gpd.read_file(seg_path)
    seg_tree = shapely.STRtree(seg.geometry.values)

    tag_pool = Pool(WORKERS)
    for pid, start, end in cfg.PERIODS:
        out_dir = cfg.period_dir(pid) / "canopy_change"
        out_dir.mkdir(parents=True, exist_ok=True)
        for kind in KINDS:
            key = (pid, kind)
            geoms = list(shapely.from_wkb([w for w, _ in interior[key]]))
            acres = [px / cfg.SQ_FT_PER_ACRE for _, px in interior[key]]

            # Merge patches that were split by tile edges, then apply threshold
            n_edge = 0
            if edges[key]:
                merged = shapely.union_all(shapely.from_wkb(edges[key]))
                parts = shapely.get_parts(merged)
                parts = parts[shapely.area(parts) >= MIN_PX]
                n_edge = len(parts)
                acres.extend((shapely.area(parts) / cfg.SQ_FT_PER_ACRE).tolist())
                geoms.extend(shapely.simplify(parts, SIMPLIFY_FT, preserve_topology=True).tolist())

            gdf = gpd.GeoDataFrame(
                {f"{kind}_acres": np.round(acres, 4)}, geometry=geoms, crs=cfg.CRS_COMPUTE
            )
            gdf["size_category"] = np.where(
                gdf[f"{kind}_acres"] >= cfg.THRESHOLD_GROVE, "grove", "tree"
            )
            gdf["start_year"] = start
            gdf["end_year"] = end
            gdf["change_start"], gdf["change_end"] = change_years(
                gdf.geometry.values, kind, start, end, tag_pool)
            cent = gpd.GeoSeries(gdf.geometry.centroid, crs=cfg.CRS_COMPUTE).to_crs(cfg.CRS_WEB)
            gdf["centroid_lon"] = cent.x.round(6)
            gdf["centroid_lat"] = cent.y.round(6)
            hit = np.unique(seg_tree.query(gdf.geometry.values, predicate="intersects")[0])
            gdf["in_street_buffer"] = 0
            gdf.iloc[hit, gdf.columns.get_loc("in_street_buffer")] = 1

            name = f"mature_tree_{'losses' if kind == 'loss' else 'gains'}"
            path = out_dir / f"{name}.geojson"
            gdf.to_crs(cfg.CRS_WEB).to_file(path, driver="GeoJSON", COORDINATE_PRECISION=6)
            groves = int((gdf["size_category"] == "grove").sum())
            log(f"\n  {start}–{end} {kind}: {len(gdf):,} patches "
                f"({len(gdf) - groves:,} tree, {groves:,} grove; {n_edge:,} merged across tiles; "
                f"{int(gdf['in_street_buffer'].sum()):,} in street buffer), "
                f"{gdf[f'{kind}_acres'].sum():,.0f} acres")
            log(f"    ✓ {path.name}  ({path.stat().st_size / 1e6:.1f} MB)")
            build_pmtiles(path, out_dir / f"{name}.pmtiles", name)

    tag_pool.close()
    log(f"\nDone in {(time.time()-t0)/60:.1f} min.")
    log("QGIS tip: categorize mature_tree_losses.geojson by size_category.")


if __name__ == "__main__":
    main()
