# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Pittsburgh tree canopy gain/loss visualization (2015, 2020 and 2025 surveys) for Squirrel Hill Urban Coalition. Two independent components: a Python data pipeline and a React web app.

## Commands

### Web App (run from `web-app/`)
```bash
npm install
npm run dev        # Vite dev server (HTTP, localhost:5173, all interfaces)
npm run build      # Production build → dist/
npm run lint       # ESLint (flat config, React hooks)
npm run preview    # Preview production build
```

### Data Pipeline (run from repo root)
```bash
pip install -r data-pipeline/requirements.txt
python3 data-pipeline/scripts/01_extract_boundary_layers.py
python3 data-pipeline/scripts/02_extract_mature_tree_losses.py
python3 data-pipeline/scripts/03_generate_pmtiles.py
python3 data-pipeline/scripts/04_street_buffer.py
python3 data-pipeline/scripts/05_street_canopy_stats.py    # ~10-30 min
python3 data-pipeline/scripts/06_tag_street_buffer.py
python3 data-pipeline/scripts/07_full_canopy_change.py     # ~15-30 min
```

The **2025-survey pipeline** under `data-pipeline/survey2025/` is what the
web app shows by default. It derives change for three periods (2015–2020,
2020–2025, 2015–2025) from the canopy rasters in the 2025 survey geodatabase,
reusing boundary geometries and the street buffer from the scripts above
(01 and 04 must have run). See `data-pipeline/survey2025/README.md`.

```bash
python3 data-pipeline/survey2025/00_export_canopy_raster.py   # ~5 min
python3 data-pipeline/survey2025/01_zonal_stats.py            # ~15 min
python3 data-pipeline/survey2025/02_mature_tree_changes.py    # ~75 min
python3 data-pipeline/survey2025/03_full_canopy_change.py     # ~1-2 h
# then script 08 once per period with --output-dir (see the README)
bash data-pipeline/survey2025/link_web_data.sh
```

### Dev Setup

`web-app/public/data/` and `web-app/public/data-2025/` are not committed to git. They must be created locally with selective symlinks to the pipeline output — only the files the web app actually loads (QGIS-inspection GeoJSON and .gpkg files are excluded to keep `dist/` lean).

Run once from repo root after cloning or after re-running the pipeline:

```bash
# data-2025/<period>/ — 2025-survey pipeline (what the app loads by default)
bash data-pipeline/survey2025/link_web_data.sh

# data/streets/ — street buffer + centerlines (period-independent, from the
# 2015–2020 geodatabase pipeline's script 04)
mkdir -p web-app/public/data/streets
ln -s ../../../../data-pipeline/output/streets/street_buffer_area.geojson   web-app/public/data/streets/street_buffer_area.geojson
ln -s ../../../../data-pipeline/output/streets/street_centerlines.geojson   web-app/public/data/streets/street_centerlines.geojson
```

## Architecture

**Data Pipeline (2025 survey, shown by default):** Scripts in `data-pipeline/survey2025/` export the 2015/2020/2025 canopy rasters from the 2025 survey geodatabase into one combined GeoTIFF (bit per year), then compute per-boundary and per-street stats by pixel counting, polygonize mature tree losses/gains, and build the full canopy tiles — once for each of three periods. Writes to `data-pipeline/output_2025/<period>/`. Stats use period-neutral field names (`canopy_start_acres`, `canopy_end_acres`, `net_pct_of_start_canopy`, plus `canopy_2015/2020/2025_acres`). The 2025 canopy was mapped by a different vendor/method than 2015 and 2020, so change to 2025 includes some method disagreement.

**Data Pipeline (2015–2020 geodatabase):** Numbered Python scripts (01–08) in `data-pipeline/scripts/` read ESRI GeoDatabase files via geopandas/pyogrio, compute canopy metrics, and output GeoJSON (for QGIS inspection) + PMTiles (for web via tippecanoe). Scripts must run in order.

**Web App:** React 19 + Vite + MapLibre GL JS + react-map-gl. State lives in `App.jsx` and is passed as props (no state library). Data fetched/cached in `hooks/useLayerData.js`. Layer config centralized in `config/layers.js`. PMTiles loaded via pmtiles protocol for efficient tile streaming. The active survey period is App state (`period` in the URL hash); `config/dataSource.js` defines the periods and maps a period to its data folder (`data-2025/<period>/`), and the stats files use period-neutral field names.

**Data flow:** `source-gis-data/2025Survey/*.gdb` rasters → `data-pipeline/survey2025/` → `data-pipeline/output_2025/<period>/` → symlinked to `web-app/public/data-2025/<period>/` → fetched by MapLibre at runtime. The 2015–2020 geodatabase pipeline (`source-gis-data/TreeCanopyChange_2015_2020_AlleghenyCounty.gdb` → `data-pipeline/scripts/` → `data-pipeline/output/`) supplies the boundary geometries and street buffer the 2025 pipeline reuses; the web app loads only `streets/street_buffer_area.geojson` and `streets/street_centerlines.geojson` from it (via `web-app/public/data/streets/`).

## Coordinate Systems

- **EPSG:2272** (PA South State Plane, US survey feet): used for all area/distance computation in Python (50ft street buffers, acreage calculations)
- **EPSG:4326** (WGS84): all web-facing outputs (GeoJSON and PMTiles)

Always reproject to EPSG:2272 before spatial operations that depend on linear units, then reproject results to EPSG:4326 for output.

## Key Conventions

- **Dual-output principle:** every pipeline dataset produces both web format (GeoJSON/PMTiles) and QGIS-inspectable format
- **Python scripts:** config block at top (REPO_ROOT, SOURCE_GDB, OUTPUT_DIR), `main()` entry point, pathlib for paths, progress printing to stdout
- **React:** functional components with hooks, useMemo/useCallback for performance, inline styles or index.css
- **Git commits:** imperative voice ("Fix X", "Add Y"), specific about what changed
- **No test framework** for either component; data QA is done via QGIS visual inspection
- Vite uses `base: './'` for portable deployment to any subdirectory
- Large datasets (canopy polygons) use PMTiles; small datasets (boundaries) stay as plain GeoJSON
