import { useState } from 'react'
import { BOUNDARY_LAYERS, getColorMethods } from '../config/layers'
import { PERIODS } from '../config/dataSource'
import { trackEvent } from '../utils/analytics'

const CHIP_LABELS = {
  neighborhoods:   'Neighborhoods',
  city_council:    'City Council',
  county_council:  'County Council',
  parks_municipal: 'City Parks',
  parks_county:    'County Parks',
  municipalities:  'Municipalities',
  streets:         'Streets',
}

export default function MobileChips({
  activeBoundaryLayerId,
  onBoundaryLayerChange,
  activeMethodId,
  onMethodChange,
  period,
  onPeriodChange,
  showTreeLosses,
  onShowTreeLossesChange,
  showTreeGains,
  onShowTreeGainsChange,
}) {
  const [openDropdown, setOpenDropdown] = useState(null) // 'period' | 'boundary' | 'metric' | null

  function toggleDropdown(name) {
    setOpenDropdown(d => d === name ? null : name)
  }

  function selectBoundary(id) {
    onBoundaryLayerChange(id)
    trackEvent('boundary_layer_change', { layer: id })
    setOpenDropdown(null)
  }

  function selectMethod(id) {
    onMethodChange(id)
    trackEvent('color_method_change', { method: id })
    setOpenDropdown(null)
  }

  const visibleLayers = BOUNDARY_LAYERS.filter(l => l.id !== 'none')
  const activeLayerLabel = CHIP_LABELS[activeBoundaryLayerId] ?? activeBoundaryLayerId
  const colorMethods = getColorMethods(period)
  const activeMethodShort = colorMethods.find(m => m.id === activeMethodId)?.shortLabel ?? activeMethodId

  function selectPeriod(id) {
    onPeriodChange(id)
    trackEvent('period_change', { period: id })
    setOpenDropdown(null)
  }

  return (
    <>
      <div className="mobile-chips-row">
        {/* Time period chip (hidden when the data source has only one) */}
        {PERIODS.length > 1 && (
          <button
            className={`mobile-chip mobile-chip--period${openDropdown === 'period' ? ' mobile-chip--active-green' : ''}`}
            onClick={() => toggleDropdown('period')}
          >
            {period.label} ▾
          </button>
        )}

        {/* Boundary picker chip */}
        <button
          className={`mobile-chip${openDropdown === 'boundary' ? ' mobile-chip--active-green' : ''}`}
          onClick={() => toggleDropdown('boundary')}
        >
          {activeLayerLabel} ▾
        </button>

        {/* Metric picker chip */}
        <button
          className={`mobile-chip${openDropdown === 'metric' ? ' mobile-chip--active-green' : ''}`}
          onClick={() => toggleDropdown('metric')}
        >
          {activeMethodShort} ▾
        </button>

        {/* Losses toggle chip */}
        <button
          className={`mobile-chip${showTreeLosses ? ' mobile-chip--active-amber' : ''}`}
          onClick={() => { onShowTreeLossesChange(!showTreeLosses); trackEvent('layer_toggle', { layer: 'tree_losses', enabled: !showTreeLosses }) }}
        >
          {showTreeLosses ? '● ' : '○ '}Losses
        </button>

        {/* Gains toggle chip */}
        <button
          className={`mobile-chip${showTreeGains ? ' mobile-chip--active-green' : ''}`}
          onClick={() => { onShowTreeGainsChange(!showTreeGains); trackEvent('layer_toggle', { layer: 'tree_gains', enabled: !showTreeGains }) }}
        >
          {showTreeGains ? '● ' : '○ '}Gains
        </button>
      </div>

      {/* Period dropdown */}
      {openDropdown === 'period' && (
        <>
          <div
            style={{ position: 'fixed', inset: 0, zIndex: 199 }}
            onClick={() => setOpenDropdown(null)}
          />
          <div className="chip-dropdown">
            {PERIODS.map(pd => (
              <div
                key={pd.id}
                className={`chip-dropdown-item${period.id === pd.id ? ' chip-dropdown-item--active' : ''}`}
                onClick={() => selectPeriod(pd.id)}
              >
                {pd.label}
              </div>
            ))}
          </div>
        </>
      )}

      {/* Boundary dropdown */}
      {openDropdown === 'boundary' && (
        <>
          <div
            style={{ position: 'fixed', inset: 0, zIndex: 199 }}
            onClick={() => setOpenDropdown(null)}
          />
          <div className="chip-dropdown">
            {visibleLayers.map(l => (
              <div
                key={l.id}
                className={`chip-dropdown-item${activeBoundaryLayerId === l.id ? ' chip-dropdown-item--active' : ''}`}
                onClick={() => selectBoundary(l.id)}
              >
                {l.label}
              </div>
            ))}
          </div>
        </>
      )}

      {/* Metric dropdown */}
      {openDropdown === 'metric' && (
        <>
          <div
            style={{ position: 'fixed', inset: 0, zIndex: 199 }}
            onClick={() => setOpenDropdown(null)}
          />
          <div className="chip-dropdown" style={{ left: '130px' }}>
            {colorMethods.map(m => (
              <div
                key={m.id}
                className={`chip-dropdown-item${activeMethodId === m.id ? ' chip-dropdown-item--active' : ''}`}
                onClick={() => selectMethod(m.id)}
              >
                {m.label}
              </div>
            ))}
          </div>
        </>
      )}
    </>
  )
}
