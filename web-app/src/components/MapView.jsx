import { useState, useRef, useCallback, useMemo, useEffect } from 'react'
import Map, { Source, Layer, Popup, Marker, NavigationControl, ScaleControl } from 'react-map-gl/maplibre'
import maplibregl from 'maplibre-gl'
import { Protocol } from 'pmtiles'
import 'maplibre-gl/dist/maplibre-gl.css'

import TreePopup from './TreePopup'
import StreetViewModal from './StreetViewModal'
import useStreetView from '../hooks/useStreetView'
import { trackEvent } from '../utils/analytics'
import {
  CHOROPLETH_COLORS,
  TREE_LOSS_COLORS,
  periodFile,
  STREET_CENTERLINES_PATH,
  TREE_LOSSES_PMTILES_PATH,
  TREE_LOSSES_SOURCE_LAYER,
  TREE_LOSSES_MIN_ZOOM,
  TREE_GAIN_COLORS,
  DEFAULT_VIEW,
  treeChangeColorExpr,
  TREE_GAINS_PMTILES_PATH,
  TREE_GAINS_SOURCE_LAYER,
  STREET_BUFFER_COLOR,
  CANOPY_CHANGE_PMTILES_PATH,
  CANOPY_CHANGE_SOURCE_LAYER,
  CANOPY_CHANGE_MIN_ZOOM,
  CANOPY_CHANGE_COLORS,
} from '../config/layers'
import { buildColorExpression } from '../hooks/useLayerData'
import InfoPanel from './InfoPanel'
import PopupDragPan from './PopupDragPan'

// Register the pmtiles:// protocol with MapLibre once at module load.
try {
  const pmtilesProtocol = new Protocol()
  maplibregl.addProtocol('pmtiles', pmtilesProtocol.tile.bind(pmtilesProtocol))
} catch (err) {
  console.error('Failed to register pmtiles protocol:', err)
}

function computeCentroid(geometry) {
  let sumLng = 0, sumLat = 0, count = 0
  const walk = coords => {
    if (typeof coords[0] === 'number') { sumLng += coords[0]; sumLat += coords[1]; count++ }
    else coords.forEach(walk)
  }
  walk(geometry.coordinates)
  return count > 0 ? { lng: sumLng / count, lat: sumLat / count } : { lng: 0, lat: 0 }
}

// Light CartoDB Positron basemap — free, no API key required
const BASE_STYLE = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json'

const DEFAULT_CENTER = { longitude: DEFAULT_VIEW.lng, latitude: DEFAULT_VIEW.lat, zoom: DEFAULT_VIEW.zoom }

const FIT_DURATION_MS = 800

const TREE_LAYER_IDS = ['tree-losses-grove', 'tree-losses-tree', 'tree-gains-grove', 'tree-gains-tree']

// Layers that must always render on top of boundary layers, in stacking order
const LAYERS_ON_TOP = [
  'tree-losses-grove', 'tree-losses-tree', 'tree-losses-outline',
  'tree-gains-grove', 'tree-gains-tree', 'tree-gains-outline',
]

export default function MapView({
  layerData,
  activeLayerConfig,
  activeMethodId,
  period,
  colorBreaks,
  choroplethColors,
  showTreeLosses,
  showTreeGains,
  showStreetBuffer,

  showCanopyChange,
  streetCenterlines,
  selectedFeatureName,
  selectedFeatureRank,
  hoveredFeature,
  onHover,
  onHoverEnd,
  onFeatureClick,
  userLocation,
  addressMarker,
  onAddressMarkerDismiss,
  flyToLocation,
  onFlyToComplete,
  onZoom,
  onMapMove,
  onActiveTreeChange,
  onShare,
  isMobile,
  sheetState,
  initialCenter,
  initialZoom,
  skipInitialFit,
  pendingTree,
  onPendingTreeHandled,
}) {
  const mapRef = useRef(null)
  const [mapLoaded, setMapLoaded] = useState(false)
  const [clickedTree, setClickedTree] = useState(null)
  const [clickedBoundary, setClickedBoundary] = useState(null)
  const [lastDismissedTree, setLastDismissedTree] = useState(null) // for yellow highlight after SV close
  // Flag: true when the boundary popup was just set by a direct map click so the
  // selectedFeatureName effect below doesn't immediately override it with a centroid.
  const boundaryFromClickRef = useRef(false)
  const { loading: svLoading, panoData: svPanoData, disabled: svDisabled, disableReason: svDisableReason } = useStreetView(
    clickedTree, streetCenterlines,
    // "Before" imagery predates the survey interval this polygon changed in
    Number(clickedTree?.feature?.properties?.change_start) || period.start,
  )

  // Build pmtiles:// URLs relative to the page's base URL.
  // This works regardless of what subdirectory the app is deployed to.
  const appBaseUrl = useMemo(() => {
    const base = document.baseURI || window.location.href
    // Remove filename/query/hash to get the directory
    return base.replace(/\/[^/]*$/, '')
  }, [])

  const treeLossesUrl = useMemo(
    () => `pmtiles://${appBaseUrl}/${periodFile(TREE_LOSSES_PMTILES_PATH, period.id)}`, [appBaseUrl, period.id])
  const treeGainsUrl = useMemo(
    () => `pmtiles://${appBaseUrl}/${periodFile(TREE_GAINS_PMTILES_PATH, period.id)}`, [appBaseUrl, period.id])
  const canopyChangeUrl = useMemo(
    () => `pmtiles://${appBaseUrl}/${periodFile(CANOPY_CHANGE_PMTILES_PATH, period.id)}`, [appBaseUrl, period.id])

  const treeLossColor = useMemo(() => treeChangeColorExpr(TREE_LOSS_COLORS, period), [period])
  const canopyLossColor = useMemo(() => treeChangeColorExpr(CANOPY_CHANGE_COLORS.loss, period), [period])
  const canopyGainColor = useMemo(() => treeChangeColorExpr(CANOPY_CHANGE_COLORS.gain, period), [period])
  const treeGainColor = useMemo(() => treeChangeColorExpr(TREE_GAIN_COLORS, period), [period])

  const isLineLayer = activeLayerConfig?.geometryType === 'line'
  const hoveredName = hoveredFeature?.feature?.properties?.name ?? ''

  // Build list of interactive (clickable/hoverable) layer IDs
  const interactiveLayerIds = useMemo(() => {
    const ids = []
    if (layerData) ids.push(isLineLayer ? 'boundary-line' : 'boundary-fill')
    if (showTreeLosses) ids.push('tree-losses-grove', 'tree-losses-tree')
    if (showTreeGains) ids.push('tree-gains-grove', 'tree-gains-tree')
    return ids
  }, [layerData, isLineLayer, showTreeLosses, showTreeGains])

  // Fill colour expression, recomputed when method or breaks change
  const colors = choroplethColors || CHOROPLETH_COLORS
  const fillColorExpr = useMemo(
    () => buildColorExpression(activeMethodId, colorBreaks, colors),
    [activeMethodId, colorBreaks, colors]
  )

  // Enforce layer stacking: tree gain/loss layers must always render
  // above boundary layers. When sources load at different times,
  // react-map-gl may add layers in the wrong order.
  useEffect(() => {
    const map = mapRef.current?.getMap()
    if (!map) return
    const reorder = () => {
      for (const id of LAYERS_ON_TOP) {
        if (map.getLayer(id)) map.moveLayer(id)
      }
    }
    // Reorder now and also whenever new source data finishes loading
    reorder()
    map.on('sourcedata', reorder)
    return () => map.off('sourcedata', reorder)
  }, [layerData, showTreeLosses, showTreeGains])

  // Fly to / fit the selected feature when the selection (or the mobile sheet
  // covering it) changes — not when only its stats were reloaded, e.g. after a
  // survey-period switch, which would yank the viewport back to the zone.
  // A shared link already carries the viewport to show, so its selection is
  // treated as fitted and the map stays where the link put it.
  const fittedRef = useRef(skipInitialFit ? 'initial' : null)
  const fitTargetRef = useRef(null)   // { center, zoom, at } of the fit in flight
  useEffect(() => {
    if (!selectedFeatureName) { fittedRef.current = null; return }
    if (!layerData || !mapRef.current) return
    const fitKey = `${activeLayerConfig?.id}|${selectedFeatureName}|${isMobile}|${sheetState}`
    if (fittedRef.current === fitKey) return
    if (fittedRef.current === 'initial') { fittedRef.current = fitKey; return }
    const feature = layerData.features.find(
      f => f.properties?.name === selectedFeatureName
    )
    if (!feature) return

    const map = mapRef.current.getMap()
    const bounds = new maplibregl.LngLatBounds()
    const addCoords = coords => {
      if (typeof coords[0] === 'number') bounds.extend(coords)
      else coords.forEach(addCoords)
    }
    fittedRef.current = fitKey
    addCoords(feature.geometry.coordinates)
    // On mobile, add extra bottom padding so the feature isn't hidden behind the sheet
    const bottomPad = isMobile && sheetState !== 'peek'
      ? Math.round(window.innerHeight * (sheetState === 'full' ? 0.85 : 0.55))
      : 60
    const fit = { padding: { top: 60, left: 60, right: 60, bottom: bottomPad }, maxZoom: 15 }
    // Remember where this fit will end, so the popup that opens with it can
    // adjust the destination instead of panning a second time afterwards.
    const cam = map.cameraForBounds(bounds, fit)
    fitTargetRef.current = cam ? { center: cam.center, zoom: cam.zoom, at: performance.now() } : null
    map.fitBounds(bounds, { ...fit, duration: FIT_DURATION_MS })
  }, [selectedFeatureName, layerData, activeLayerConfig, isMobile, sheetState])

  // Show info popup when a feature is selected via search (not via map click).
  // Map clicks set clickedBoundary directly and raise the boundaryFromClickRef flag
  // so this effect skips them — it only fires for search-driven selections.
  useEffect(() => {
    if (!selectedFeatureName || !layerData) return
    if (boundaryFromClickRef.current) {
      boundaryFromClickRef.current = false
      return
    }
    const feature = layerData.features?.find(f => f.properties?.name === selectedFeatureName)
    if (!feature) return
    // If the popup is already open on this zone (e.g. the survey period just
    // changed and fresh stats arrived), keep it where it is; otherwise place it
    // at the zone's centroid.
    setClickedBoundary(prev => ({ // eslint-disable-line react-hooks/set-state-in-effect
      feature,
      lngLat: prev?.feature?.properties?.name === selectedFeatureName
        ? prev.lngLat
        : computeCentroid(feature.geometry),
    }))
  }, [selectedFeatureName, layerData])

  // Fly to user's location when requested
  useEffect(() => {
    if (!flyToLocation || !mapRef.current) return
    const map = mapRef.current.getMap()
    map.flyTo({
      center: [flyToLocation.longitude, flyToLocation.latitude],
      zoom: flyToLocation.zoom ?? 15,
      ...(flyToLocation.bearing != null && { bearing: flyToLocation.bearing }),
      ...(flyToLocation.pitch != null && { pitch: flyToLocation.pitch }),
      duration: 1200,
    })
    onFlyToComplete()
  }, [flyToLocation, onFlyToComplete])

  const [hoveredTree, setHoveredTree] = useState(null)

  // Clear boundary popup when active layer changes
  useEffect(() => { setClickedBoundary(null) }, [activeLayerConfig]) // eslint-disable-line react-hooks/set-state-in-effect

  // Tree polygons differ per survey period — drop any open tree popup,
  // Street View and highlight when the period changes.
  useEffect(() => {
    setClickedTree(null) // eslint-disable-line react-hooks/set-state-in-effect
    setHoveredTree(null)
    setLastDismissedTree(null)
  }, [period.id])

  // Notify App of active tree (for URL hash sharing)
  useEffect(() => {
    if (onActiveTreeChange) {
      if (clickedTree) {
        const p = clickedTree.feature.properties
        onActiveTreeChange({
          lat: p.centroid_lat ?? clickedTree.lngLat.lat,
          lng: p.centroid_lon ?? clickedTree.lngLat.lng,
          type: clickedTree.isGain ? 'gain' : 'loss',
        })
      } else {
        onActiveTreeChange(null)
      }
    }
  }, [clickedTree, onActiveTreeChange])

  // Handle pending tree from URL hash — query the map for the tree feature at the given coords
  useEffect(() => {
    if (!pendingTree || !mapLoaded || !mapRef.current) return
    const map = mapRef.current.getMap()
    // Wait briefly for tiles to load at the target zoom
    const timer = setTimeout(() => {
      const pt = map.project([pendingTree.lng, pendingTree.lat])
      const features = map.queryRenderedFeatures(
        [[pt.x - 10, pt.y - 10], [pt.x + 10, pt.y + 10]],
        { layers: TREE_LAYER_IDS }
      )
      if (features.length > 0) {
        const f = features[0]
        setClickedTree({
          feature: f,
          lngLat: { lng: pendingTree.lng, lat: pendingTree.lat },
          isGain: pendingTree.type === 'gain',
        })
      }
      if (onPendingTreeHandled) onPendingTreeHandled()
    }, 1500)
    return () => clearTimeout(timer)
  }, [pendingTree, mapLoaded, onPendingTreeHandled])

  // When multiple interactive layers overlap, prefer tree polygons over boundary fill
  const pickTreeFeature = (features) =>
    features?.find(f => TREE_LAYER_IDS.includes(f.layer?.id))

  const handleMouseMove = useCallback(e => {
    const treeFeature = pickTreeFeature(e.features)
    const feature = treeFeature || e.features?.[0]
    if (treeFeature) {
      setHoveredTree({
        feature: treeFeature,
        lngLat: e.lngLat,
        isGain: treeFeature.layer.id.startsWith('tree-gains'),
      })
      onHoverEnd()
    } else if (feature) {
      setHoveredTree(null)
      onHover({ feature, lngLat: e.lngLat })
    } else {
      setHoveredTree(null)
      onHoverEnd()
    }
  }, [onHover, onHoverEnd])

  const handleMouseLeave = useCallback(() => onHoverEnd(), [onHoverEnd])

  const handleClick = useCallback(e => {
    setLastDismissedTree(null) // clear highlight from previous SV dismissal
    const treeFeature = pickTreeFeature(e.features)
    const feature = treeFeature || e.features?.[0]
    if (!feature) {
      setClickedTree(null)
      setHoveredTree(null)
      setClickedBoundary(null)
      return
    }
    if (treeFeature) {
      const isGain = treeFeature.layer.id.startsWith('tree-gains')
      setHoveredTree(null)
      setClickedBoundary(null)
      setClickedTree({
        feature: treeFeature,
        lngLat: e.lngLat,
        isGain,
      })
      trackEvent('tree_polygon_click', { type: isGain ? 'gain' : 'loss' })
    } else {
      setClickedTree(null)
      setHoveredTree(null)
      boundaryFromClickRef.current = true
      setClickedBoundary({ feature, lngLat: e.lngLat })
      onFeatureClick(feature.properties?.name)
      trackEvent('feature_select', { name: feature.properties?.name, source: 'map_click' })
    }
  }, [onFeatureClick])

  // Tell App where the map is (for the URL hash / share links)
  const reportViewport = useCallback(map => {
    if (onZoom) onZoom(map.getZoom())
    if (onMapMove) {
      const center = map.getCenter()
      onMapMove({ lat: center.lat, lng: center.lng })
    }
  }, [onZoom, onMapMove])
  const popupDraggingRef = useRef(false)
  const handlePopupDragEnd = useCallback(() => {
    const map = mapRef.current?.getMap()
    if (map) reportViewport(map)
  }, [reportViewport])

  const handleMapError = useCallback(e => {
    console.error('[MapView] Map error:', e)
  }, [])

  return (
    <>
    <Map
      ref={mapRef}
      mapLib={maplibregl}
      mapStyle={BASE_STYLE}
      initialViewState={{
        longitude: initialCenter?.lng ?? DEFAULT_CENTER.longitude,
        latitude: initialCenter?.lat ?? DEFAULT_CENTER.latitude,
        zoom: initialZoom ?? DEFAULT_CENTER.zoom,
      }}
      style={{ width: '100%', height: '100%' }}
      interactiveLayerIds={interactiveLayerIds}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      onClick={handleClick}
      onLoad={() => setMapLoaded(true)}
      onError={handleMapError}
      onMoveEnd={e => {
        // While a popup is being dragged the map moves on every pointer event;
        // the viewport is reported once, when the drag ends.
        if (!popupDraggingRef.current) reportViewport(e.target)
      }}
      cursor={hoveredFeature || hoveredTree ? 'pointer' : 'grab'}
    >
      <NavigationControl position="bottom-right" showCompass={false} />
      <ScaleControl position="bottom-left" unit="imperial" />

      {/* ── Street buffer area (render below boundary so choropleth is on top) */}
      {showStreetBuffer && (
        <Source
          id="street-buffer"
          type="geojson"
          data={STREET_CENTERLINES_PATH}
        >
          <Layer
            id="street-buffer-fill"
            type="line"
            minzoom={TREE_LOSSES_MIN_ZOOM}
            paint={{
              'line-color': STREET_BUFFER_COLOR,
              // 50 ft buffer each side = 100 ft = ~30.5 m total width.
              // At Pittsburgh lat ~40.4°, meters/pixel ≈ 119030 / 2^z,
              // so width doubles exactly with each zoom level (base-2 exponential).
              'line-width': ['interpolate', ['exponential', 2], ['zoom'], 12, 1, 18, 67],
              'line-opacity': 0.25,
            }}
          />
        </Source>
      )}

      {/* ── Full canopy change layer (3.3M polygons, PMTiles) ──────── */}
      {mapLoaded && (
        <Source id="canopy-change" type="vector" url={canopyChangeUrl}>
          <Layer
            {...{
              id: 'canopy-no-change',
              type: 'fill',
              'source-layer': CANOPY_CHANGE_SOURCE_LAYER,
              minzoom: CANOPY_CHANGE_MIN_ZOOM,
              layout: { visibility: showCanopyChange ? 'visible' : 'none' },
              filter: ['==', ['get', 'change_class'], 'no_change'],
              paint: {
                'fill-color': CANOPY_CHANGE_COLORS.no_change,
                'fill-opacity': 0.5,
              },
            }}
          />
          <Layer
            {...{
              id: 'canopy-gain',
              type: 'fill',
              'source-layer': CANOPY_CHANGE_SOURCE_LAYER,
              minzoom: CANOPY_CHANGE_MIN_ZOOM,
              layout: { visibility: showCanopyChange ? 'visible' : 'none' },
              filter: ['==', ['get', 'change_class'], 'gain'],
              paint: {
                'fill-color': canopyGainColor,
                'fill-opacity': 0.7,
              },
            }}
          />
          <Layer
            {...{
              id: 'canopy-loss',
              type: 'fill',
              'source-layer': CANOPY_CHANGE_SOURCE_LAYER,
              minzoom: CANOPY_CHANGE_MIN_ZOOM,
              layout: { visibility: showCanopyChange ? 'visible' : 'none' },
              filter: ['==', ['get', 'change_class'], 'loss'],
              paint: {
                'fill-color': canopyLossColor,
                'fill-opacity': 0.7,
              },
            }}
          />
        </Source>
      )}

      {/* ── Boundary choropleth ─────────────────────────────────────── */}
      {layerData && !isLineLayer && (
        <Source id="boundary" type="geojson" data={layerData}>
          <Layer
            id="boundary-fill"
            type="fill"
            paint={{
              'fill-color': fillColorExpr,
              'fill-opacity': [
                'interpolate', ['linear'], ['zoom'],
                11, ['case', ['==', ['get', 'name'], selectedFeatureName ?? ''], 0.9, 0.75],
                12, ['case', ['==', ['get', 'name'], selectedFeatureName ?? ''], 0.55, 0.4],
              ],
            }}
          />
          <Layer
            id="boundary-outline"
            type="line"
            paint={{
              'line-color': '#333',
              'line-width': 1.5,
              'line-opacity': ['interpolate', ['linear'], ['zoom'], 11, 0.7, 12, 0.3],
            }}
          />
          <Layer
            id="boundary-labels"
            type="symbol"
            layout={{
              'text-field': ['get', 'name'],
              'text-size': 11,
              'text-anchor': 'center',
              'text-allow-overlap': false,
              'text-ignore-placement': false,
            }}
            paint={{
              'text-color': '#1a1a2e',
              'text-halo-color': '#ffffff',
              'text-halo-width': 1.5,
            }}
          />
          <Layer
            id="boundary-hovered"
            type="line"
            filter={['==', ['get', 'name'], hoveredName]}
            paint={{
              'line-color': '#facc15',
              'line-width': 3,
              'line-opacity': 0.9,
            }}
          />
          <Layer
            id="boundary-selected"
            type="line"
            filter={['==', ['get', 'name'], selectedFeatureName ?? '']}
            paint={{
              'line-color': '#1a1a2e',
              'line-width': 3,
            }}
          />
        </Source>
      )}

      {/* ── Street layer (line geometry) ──────────────────────────────── */}
      {layerData && isLineLayer && (
        <Source id="boundary" type="geojson" data={layerData}>
          <Layer
            id="boundary-line"
            type="line"
            paint={{
              'line-color': fillColorExpr,
              'line-width': [
                'case',
                ['==', ['get', 'name'], selectedFeatureName ?? ''],
                8,
                5,
              ],
              'line-opacity': 0.85,
            }}
          />
          <Layer
            id="boundary-labels"
            type="symbol"
            minzoom={14}
            layout={{
              'text-field': ['get', 'name'],
              'text-size': 10,
              'symbol-placement': 'line',
              'text-allow-overlap': false,
            }}
            paint={{
              'text-color': '#1a1a2e',
              'text-halo-color': '#ffffff',
              'text-halo-width': 1.5,
            }}
          />
          <Layer
            id="boundary-hovered"
            type="line"
            filter={['==', ['get', 'name'], hoveredName]}
            paint={{
              'line-color': '#facc15',
              'line-width': 8,
              'line-opacity': 0.9,
            }}
          />
          <Layer
            id="boundary-selected"
            type="line"
            filter={['==', ['get', 'name'], selectedFeatureName ?? '']}
            paint={{
              'line-color': '#facc15',
              'line-width': 10,
              'line-opacity': 0.9,
            }}
          />
        </Source>
      )}

      {/* ── Mature tree loss polygons (PMTiles) ─────────────────────── */}
      {mapLoaded && (
        <Source id="tree-losses" type="vector" url={treeLossesUrl}>
          <Layer
            {...{
              id: 'tree-losses-grove',
              type: 'fill',
              'source-layer': TREE_LOSSES_SOURCE_LAYER,
              minzoom: TREE_LOSSES_MIN_ZOOM,
              layout: { visibility: showTreeLosses ? 'visible' : 'none' },
              filter: showStreetBuffer
                ? ['all', ['==', ['get', 'size_category'], 'grove'], ['==', ['get', 'in_street_buffer'], 1]]
                : ['==', ['get', 'size_category'], 'grove'],
              paint: {
                'fill-color': treeLossColor,
                'fill-opacity': 0.8,
              },
            }}
          />
          <Layer
            {...{
              id: 'tree-losses-tree',
              type: 'fill',
              'source-layer': TREE_LOSSES_SOURCE_LAYER,
              minzoom: TREE_LOSSES_MIN_ZOOM,
              layout: { visibility: showTreeLosses ? 'visible' : 'none' },
              filter: showStreetBuffer
                ? ['all', ['==', ['get', 'size_category'], 'tree'], ['==', ['get', 'in_street_buffer'], 1]]
                : ['==', ['get', 'size_category'], 'tree'],
              paint: {
                'fill-color': treeLossColor,
                'fill-opacity': 0.8,
              },
            }}
          />
          <Layer
            {...{
              id: 'tree-losses-outline',
              type: 'line',
              'source-layer': TREE_LOSSES_SOURCE_LAYER,
              minzoom: TREE_LOSSES_MIN_ZOOM + 1,
              layout: { visibility: showTreeLosses ? 'visible' : 'none' },
              filter: showStreetBuffer
                ? ['==', ['get', 'in_street_buffer'], 1]
                : ['has', 'size_category'],
              paint: {
                'line-color': '#5b0909',
                'line-width': 0.8,
                'line-opacity': 0.6,
              },
            }}
          />
        </Source>
      )}

      {/* ── Gain polygons (PMTiles) ────────────────────────────────── */}
      {mapLoaded && (
        <Source id="tree-gains" type="vector" url={treeGainsUrl}>
          <Layer
            {...{
              id: 'tree-gains-grove',
              type: 'fill',
              'source-layer': TREE_GAINS_SOURCE_LAYER,
              minzoom: TREE_LOSSES_MIN_ZOOM,
              layout: { visibility: showTreeGains ? 'visible' : 'none' },
              filter: showStreetBuffer
                ? ['all', ['==', ['get', 'size_category'], 'grove'], ['==', ['get', 'in_street_buffer'], 1]]
                : ['==', ['get', 'size_category'], 'grove'],
              paint: {
                'fill-color': treeGainColor,
                'fill-opacity': 0.8,
              },
            }}
          />
          <Layer
            {...{
              id: 'tree-gains-tree',
              type: 'fill',
              'source-layer': TREE_GAINS_SOURCE_LAYER,
              minzoom: TREE_LOSSES_MIN_ZOOM,
              layout: { visibility: showTreeGains ? 'visible' : 'none' },
              filter: showStreetBuffer
                ? ['all', ['==', ['get', 'size_category'], 'tree'], ['==', ['get', 'in_street_buffer'], 1]]
                : ['==', ['get', 'size_category'], 'tree'],
              paint: {
                'fill-color': treeGainColor,
                'fill-opacity': 0.8,
              },
            }}
          />
          <Layer
            {...{
              id: 'tree-gains-outline',
              type: 'line',
              'source-layer': TREE_GAINS_SOURCE_LAYER,
              minzoom: TREE_LOSSES_MIN_ZOOM + 1,
              layout: { visibility: showTreeGains ? 'visible' : 'none' },
              filter: showStreetBuffer
                ? ['==', ['get', 'in_street_buffer'], 1]
                : ['has', 'size_category'],
              paint: {
                'line-color': '#0a4a1e',
                'line-width': 0.8,
                'line-opacity': 0.6,
              },
            }}
          />
        </Source>
      )}

      {/* ── User location blue dot ───────────────────────────────── */}
      {userLocation && (
        <Marker
          longitude={userLocation.longitude}
          latitude={userLocation.latitude}
          anchor="center"
        >
          <div className="user-location-dot" />
        </Marker>
      )}

      {/* ── Address search marker (red pin + label popup) ─────────── */}
      {addressMarker && (
        <>
          <Marker
            longitude={addressMarker.lng}
            latitude={addressMarker.lat}
            anchor="bottom"
          >
            <div className="address-marker-pin" title={addressMarker.label} />
          </Marker>
          <Popup
            longitude={addressMarker.lng}
            latitude={addressMarker.lat}
            anchor="top"
            offset={6}
            closeButton
            closeOnClick={false}
            onClose={() => onAddressMarkerDismiss?.()}
            className="address-marker-popup"
          >
            <div className="address-marker-popup-text">{addressMarker.label}</div>
          </Popup>
        </>
      )}

      {/* ── Yellow highlight ring on last-dismissed street view tree ──── */}
      {lastDismissedTree && !clickedTree && (() => {
        const p = lastDismissedTree.feature.properties
        const lat = p.centroid_lat ?? lastDismissedTree.lngLat.lat
        const lng = p.centroid_lon ?? lastDismissedTree.lngLat.lng
        return (
          <Marker longitude={lng} latitude={lat} anchor="center">
            <div style={{
              width: 28, height: 28, borderRadius: '50%',
              border: '3px solid #facc15', background: 'rgba(250,204,21,0.25)',
              pointerEvents: 'none',
            }} />
          </Marker>
        )
      })()}

      {/* ── Click popup (boundary zones) — persistent until dismissed ────── */}
      {/* Hidden while a new period's stats load, so old numbers never show under new labels */}
      {clickedBoundary && !clickedTree && layerData && (
        <Popup
          longitude={clickedBoundary.lngLat.lng}
          latitude={clickedBoundary.lngLat.lat}
          closeButton={true}
          closeOnClick={false}
          anchor="bottom-left"
          maxWidth="300px"
          className="popup-with-close"
          onClose={() => setClickedBoundary(null)}
        >
          <PopupDragPan
            mapRef={mapRef}
            revealKey={clickedBoundary.feature?.properties?.name}
            anchor={clickedBoundary.lngLat}
            fitTargetRef={fitTargetRef}
            fitDuration={FIT_DURATION_MS}
            draggingRef={popupDraggingRef}
            onDragEnd={handlePopupDragEnd}
          >
          <InfoPanel
            feature={clickedBoundary.feature}
            method={activeMethodId}
            period={period}
            rank={selectedFeatureRank}
            onExemplarClick={(exemplar) => {
              const synthetic = {
                feature: {
                  properties: {
                    centroid_lat: exemplar.lat,
                    centroid_lon: exemplar.lon,
                    loss_acres: exemplar.acres,
                    size_category: exemplar.sizeCategory,
                    in_street_buffer: 1,
                  },
                },
                lngLat: { lng: exemplar.lon, lat: exemplar.lat },
                isGain: false,
              }
              setClickedBoundary(null)
              setHoveredTree(null)
              setLastDismissedTree(null)
              setClickedTree(synthetic)
              if (mapRef.current) {
                mapRef.current.getMap().flyTo({
                  center: [exemplar.lon, exemplar.lat],
                  zoom: 17,
                  duration: 1200,
                })
              }
              trackEvent('exemplar_cta_click', {
                boundary_layer: activeLayerConfig?.id,
                boundary_name: exemplar.name,
              })
            }}
          />
          </PopupDragPan>
        </Popup>
      )}

      {/* ── Hover popup (tree gain/loss) — no close button ──────────── */}
      {hoveredTree && !clickedTree && (
        <Popup
          longitude={hoveredTree.lngLat.lng}
          latitude={hoveredTree.lngLat.lat}
          closeButton={false}
          closeOnClick={false}
          anchor="bottom"
          maxWidth="300px"
        >
          <TreePopup
            feature={hoveredTree.feature}
            isGain={hoveredTree.isGain}
            streetCenterlines={streetCenterlines}
            hoverMode
            onClickStreetView={() => {
              setClickedTree(hoveredTree)
              setHoveredTree(null)
            }}
          />
        </Popup>
      )}

      {/* ── Click popup (tree gain/loss — Street View + close button) ── */}
      {clickedTree && !svPanoData && (
        <Popup
          longitude={clickedTree.lngLat.lng}
          latitude={clickedTree.lngLat.lat}
          closeButton={true}
          closeOnClick={false}
          anchor="bottom"
          maxWidth="300px"
          className="popup-with-close"
          onClose={() => setClickedTree(null)}
        >
          <PopupDragPan
            mapRef={mapRef}
            revealKey={`${clickedTree.lngLat.lng},${clickedTree.lngLat.lat}`}
            draggingRef={popupDraggingRef}
            onDragEnd={handlePopupDragEnd}
          >
            <TreePopup
              feature={clickedTree.feature}
              isGain={clickedTree.isGain}
              streetCenterlines={streetCenterlines}
              streetViewLoading={svLoading}
              streetViewDisabled={svDisabled}
              disableReason={svDisableReason}
            />
          </PopupDragPan>
        </Popup>
      )}
    </Map>

      {svPanoData && clickedTree && (
        <StreetViewModal
          key={svPanoData?.currentImageUrl}
          panoData={svPanoData}
          isGain={clickedTree.isGain}
          feature={clickedTree.feature}
          onClose={() => {
            setLastDismissedTree(clickedTree)
            setClickedTree(null)
          }}
          onShare={onShare ? async () => {
            const p = clickedTree.feature.properties
            return onShare({
              lat: p.centroid_lat ?? clickedTree.lngLat.lat,
              lng: p.centroid_lon ?? clickedTree.lngLat.lng,
              type: clickedTree.isGain ? 'gain' : 'loss',
            })
          } : null}
        />
      )}
    </>
  )
}
