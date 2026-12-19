"""
Shared configuration for the 2025-survey (multi-period) pipeline.

This pipeline derives canopy change for three periods (2015–2020, 2020–2025,
2015–2025) from the three 1-ft canopy rasters delivered inside the 2025
survey geodatabase (Davey Resource Group, for Tree Pittsburgh). Boundary
geometries, land areas and the street buffer are reused from the default
pipeline's output (data-pipeline/output/), so scripts 01 and 04 of the
default pipeline must have been run first.
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

SOURCE_GDB = REPO_ROOT / "source-gis-data" / "2025Survey" / "TreePittsburghTKCAnalysis.gdb"

# Default-pipeline output: source of boundary geometries + street buffers
BASE_OUTPUT_DIR = REPO_ROOT / "data-pipeline" / "output"
BASE_BOUNDARY_DIR = BASE_OUTPUT_DIR / "boundary_layers"
BASE_STREETS_DIR = BASE_OUTPUT_DIR / "streets"

OUTPUT_DIR = REPO_ROOT / "data-pipeline" / "output_2025"
INTERMEDIATE_DIR = OUTPUT_DIR / "intermediate"

# Combined canopy raster: bit 0 = canopy in 2015, bit 1 = 2020, bit 2 = 2025
# (pixel values 0–7; EPSG:2272, 1 US survey foot per pixel)
CANOPY_CODE_TIF = INTERMEDIATE_DIR / "canopy_code_2015_2020_2025.tif"

CRS_COMPUTE = "EPSG:2272"
CRS_WEB = "EPSG:4326"
SQ_FT_PER_ACRE = 43560.0

YEARS = (2015, 2020, 2025)
YEAR_BIT = {2015: 1, 2020: 2, 2025: 4}
RASTER_NAME = {2015: "Canopy2015", 2020: "Canopy2020", 2025: "Canopy2025"}

# (period id, start year, end year)
PERIODS = [
    ("2015_2020", 2015, 2020),
    ("2020_2025", 2020, 2025),
    ("2015_2025", 2015, 2025),
]

# Mature tree thresholds (acres) — same as the default pipeline
THRESHOLD_TREE = 0.04
THRESHOLD_GROVE = 0.07

# Loss/gain patches are morphologically "opened" with a square this many feet
# wide before being measured. This removes thin crown-edge slivers, which are
# mostly mapping disagreement between surveys (2025 was mapped by a different
# vendor and method than 2015/2020), without affecting whole-crown changes.
SLIVER_OPEN_FT = 7

# Processing tile size in pixels (= feet). Multiple of the GeoTIFF block size.
TILE = 8192
BLOCK = 512


def period_dir(period_id: str) -> Path:
    return OUTPUT_DIR / period_id


def iter_tiles(width: int, height: int, tile: int = TILE):
    """Yield (col_off, row_off, w, h) covering the raster."""
    for r in range(0, height, tile):
        for c in range(0, width, tile):
            yield c, r, min(tile, width - c), min(tile, height - r)
