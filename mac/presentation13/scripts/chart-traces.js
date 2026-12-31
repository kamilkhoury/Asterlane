function decode85(raw) {
  if (typeof Uint8Array.fromBase64 === 'function') return Uint8Array.fromBase64(raw)
  const text = atob(raw),
    out = new Uint8Array(text.length)
  for (let i = 0; i < out.length; i++) out[i] = text.charCodeAt(i)
  return out
}
function gap85(t = edge88()) {
  return t < s.ts - 3600
    ? 90
    : !loaded88 && s.range === '1h' && s.history.length >= 120 && s.history.length <= 175
      ? 25
      : 8
}
function traceGap85(a, b) {
  return b - a > Math.max(gap85(a), gap85(b))
}
function gapLabel85(a, b) {
  const from = new Date(a * 1000), to = new Date(b * 1000)
  const day = from.toDateString() !== to.toDateString()
  const clock = d => (day ? d.toLocaleDateString() + ' ' : '') + d.toTimeString().slice(0, 8)
  const seconds = b - a
  const duration = (seconds >= 3600 ? Math.floor(seconds / 3600) + 'h ' : '') +
    (seconds >= 60 ? Math.floor(seconds % 3600 / 60) + 'm ' : '') + seconds % 60 + 's'
  return clock(from) + ' – ' + clock(to) + ' · ' + duration
}
const sendInk152 = 'var(--send152,var(--link102))'
function trace85(k, max) {
  const base = k === 4 || k === 5 ? 30 : 57,
    h = k === 5 ? -27 : k === 4 ? 27 : 53,
    xAt = t => 576 * (1 - (edge88() - t) / (span83 * 60)),
    paint = paint115('level101' + k, channels115[k],
      frames83.map(([t,a,m]) => [t,a[k],m]), xAt, k === 6 ? memoryCue115 : null),
    ink = paint.stroke
  let line = '',
    fill = '',
    part = '',
    first = '',
    last = '',
    prior = 0,
    oldY,
    points = ''
  function close() {
    if (!part) return
    if (first === last) points += 'M' + first + ' ' + oldY + 'h.2'
    else {
      line += part
      fill += part + 'V' + base + 'H' + first + 'Z'
    }
    part = ''
  }
  let guide = '', startAt = null
  for (const [t, a, ram] of frames83) {
    if (k === 6 && ram?.m.boundary != null && Number.isFinite(a[k])) {
      const y = (base - h * ram.m.boundary / max).toFixed(2)
      const x = xAt(t).toFixed(2)
      guide += startAt == null || traceGap85(startAt,t) ? 'M' + x + ' ' + y : 'H' + x + 'V' + y
      startAt = t
    } else startAt = null
    const v = a[k]
    if (!Number.isFinite(v)) {
      close()
      continue
    }
    if (traceGap85(prior, t)) close()
    const x = xAt(t).toFixed(3),
      y = (base - (h * v) / max).toFixed(2)
    if (!part) {
      first = x
      part = 'M' + x + ' ' + y
    } else if (+x - last > 2.6) {
      const m = ((+x + +last) / 2).toFixed(2)
      part += 'C' + m + ' ' + oldY + ' ' + m + ' ' + y + ' ' + x + ' ' + y
    } else part += 'L' + x + ' ' + y
    last = x
    oldY = y
    prior = t
  }
  close()
  const lastPoint = frames83.at(-1)
  const lastValue = lastPoint?.[1][k]
  const latest = lastPoint && Number.isFinite(lastValue) && lastPoint[0] === edge88() &&
    (past88 != null || current85())
  const endpoint = latest && (k === 6 ? memoryCue115(lastPoint) : signal115(channels115[k],lastValue,lastPoint[0]))
  // A round, non-scaling path stays circular in the responsive SVG viewport.
  const tipTone = k === 5 && endpoint?.state === 'activity' ? sendInk152 : endpoint?.tone
  const mark = latest ? '<path class="tip152" vector-effect="non-scaling-stroke" d="M' +
    xAt(lastPoint[0]) + ' ' + (base - h * lastValue / max) +
    'h-.001" stroke-linecap="round" stroke-width="5" stroke="' + tipTone + '"/>' : ''
  const direction = k === 5 ? ' class="sent152" stroke-dasharray="5 3"' :
    k === 4 ? ' class="received152"' : ''
  const reserve = guide ? '<path class="reserve115" d="' + guide +
    '" fill="none" stroke="var(--note102)" stroke-dasharray="3 4" vector-effect="non-scaling-stroke" opacity=".62"/>' : ''
  // Only activity ink varies by direction. Preserve measured health and unavailable states.
  const defs = k === 5 ? paint.defs.replaceAll(tones115.activity, sendInk152) : paint.defs
  return defs + '<path d="' + fill + '" fill="' + ink + '" opacity=".09"/>' +
    reserve + '<path' + direction + ' vector-effect="non-scaling-stroke" d="' + line + points +
    '" style="stroke:' + ink + '" fill="none" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"/>' + mark
}
