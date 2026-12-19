/**
 * TreePopup — shown when a user hovers or clicks on a loss/gain polygon.
 * Displays size info and a Google Street View link to see the location.
 * In hoverMode, shows data with a "click for Street View" hint.
 */
import { useMemo } from 'react'
import { getStreetViewUrl } from '../utils/streetView'

const DISABLE_REASONS = {
  'no-api-key': 'Street View imagery not configured',
  'api-restricted': 'Street View API access denied',
  'quota-exceeded': 'Street View API quota exceeded',
  'sdk-load-failed': 'Street View failed to load',
}

export default function TreePopup({ feature, isGain, streetCenterlines, hoverMode, onClickStreetView, streetViewLoading, streetViewDisabled, disableReason }) {
  const p = feature?.properties

  // Compute Street View URL: position on nearest street, aimed at polygon centroid
  const streetViewUrl = useMemo(
    () => p ? getStreetViewUrl(p.centroid_lat, p.centroid_lon, streetCenterlines) : null,
    [p, streetCenterlines]
  )

  if (!feature) return null

  const sizeCategory = isGain
    ? (p.size_category === 'grove' ? 'Large gain' : 'Medium gain')
    : (p.size_category === 'grove' ? 'Large loss' : 'Medium loss')
  const rawAcres = isGain ? p.gain_acres : p.loss_acres
  const acres = rawAcres != null
    ? Number(rawAcres).toFixed(3)
    : null

  return (
    <div className="tree-popup">
      <div className={`tree-popup-header ${isGain ? 'gain' : 'loss'}`}>
        {isGain ? 'Canopy Gain' : 'Canopy Loss'}
      </div>
      <div className="tree-popup-body">
        <div className="tree-popup-row">
          <span className="tree-popup-label">Type</span>
          <span>{sizeCategory}</span>
        </div>
        {p.change_start != null && p.change_end != null && (
          <div className="tree-popup-row">
            <span className="tree-popup-label">{isGain ? 'Gained' : 'Lost'}</span>
            <span>{p.change_start}–{p.change_end}</span>
          </div>
        )}
        {acres != null && (
          <div className="tree-popup-row">
            <span className="tree-popup-label">Area</span>
            <span>{acres} acres</span>
          </div>
        )}
        {hoverMode ? (
          <button className="tree-popup-hint tree-popup-hint--btn" onClick={e => { e.stopPropagation(); onClickStreetView?.() }}>
            Click for Google Street View
          </button>
        ) : (streetViewLoading && !streetViewDisabled) ? (
          <div className="tree-popup-hint">
            Loading Street View...
          </div>
        ) : streetViewUrl ? (
          <>
            <a
              className="tree-popup-streetview"
              href={streetViewUrl}
              target="_blank"
              rel="noreferrer"
            >
              Open in Google Street View
            </a>
            {streetViewDisabled && disableReason && (
              <div className="tree-popup-disable-reason">
                {DISABLE_REASONS[disableReason] || disableReason}
              </div>
            )}
          </>
        ) : (
          <div className="tree-popup-no-coords">
            Coordinates not available
          </div>
        )}
      </div>
    </div>
  )
}
