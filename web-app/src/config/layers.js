/**
 * Central configuration for boundary layers, loss metrics, and colours.
 * The web map reads this file to know which data files to fetch and how
 * to label controls. Adding a new layer only requires adding an entry here.
 *
 * Paths marked "relative" are relative to the active period's data folder;
 * resolve them with periodFile(relativePath, periodId).
 */

import { periodDataPrefix, STATIC_DATA_PREFIX } from './dataSource'

// Map view on first load and after Reset (downtown Pittsburgh)
export const DEFAULT_VIEW = { lat: 40.4406, lng: -79.9959, zoom: 11 }

/** Resolve a period-relative data path for the given survey period. */
export function periodFile(relativePath, periodId) {
  return relativePath ? `${periodDataPrefix(periodId)}/${relativePath}` : null
}

// ---------------------------------------------------------------------------
// Boundary layers  (`file` is period-relative)
// ---------------------------------------------------------------------------

export const BOUNDARY_LAYERS = [
  {
    id: 'none',
    label: 'None',
    singularLabel: 'Neighborhood',
    file: null,
    nameField: null,
    searchPlaceholder: null,
    geometryType: null,
  },
  {
    id: 'neighborhoods',
    label: 'Neighborhoods',
    singularLabel: 'Neighborhood',
    file: 'boundary_layers/neighborhoods.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search neighborhoods…',
    geometryType: 'polygon',
  },
  {
    id: 'city_council',
    label: 'City Council Districts',
    singularLabel: 'City Council District',
    file: 'boundary_layers/city_council_districts.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search council districts…',
    geometryType: 'polygon',
  },
  {
    id: 'county_council',
    label: 'County Council Districts',
    singularLabel: 'County Council District',
    file: 'boundary_layers/county_council_districts.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search county districts…',
    geometryType: 'polygon',
  },
  {
    id: 'parks_municipal',
    label: 'Municipal Parks',
    singularLabel: 'Municipal Park',
    file: 'boundary_layers/parks_municipal.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search municipal parks…',
    geometryType: 'polygon',
  },
  {
    id: 'parks_county',
    label: 'County Parks',
    singularLabel: 'County Park',
    file: 'boundary_layers/parks_county.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search county parks…',
    geometryType: 'polygon',
  },
  {
    id: 'municipalities',
    label: 'Municipalities (County-wide)',
    singularLabel: 'Municipality',
    file: 'boundary_layers/municipalities.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search municipalities…',
    geometryType: 'polygon',
  },
  {
    id: 'census_tracts',
    label: 'Census Tracts',
    singularLabel: 'Census Tract',
    file: 'boundary_layers/census_tracts.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search census tracts…',
    geometryType: 'polygon',
  },
  {
    id: 'streets',
    label: 'Streets',
    singularLabel: 'Street',
    file: 'streets/street_stats.geojson',
    nameField: 'name',
    searchPlaceholder: 'Search streets…',
    geometryType: 'line',
  },
]

// ---------------------------------------------------------------------------
// Loss metrics
// ---------------------------------------------------------------------------

// Metric ids are period-neutral: "start"/"end" are the first and last survey
// year of the selected period. Labels are resolved per period.
const COLOR_METHOD_DEFS = [
  {
    id: 'canopy_end_pct',
    label: p => `Total canopy coverage (${p.end})`,
    shortLabel: p => `${p.end} Canopy`,
    description: p => `${p.end} canopy ÷ total land area`,
    group: 'coverage',
  },
  {
    id: 'net_pct_of_area',
    label: () => '% of land area',
    shortLabel: () => 'Net / Area',
    description: () => 'Net change ÷ total land area of zone',
    group: 'net_change',
  },
  {
    id: 'net_pct_of_start_canopy',
    label: p => `% of ${p.start} canopy`,
    shortLabel: p => `Net / ${p.start}`,
    description: p => `Net change ÷ ${p.start} canopy area of zone`,
    group: 'net_change',
  },
]

export const DEFAULT_METHOD_ID = 'net_pct_of_start_canopy'

/** Colour-by metrics with labels resolved for a survey period. */
export function getColorMethods(period) {
  return COLOR_METHOD_DEFS.map(m => ({
    id: m.id,
    group: m.group,
    label: m.label(period),
    shortLabel: m.shortLabel(period),
    description: m.description(period),
  }))
}

// Metric ids used in links shared before periods existed
const LEGACY_METHOD_IDS = {
  canopy_2020_pct: 'canopy_end_pct',
  net_pct_of_2015_canopy: 'net_pct_of_start_canopy',
}
export function normalizeMethodId(id) {
  const mapped = LEGACY_METHOD_IDS[id] ?? id
  return COLOR_METHOD_DEFS.some(m => m.id === mapped) ? mapped : DEFAULT_METHOD_ID
}

/**
 * Add the derived canopy_end_pct (canopy at the period's end as a share of
 * land area) to a boundary feature's properties.
 */
export function normalizeStats(p) {
  const end = p.canopy_end_acres
  const area = p.land_area_acres
  return {
    ...p,
    canopy_end_pct: area > 0 && end != null
      ? parseFloat((end / area * 100).toFixed(2))
      : null,
  }
}

// ---------------------------------------------------------------------------
// Colour scale  (diverging: green = net gain, red = net loss)
// Breaks are computed from data so the full range is used.
// Index 0 is the most-negative (loss), last index is most-positive (gain).
// ---------------------------------------------------------------------------

export const CHOROPLETH_COLORS = [
  '#b2182b', // strong loss
  '#ef8a62', // moderate loss
  '#fddbc7', // mild loss
  '#d9f0d3', // mild gain
  '#7fbf7b', // moderate gain
  '#1b7837', // strong gain
]

// Diverging red→green scale for canopy coverage percentage
// Breaks are computed from data so the full range of the selected layer is used.
export const COVERAGE_COLORS = [
  '#b2182b', // lowest coverage
  '#ef8a62', // low coverage
  '#fddbc7', // below average
  '#d9f0d3', // above average
  '#7fbf7b', // high coverage
  '#1b7837', // highest coverage
]

// Street tree buffer area
export const STREET_BUFFER_PATH = `${STATIC_DATA_PREFIX}/streets/street_buffer_area.geojson`
export const STREET_CENTERLINES_PATH = `${STATIC_DATA_PREFIX}/streets/street_centerlines.geojson`
export const STREET_BUFFER_COLOR = '#2563eb'

// Canopy gain polygon colours (visible at high zoom)
// Loss/gain polygons are coloured by the survey interval in which the change
// happened, not by size: light = by the 2020 survey, dark = after it. In the
// 2015–2025 view both appear, so the colour tells the two halves apart.
export const TREE_GAIN_COLORS = {
  early: '#22c55e', // gained 2015–2020
  late:  '#15803d', // gained 2020–2025
}
const EARLY_INTERVAL_END = 2020

/** Colour for a change that had happened by survey year `changeEnd`. */
export function treeChangeColor(colors, changeEnd) {
  return Number(changeEnd) <= EARLY_INTERVAL_END ? colors.early : colors.late
}

/** MapLibre fill-color expression: by each polygon's change_end, falling back
 *  to the period's end year for tiles that don't carry the field. */
export function treeChangeColorExpr(colors, period) {
  return [
    'case',
    ['<=', ['to-number', ['coalesce', ['get', 'change_end'], period.end]], EARLY_INTERVAL_END],
    colors.early,
    colors.late,
  ]
}
export const TREE_GAINS_PMTILES_PATH = 'canopy_change/mature_tree_gains.pmtiles'  // period-relative
export const TREE_GAINS_SOURCE_LAYER = 'mature_tree_gains'

// Mature tree loss polygon colours (visible at high zoom)
export const TREE_LOSS_COLORS = {
  early: '#e74c3c', // lost 2015–2020
  late:  '#7b241c', // lost 2020–2025
}

// PMTiles source, period-relative (served from /public/data* via symlinks)
export const TREE_LOSSES_PMTILES_PATH = 'canopy_change/mature_tree_losses.pmtiles'

// MapLibre source-layer name (set in 03_generate_pmtiles.py via --layer flag)
export const TREE_LOSSES_SOURCE_LAYER = 'mature_tree_losses'

// Zoom level at which mature tree loss polygons become visible
export const TREE_LOSSES_MIN_ZOOM = 12

// Full canopy change layer (all change classes)
export const CANOPY_CHANGE_PMTILES_PATH = 'canopy_change/canopy_change_all.pmtiles'  // period-relative
export const CANOPY_CHANGE_SOURCE_LAYER = 'canopy_change_all'
export const CANOPY_CHANGE_MIN_ZOOM = 12
export const CANOPY_CHANGE_COLORS = {
  no_change: '#a8d5a2', // existing canopy (muted green)
  // Gain is blue to distinguish it from choropleth greens. Like the tree
  // polygons, light = changed 2015–2020, dark = changed 2020–2025.
  gain:      { early: '#93c5fd', late: '#1d4ed8' },
  loss:      { early: '#f87171', late: '#b91c1c' },
}

// ---------------------------------------------------------------------------
// Progressive disclosure — exploration stages & prompt cards
// ---------------------------------------------------------------------------

export const PROMPT_CARDS = {
  landing: {
    headline: "Pittsburgh's tree canopy is shrinking.",
    body: 'Between 2015 and 2020, neighborhoods across the city experienced significant canopy loss. Find yours to see the impact.',
    borderColor: 'var(--accent)',
  },
  'street-level': {
    headline: 'You can see the tree losses now.',
    body: null, // body is dynamic: "Click/Tap one to see the before & after Street View."
    borderColor: '#ef8a62',
  },
  // 'neighborhood' card is dynamic (built from selected feature data)
  // 'post-streetview' and 'exploring' have no prompt card
}

export const CTA_URL = 'https://shuc.org/about-us/committees/parks-and-open-space-committee/'

export const CTA_LINKS = {
  freeTree: {
    label: 'Request a Free Tree',
    description: 'City of Pittsburgh property owners',
    url: CTA_URL,
    emoji: '\u{1F333}',
  },
  treeCaptain: {
    label: 'Become a Tree Captain',
    description: 'Lead tree planting in your community',
    url: CTA_URL,
    emoji: '\u{1F3D8}\uFE0F',
  },
  volunteer: {
    label: 'Volunteer with SHUC',
    description: 'Join the Tree Committee',
    url: CTA_URL,
    emoji: '\u{1F91D}',
  },
}

export const LOCAL_STORAGE_KEY = 'pghCanopyExplorer'
