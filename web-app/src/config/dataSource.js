/**
 * Survey periods and where their data lives.
 *
 * Canopy change is derived from the 2015, 2020 and 2025 canopy rasters for
 * three periods. Files live under
 *   data-2025/<period>/…        (period-specific stats, polygons, tiles)
 *   data/streets/…              (street buffer + centerlines, period-independent)
 *
 * In development the data folders are symlinks into data-pipeline/ output;
 * see "Dev Setup" in CLAUDE.md.
 */

export const PERIODS = [
  { id: '2020_2025', start: 2020, end: 2025, label: '2020–2025' },
  { id: '2015_2020', start: 2015, end: 2020, label: '2015–2020' },
  { id: '2015_2025', start: 2015, end: 2025, label: '2015–2025' },
]

export const DEFAULT_PERIOD_ID = PERIODS[0].id

// Links shared before periods existed carry no period and meant 2015–2020.
export const LEGACY_LINK_PERIOD_ID = '2015_2020'

export function getPeriod(id) {
  return PERIODS.find(p => p.id === id) ?? PERIODS[0]
}

/** Folder holding period-specific files (boundary stats, tree polygons, tiles). */
export function periodDataPrefix(periodId) {
  return `data-2025/${getPeriod(periodId).id}`
}

/** Folder holding period-independent files (street buffer, centerlines). */
export const STATIC_DATA_PREFIX = 'data'
