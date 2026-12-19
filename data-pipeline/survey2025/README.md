# 2025-survey pipeline (multi-period)

Derives canopy change for three periods — **2015–2020, 2020–2025, 2015–2025** —
from the three 1-ft canopy rasters delivered in the 2025 survey geodatabase
(`source-gis-data/2025Survey/TreePittsburghTKCAnalysis.gdb`, produced by Davey
Resource Group for Tree Pittsburgh). This is what the web app shows by default.

The 2025 delivery has no gain/loss polygon layer like the 2015–2020
geodatabase did, only canopy rasters for each year, so change is computed by
comparing pixels. All three periods are derived the same way so they are
mutually consistent.

## Run order

Requires default-pipeline scripts `01` and `04` to have been run (boundary
geometries, land areas and the 50 ft street buffer are reused from
`data-pipeline/output/`). Run from the repo root:

```bash
python3 data-pipeline/survey2025/00_export_canopy_raster.py   # ~5 min
python3 data-pipeline/survey2025/01_zonal_stats.py            # ~15 min
python3 data-pipeline/survey2025/02_mature_tree_changes.py    # ~75 min
python3 data-pipeline/survey2025/03_full_canopy_change.py     # ~1-2 h
for p in 2015_2020 2020_2025 2015_2025; do
  python3 data-pipeline/scripts/08_compute_boundary_exemplar_losses.py \
      --output-dir data-pipeline/output_2025/$p \
      --centerlines data-pipeline/output/streets/street_centerlines.geojson \
      --no-overrides
done
bash data-pipeline/survey2025/link_web_data.sh                # web-app symlinks
```

## Outputs

```
data-pipeline/output_2025/
  intermediate/canopy_code_2015_2020_2025.tif   combined canopy raster (QGIS)
  intermediate/zonal_histograms.json            raw pixel counts per boundary
  <period>/boundary_layers/*.geojson            7 boundary layers with stats
  <period>/streets/street_stats.geojson         per-street stats
  <period>/canopy_change/mature_tree_{losses,gains}.geojson + .pmtiles
  <period>/canopy_change/canopy_change_all.pmtiles
```

### The combined raster

`canopy_code_2015_2020_2025.tif` (EPSG:2272, 1 ft pixels) stores canopy
presence per year as bits: `1` = 2015, `2` = 2020, `4` = 2025. So `7` is canopy
in all three surveys, `3` is canopy lost between 2020 and 2025, `4` is canopy
that first appears in 2025.

### Field names

Statistics use period-neutral names; `start_year` / `end_year` say which
surveys are being compared.

| Field | Meaning |
|---|---|
| `canopy_2015_acres`, `canopy_2020_acres`, `canopy_2025_acres` | canopy in each survey (same in every period's file) |
| `canopy_start_acres`, `canopy_end_acres` | canopy at the period's start / end |
| `gain_acres`, `loss_acres`, `no_change_acres` | gross change between start and end |
| `net_change_acres` | gain − loss |
| `net_pct_of_area`, `loss_pct_of_area` | ÷ `land_area_acres` |
| `net_pct_of_start_canopy`, `loss_pct_of_start_canopy` | ÷ `canopy_start_acres` |
| `street_*` | the same, restricted to the 50 ft street buffer |

`land_area_acres` (water excluded) is carried over from the default pipeline.

Mature tree loss/gain polygons also carry `change_start` / `change_end`: the
two consecutive surveys between which the patch changed. In the 2015–2025
files the 2020 survey decides (a loss patch whose pixels were mostly already
gone in 2020 is 2015–2020, otherwise 2020–2025). The web app colours polygons
by this (light = 2015–2020, dark = 2020–2025) and uses `change_start` as the
cut-off for "before" Street View imagery. `02_mature_tree_changes.py
--tag-only` recomputes just these two fields on existing outputs.

## Method notes and caveats

- **Different survey methods.** 2015 and 2020 come from one mapping method;
  2025 was mapped by a different vendor using AI classification of 2025
  aerial imagery (95.4% overall accuracy on 500 check points). Change measured
  *to 2025* therefore includes some disagreement between methods, not only
  real gain or loss.
- **Sliver filter.** Before loss/gain patches are measured for the mature-tree
  layers, a 7 ft morphological opening removes thin crown-edge slivers, which
  are mostly that method disagreement. Boundary and street statistics are
  *not* filtered — they count every pixel.
- **Pixel alignment.** The 2025 raster's origin is offset from the 2015/2020
  grid by a fraction of a pixel; it is snapped to the nearest pixel (residual
  ≤ 0.33 ft).
- **Reading rasters from the geodatabase.** The rasterio wheels on PyPI lack
  the File Geodatabase raster driver, so `gdb_raster.py` calls the GDAL
  library bundled with pyogrio directly. Only script `00` needs it.
- **No 2010.** The 2025 delivery contains no 2010 canopy.
