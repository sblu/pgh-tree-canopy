# Pittsburgh Tree Canopy Visualization

An interactive web map showing tree canopy gain and loss across Pittsburgh
between the 2015, 2020 and 2025 canopy surveys, built for the
[Squirrel Hill Urban Coalition](https://shuc.org/about-us/committees/parks-and-open-space-committee/)
tree committee.

![Pittsburgh Tree Canopy Map](TreeMapScreenshot.png)

![Street View comparison showing canopy loss](TreeStreetViewScreenshot.png)

---

## What It Shows

The map lets community members explore where Pittsburgh's tree canopy has
grown or shrunk. Key features:

- **Three time periods** — compare 2020–2025, 2015–2020, or the full
  decade 2015–2025; each zone's popup charts canopy cover in all three
  survey years
- **Boundary-level choropleth** — view canopy change by neighborhood,
  city/county council district, municipal/county park, municipality
  (county-wide), census tract (county-wide), or street, colored by
  selected metric
- **Three color metrics** — total canopy coverage at the end of the
  period, net change as % of land area, or net change as % of canopy at
  the start of the period
- **Leaderboard** — collapsible ranked list of all zones by the active
  metric, with hover-to-highlight and click-to-fly-to
- **Full canopy change overlay** — toggle all canopy polygons (gain,
  loss, no change) visible at zoom 12+
- **Significant gains and losses** — zoom in to see individual gain/loss
  polygons ≥ 0.04 acres, with click-to-Street-View links
- **Street View before/after** — click any loss polygon to see a side-by-side
  comparison of Google Street View imagery from before and after the canopy change.
  Boundary popups also include a clickable preview of an "exemplar" loss inside
  the zone, surfacing the feature for users who didn't realize loss polygons
  were clickable.
- **Street tree filter** — filter gain/loss overlays to only show polygons
  within the 50 ft street buffer zone
- **Search** — search for any boundary zone by name, or look up a
  street address in Allegheny County (via OpenStreetMap Nominatim) and
  fly to it on the map
- **Zone labels** — boundary names displayed directly on the map
- **Hover details** — mouse over any zone to see a popup with full canopy
  statistics including gains/losses breakdown

---

## Project Structure

```
pgh-tree-canopy/
├── data-pipeline/          # Python scripts: source data → GeoJSON / PMTiles
│   ├── scripts/            # Default pipeline — reads Tree Pittsburgh GDB
│   │   ├── 01_extract_boundary_layers.py
│   │   ├── 02_extract_mature_tree_losses.py
│   │   ├── 03_generate_pmtiles.py
│   │   ├── 04_street_buffer.py
│   │   ├── 05_street_canopy_stats.py
│   │   ├── 06_tag_street_buffer.py
│   │   ├── 07_full_canopy_change.py
│   │   └── 08_compute_boundary_exemplar_losses.py
│   ├── config/             # Pipeline config (exemplar pins / blocklist)
│   │   └── exemplar_overrides.yaml
