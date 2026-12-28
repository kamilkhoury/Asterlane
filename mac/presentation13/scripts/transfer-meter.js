// Rate evidence expires independently of the visual refresh cycle.
const meterSamples = new Map()
// Keep the high-water timestamp even across invalid or reordered reports.
// Repainting the same reading preserves motion only until its original expiry.
function grew(key, value, total, at, active, asOf = s.ts) {
  const prev = meterSamples.get(key)
  if (
    !Number.isFinite(asOf) ||
    !Number.isFinite(at) ||
    at > asOf ||
    asOf - at >= 10 ||
    !Number.isSafeInteger(value) ||
    value < 0 ||
    (total != null && (!Number.isSafeInteger(total) || total < value)) ||
    (prev && at < prev.at)
  )
    return false
  if (prev && at === prev.at) {
    if (!active || prev.value !== value || prev.total !== total) prev.moving = false
    return prev.moving
  }
  if (!prev && meterSamples.size >= 512) meterSamples.delete(meterSamples.keys().next().value)
  const moving = Boolean(
    active &&
    prev &&
    prev.total === total &&
    at - prev.at <= 15 &&
    value > prev.value &&
    (total == null || value < total),
  )
  meterSamples.set(key, { value, total, at, moving })
  return moving
}
function meterPercent(pct) {
  return (pct < 100 ? Math.min(99.99, pct) : 100).toFixed(2)
}
function receivedMeter(pct, moving, label, phase = '') {
  // Progress is completion, not load. Color describes the observed operation.
  const outcome = String(phase).toLowerCase()
  if (['failed','error','mismatch','paused','stalled','review','done','complete','verified'].includes(outcome)) moving = false
  const band = ['failed','error','mismatch'].includes(outcome) ? 'high'
    : ['stalled','review','recovery'].includes(outcome) ? 'watch'
    : ['verified','done','complete'].includes(outcome) ? 'normal'
    : moving || ['checking','readback'].includes(outcome) ? 'activity' : 'unknown'
  const known = Number.isFinite(pct) && pct >= 0 && pct <= 100
  const attrs = label
    ? 'role="progressbar" aria-label="' +
      esc(label) +
      '" aria-valuemin="0" aria-valuemax="100" ' +
      (known ? 'aria-valuenow="' + meterPercent(pct) + '"' : 'aria-valuetext="Total unknown"')
    : 'aria-hidden="true"'
  const motion = moving ? (known ? (pct < 100 ? ' alive111' : '') : ' moving87') : ''
  return (
    '<span class="flow111' +
    motion +
    '" ' +
    attrs +
    ' data-transfer-band="' + band + '"><i style="width:' +
    (known ? pct : moving ? 26 : 0) +
    '%"></i></span>'
  )
}
function flow111(x, title) {
  const h = x.health,
    delta = s.ts - h?.lastByte106,
    age = s.ts - h?.heartbeat
  const fresh = h && age >= -5 && age <= 25 && !x.stopped && !x.mismatch && !x.complete
  const moving = x.clock?.moving && fresh && h.streams > 0
  const pct = cap84((100 * x.received) / x.total)
  const note = x.complete
    ? 'Verified'
    : x.stopped
      ? 'Stopped'
      : x.mismatch
        ? 'Receipt mismatch'
        : !fresh
          ? 'No fresh worker reading'
          : h.watch112
            ? h.watch112 + ' stream(s) waiting for data'
            : moving
              ? 'Receiving · ' + rate52(x.growth)
              : h.idle + age >= 180
                ? 'Stalled · recovery watch'
                : delta > 30 && h.streams
                  ? 'No new bytes for ' +
                    Math.floor(delta) +
                    's' +
                    (h.checkingFiles ? ' · checking files' : '')
                  : h.checkingFiles
                    ? 'Checking files'
                    : 'Waiting for next byte sample'
  return (
    inspectMeter(
      receivedMeter(pct, moving, 'Received', x.mismatch ? 'mismatch' : x.complete ? 'done' :
        !fresh ? '' : !h.checkingFiles && h.idle + age >= 180 && !moving ? 'stalled' : x.clock?.phase),
      title + ' received',
      x.repos[0]?.revision,
      x.received,
      x.total,
      x.ts,
      workerEvidence109(x, note),
    ) +
    '<b>' +
    esc(note) +
    '</b>　'
  )
}
