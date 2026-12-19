/**
 * PopupDragPan — wraps the content of a MapLibre popup so that
 *   1. dragging the popup pans the map (popup and map move together, exactly
 *      like dragging the map itself), and
 *   2. when the popup opens, the map shifts just enough to bring the whole
 *      popup — in particular its close button — clear of the top bar, chips
 *      and controls panel. If the map is at that moment flying to the selected
 *      zone, the flight's destination is adjusted instead, so there is one
 *      movement rather than a fly followed by a corrective pan.
 *
 * Render it as the direct child of a react-map-gl <Popup>.
 */
import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'

const DRAG_THRESHOLD_PX = 5
const MARGIN_PX = 8
const WORLD_PX = 512            // MapLibre world size in px at zoom 0
const FIT_TARGET_MAX_AGE_MS = 1000

/** Bottom edge of whatever covers the top of the map (top bar, mobile chips). */
function topObstruction(containerRect) {
  let top = containerRect.top
  for (const sel of ['.top-bar', '.mobile-chips-row']) {
    const el = document.querySelector(sel)
    if (el) top = Math.max(top, el.getBoundingClientRect().bottom)
  }
  return top + MARGIN_PX
}

export default function PopupDragPan({
  mapRef, revealKey, anchor, fitTargetRef, fitDuration = 800, draggingRef, onDragEnd, children,
}) {
  const wrapRef = useRef(null)
  const onDragEndRef = useRef(onDragEnd)
  useEffect(() => { onDragEndRef.current = onDragEnd }, [onDragEnd])

  // ── Drag the popup → pan the map ──────────────────────────────────────
  useEffect(() => {
    const el = wrapRef.current?.closest('.maplibregl-popup-content')
    const map = mapRef.current?.getMap()
    if (!el || !map) return
    let start = null        // { id, x, y } of the pointer that went down
    let last = null
    let dragging = false

    const swallowClick = e => { e.stopPropagation(); e.preventDefault() }

    const onDown = e => {
      if (e.pointerType === 'mouse' && e.button !== 0) return
      start = { id: e.pointerId, x: e.clientX, y: e.clientY }
      last = { x: e.clientX, y: e.clientY }
      dragging = false
    }
    const onMove = e => {
      if (!start || e.pointerId !== start.id) return
      if (!dragging) {
        if (Math.hypot(e.clientX - start.x, e.clientY - start.y) < DRAG_THRESHOLD_PX) return
        dragging = true
        if (draggingRef) draggingRef.current = true
        el.setPointerCapture(e.pointerId)
        el.classList.add('popup-dragging')
        map.stop()
      }
      e.preventDefault()
      map.panBy([last.x - e.clientX, last.y - e.clientY], { animate: false })
      last = { x: e.clientX, y: e.clientY }
    }
    const onUp = e => {
      if (!start || e.pointerId !== start.id) return
      start = null
      if (!dragging) return
      dragging = false
      el.classList.remove('popup-dragging')
      if (el.hasPointerCapture(e.pointerId)) el.releasePointerCapture(e.pointerId)
      // A drag that ends over a button must not count as a click on it
      window.addEventListener('click', swallowClick, { capture: true, once: true })
      setTimeout(() => window.removeEventListener('click', swallowClick, { capture: true }), 0)
      if (draggingRef) draggingRef.current = false
      onDragEndRef.current?.()
    }

    el.addEventListener('pointerdown', onDown)
    el.addEventListener('pointermove', onMove)
    el.addEventListener('pointerup', onUp)
    el.addEventListener('pointercancel', onUp)
    return () => {
      el.removeEventListener('pointerdown', onDown)
      el.removeEventListener('pointermove', onMove)
      el.removeEventListener('pointerup', onUp)
      el.removeEventListener('pointercancel', onUp)
      if (draggingRef) draggingRef.current = false
    }
  }, [mapRef, draggingRef])

  // ── On open: shift the map so the whole popup is visible ──────────────
  useEffect(() => {
    const map = mapRef.current?.getMap()
    if (!map) return
    // How far the map must move ([dx, dy] px, panBy convention) for a popup
    // occupying `r` to clear everything that covers the map.
    const offsetToReveal = (r, c) => {
      const top = topObstruction(c)
      const left = c.left + MARGIN_PX
      let right = c.right - MARGIN_PX
      // Desktop controls panel sits over the map's right edge
      const panel = document.querySelector('.controls-panel')?.getBoundingClientRect()
      if (panel && panel.bottom > r.top && panel.top < r.bottom) right = Math.min(right, panel.left - MARGIN_PX)

      let dx = 0
      if (r.right > right) dx = r.right - right
      else if (r.left < left) dx = r.left - left
      const dy = r.top < top ? r.top - top : 0
      return [dx, dy]
    }
    const popupRect = () => wrapRef.current?.closest('.maplibregl-popup')?.getBoundingClientRect()

    const reveal = () => {
      const r = popupRect()
      if (!r) return
      const [dx, dy] = offsetToReveal(r, map.getContainer().getBoundingClientRect())
      if (dx || dy) map.panBy([dx, dy], { duration: 300 })
    }

    // A fit to the selected zone is in flight: work out where the popup will
    // be when it lands and fold the correction into the flight's destination.
    const adjustFit = target => {
      const r = popupRect()
      if (!r || !anchor || map.getBearing() !== 0 || map.getPitch() !== 0) return false
      const c = map.getContainer().getBoundingClientRect()
      const worldPx = WORLD_PX * 2 ** target.zoom
      const mc = maplibregl.MercatorCoordinate.fromLngLat(target.center)
      const ma = maplibregl.MercatorCoordinate.fromLngLat(anchor)
      const now = map.project(anchor)                     // anchor on screen now
      const shiftX = c.width / 2 + (ma.x - mc.x) * worldPx - now.x
      const shiftY = c.height / 2 + (ma.y - mc.y) * worldPx - now.y
      const landed = {
        top: r.top + shiftY, bottom: r.bottom + shiftY,
        left: r.left + shiftX, right: r.right + shiftX,
      }
      const [dx, dy] = offsetToReveal(landed, c)
      if (dx || dy) {
        const center = new maplibregl.MercatorCoordinate(mc.x + dx / worldPx, mc.y + dy / worldPx).toLngLat()
        map.flyTo({ center, zoom: target.zoom, duration: fitDuration })
      }
      return true
    }

    const timer = setTimeout(() => {
      const target = fitTargetRef?.current
      if (target && performance.now() - target.at < FIT_TARGET_MAX_AGE_MS) {
        fitTargetRef.current = null
        if (adjustFit(target)) return
      }
      // Otherwise: correct once the map is at rest
      if (map.isMoving()) map.once('moveend', reveal)
      else reveal()
    }, 0)
    return () => { clearTimeout(timer); map.off('moveend', reveal) }
  // `anchor` is read when the popup opens; a later anchor change (same popup,
  // new stats) must not re-run the reveal.
  }, [mapRef, revealKey]) // eslint-disable-line react-hooks/exhaustive-deps

  return <div ref={wrapRef}>{children}</div>
}
