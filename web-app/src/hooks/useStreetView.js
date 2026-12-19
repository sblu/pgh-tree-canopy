/**
 * useStreetView — lazily loads the Google Maps JS SDK, discovers
 * historical + current Street View panoramas for a clicked tree polygon,
 * and returns Static API image URLs for a before/after comparison.
 */
import { useState, useEffect, useRef } from 'react'
import bearing from '@turf/bearing'
import { point } from '@turf/helpers'
import { getStreetViewPosition } from '../utils/streetView'
import { importLibrary, isBootstrapFailed, markBootstrapFailed } from '../services/googleMaps'

const API_KEY = import.meta.env.VITE_GOOGLE_MAPS_API_KEY || ''

// ── Helpers ─────────────────────────────────────────────────────────────

// Street View panoramas dated on or before March of the period's first survey
// year count as "before"; anything later counts as "after".
const historicalCutoff = startYear => `${startYear}-03`

/** Months when trees have leaves — prefer these for before/after imagery */
const LEAF_ON_MONTHS = new Set(['03', '04', '05', '06', '07', '08', '09'])
function isLeafOn(dateStr) {
  const month = dateStr?.split('-')[1]
  return LEAF_ON_MONTHS.has(month)
}

/**
 * Extract { pano, date } pairs from the StreetViewPanoramaData.time array.
 * The date property name is minified by Google and varies between API versions,
 * so we search for a YYYY-MM string or Date object among each entry's values.
 */
function parseTimeEntries(timeArray) {
  if (!timeArray?.length) return []
  return timeArray.map(entry => {
    const panoId = entry.pano
    if (!panoId) return null
    let dateStr = null
    for (const val of Object.values(entry)) {
      if (val === panoId) continue
      if (typeof val === 'string' && /^\d{4}-\d{2}$/.test(val)) {
        dateStr = val
        break
      }
      if (val instanceof Date && !isNaN(val)) {
        dateStr = `${val.getFullYear()}-${String(val.getMonth() + 1).padStart(2, '0')}`
        break
      }
    }
    return dateStr ? { pano: panoId, date: dateStr } : null
  }).filter(Boolean)
}

/** "2014-08" → "August 2014" */
function formatDate(dateStr) {
  if (!dateStr) return 'Unknown date'
  const [year, month] = dateStr.split('-')
  const names = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
  ]
  return `${names[parseInt(month, 10) - 1] || month} ${year}`
}

function buildStaticUrl(panoId, heading) {
  return (
    `https://maps.googleapis.com/maps/api/streetview` +
    `?size=600x400&pano=${panoId}&heading=${heading.toFixed(1)}&pitch=0&key=${API_KEY}`
  )
}

function isPermanentError(err) {
  if (isBootstrapFailed()) return true
  const code = err?.code || ''
  const msg = (err?.message || '').toLowerCase()
  return (
    code === 'REQUEST_DENIED' ||
    code === 'OVER_QUERY_LIMIT' ||
    msg.includes('failed to load google maps') ||
    msg.includes('could not load') ||
    msg.includes('403') ||
    msg.includes('request_denied')
  )
}

// ── Hook ────────────────────────────────────────────────────────────────

export default function useStreetView(clickedTree, streetCenterlines, startYear = 2015) {
  const [loading, setLoading] = useState(false)
  const [panoData, setPanoData] = useState(null)
  const [disabled, setDisabled] = useState(!API_KEY)
  const [disableReason, setDisableReason] = useState(
    !API_KEY ? 'no-api-key' : null
  )
  const requestIdRef = useRef(0)
  const disabledRef = useRef(!API_KEY)

  useEffect(() => {
    // Nothing to do if no polygon clicked, or API is permanently disabled
    if (!clickedTree || disabledRef.current) {
      setPanoData(null)
      setLoading(false)
      return
    }

    // Catch auth failures that fired during page load (e.g. gm_authFailure
    // set bootstrapFailed before the user ever clicked a tree polygon)
    if (isBootstrapFailed()) {
      disabledRef.current = true
      setDisabled(true)
      setDisableReason('sdk-load-failed')
      setPanoData(null)
      setLoading(false)
      return
    }

    const currentRequestId = ++requestIdRef.current
    const p = clickedTree.feature.properties

    // Compute camera position on nearest street
    const pos = getStreetViewPosition(p.centroid_lat, p.centroid_lon, streetCenterlines)
    if (!pos) {
      setPanoData(null)
      setLoading(false)
      return
    }

    setLoading(true)
    setPanoData(null)

    // Wall-clock safety net: if the async work hasn't finished in 3 seconds,
    // force-disable Street View so the popup shows a direct link instead of
    // hanging on "Loading..." forever.  Normal lookups complete in < 1 s;
    // anything longer almost certainly means the SDK is blocked or broken.
    const timeoutId = setTimeout(() => {
      if (currentRequestId === requestIdRef.current) {
        console.warn('[useStreetView] Timed out — falling back to direct link')
        markBootstrapFailed()
        disabledRef.current = true
        setDisabled(true)
        setDisableReason('sdk-load-failed')
        setPanoData(null)
        setLoading(false)
      }
    }, 3000)

    ;(async () => {
      try {
        const { StreetViewService, StreetViewSource } = await importLibrary('streetView')
        if (currentRequestId !== requestIdRef.current) return

        const service = new StreetViewService()
        const response = await service.getPanorama({
          location: { lat: pos.lat, lng: pos.lng },
          radius: 50,
          source: StreetViewSource.OUTDOOR,
        })
        if (currentRequestId !== requestIdRef.current) return

        const data = response.data

        // Parse available time periods
        const timeEntries = parseTimeEntries(data.time)
        timeEntries.sort((a, b) => b.date.localeCompare(a.date))

        // Current (after loss): prefer leaf-on among post-cutoff panos,
        // fall back to most recent post-cutoff. Null if no post-cutoff panos exist.
        const cutoff = historicalCutoff(startYear)
        const postCutoff = timeEntries.filter(e => e.date > cutoff)
        const currentLeafOn = postCutoff.find(e => isLeafOn(e.date))
        const currentEntry = currentLeafOn || postCutoff[0] || null

        // Historical (before loss): prefer leaf-on among pre-cutoff panos,
        // fall back to any pano from that period. Null if none exist.
        const historicalCandidates = timeEntries.filter(e => e.date <= cutoff)
        const historicalLeafOn = historicalCandidates.find(e => isLeafOn(e.date))
        const historicalEntry = historicalLeafOn || historicalCandidates[0] || null

        // Recalculate heading from actual pano location → centroid
        // (the pano may be offset from our computed camera position)
        const ll = data.location.latLng
        const actualLat = typeof ll.lat === 'function' ? ll.lat() : ll.lat
        const actualLng = typeof ll.lng === 'function' ? ll.lng() : ll.lng
        const centroid = point([p.centroid_lon, p.centroid_lat])
        const panoPoint = point([actualLng, actualLat])
        const headingToCentroid = (bearing(panoPoint, centroid) + 360) % 360

        const streetViewUrl =
          `https://www.google.com/maps/@${actualLat},${actualLng},3a,75y,` +
          `${headingToCentroid.toFixed(1)}h,90t/data=!3m1!1e1`

        const currentImageUrl = currentEntry
          ? buildStaticUrl(currentEntry.pano, headingToCentroid)
          : null
        const historicalImageUrl = historicalEntry
          ? buildStaticUrl(historicalEntry.pano, headingToCentroid)
          : null

        // Reverse geocode the pano location for an address label
        let address = null
        try {
          const { Geocoder } = await importLibrary('geocoding')
          const geocoder = new Geocoder()
          const geoResponse = await geocoder.geocode({
            location: { lat: actualLat, lng: actualLng },
          })
          if (geoResponse.results?.[0]) {
            address = geoResponse.results[0].formatted_address
          }
        } catch {
          // Geocoding is optional — silently skip if it fails
        }

        setPanoData({
          currentImageUrl,
          historicalImageUrl,
          currentDate: currentEntry ? formatDate(currentEntry.date) : null,
          historicalDate: historicalEntry ? formatDate(historicalEntry.date) : null,
          streetViewUrl,
          address,
        })
      } catch (err) {
        clearTimeout(timeoutId)
        const code = err?.code || ''
        const msg = err?.message || String(err)
        console.warn('[useStreetView]', msg, code ? `(code: ${code})` : '', err)
        if (currentRequestId !== requestIdRef.current) return

        if (isPermanentError(err)) {
          console.warn('[useStreetView] Permanent error — disabling Street View imagery')
          markBootstrapFailed()
          disabledRef.current = true
          setDisabled(true)
          const reason = code === 'OVER_QUERY_LIMIT' ? 'quota-exceeded'
            : (code === 'REQUEST_DENIED' || msg.includes('request_denied') || msg.includes('403')) ? 'api-restricted'
            : 'sdk-load-failed'
          setDisableReason(reason)
        }
        setPanoData(null)
      } finally {
        clearTimeout(timeoutId)
        if (currentRequestId === requestIdRef.current) {
          setLoading(false)
        }
      }
    })()
  }, [clickedTree, streetCenterlines, startYear])

  return { loading, panoData, disabled, disableReason }
}
