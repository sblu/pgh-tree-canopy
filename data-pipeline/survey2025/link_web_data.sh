#!/usr/bin/env bash
# Creates the web-app/public/data-2025/ symlinks for the 2025-survey pipeline
# output — only the files the web app loads (QGIS-inspection GeoJSON of the
# tree polygons and intermediates are left out to keep dist/ lean).
#
# Run from anywhere, after the survey2025 pipeline has finished:
#   bash data-pipeline/survey2025/link_web_data.sh
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WEB="$REPO_ROOT/web-app/public/data-2025"

for period in 2015_2020 2020_2025 2015_2025; do
  src="../../../../../data-pipeline/output_2025/$period"
  mkdir -p "$WEB/$period/canopy_change" "$WEB/$period/streets"
  ln -sfn "../../../../data-pipeline/output_2025/$period/boundary_layers" "$WEB/$period/boundary_layers"
  for f in canopy_change_all mature_tree_losses mature_tree_gains; do
    ln -sfn "$src/canopy_change/$f.pmtiles" "$WEB/$period/canopy_change/$f.pmtiles"
  done
  ln -sfn "$src/streets/street_stats.geojson" "$WEB/$period/streets/street_stats.geojson"
done

echo "Linked:"
find "$WEB" -type l | sort | while read -r l; do
  [ -e "$l" ] && s="ok" || s="MISSING TARGET"
  printf '  %-70s %s\n' "${l#$REPO_ROOT/}" "$s"
done
