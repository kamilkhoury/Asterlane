// Pure view model. The snapshot clock can lead the display by up to ten seconds.
const live13 = (stamp, now) =>
  Number.isFinite(stamp) && Number.isFinite(now) && now - stamp < 17 && stamp <= now + 10
function calibrationFrame13(snapshot, current) {
  const c = snapshot?.calibration124
  return c &&
    current &&
    Number.isFinite(snapshot.ts) &&
    Number.isFinite(c.ts) &&
    snapshot.ts - c.ts >= 0 &&
    snapshot.ts - c.ts <= 17
    ? c
    : null
}
const esc = (t) =>
  String(t ?? '—').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )

// A log write can belong to another task. Only a matching output measurement
// can establish a current rate. Keep historical phases separate from activity.
const runtimeStates = new Set([
  'Idle candidate', 'Slot released', 'Observing', 'Progress', 'Connected',
  'Computing', 'Review', 'Other backend', 'Suspended', 'Stopped',
])
const loggedPhases = new Set(['Reading prompt', 'Starting', 'Generating', 'Released'])

function inferenceDisplay(sample, now = Date.now() / 1000) {
  const { ts, ai = {}, life, liveRate, speed } = sample || {}
  const recent = (stamp, limit) =>
    Number.isFinite(stamp) && stamp > 0 && stamp <= ts && stamp <= now && now - stamp < limit
  const updated = ai?.logUpdated ?? ai?.stamp
  const hasLog = loggedPhases.has(ai?.phase) && recent(updated, Infinity)
  const age = hasLog ? Math.floor(now - updated) : 0
  const elapsed = age < 60 ? age + 's' : age < 3600 ? Math.floor(age / 60) + 'm' : Math.floor(age / 3600) + 'h'
  const history = hasLog ? ai.phase + ' · log updated ' + elapsed + ' ago' : 'Unavailable'
  const view = (status, rate = null) => ({ status, rate, history })
  if (!recent(ts, 17)) return view('Reading unavailable')
  if (sample.processScanValid !== true || !Array.isArray(sample.clients)) return view('Unknown')
  const state = life?.state
  if (!runtimeStates.has(state)) return view('Unknown')
  if (state === 'Stopped' || state === 'Other backend') return view(state)
  if (state === 'Suspended' || sample.held) return view('Paused')
  if (state === 'Idle candidate' || state === 'Slot released') return view(state)
  const latest = speed?.latest
  if (
    ai?.phase === 'Generating' &&
    recent(ai.stamp, 15) &&
    ai.event != null && latest?.event === ai.event &&
    ai.task != null && ai.task !== '' && latest?.task === ai.task &&
    recent(latest.ts, 10) &&
    Number.isFinite(liveRate) && liveRate >= 0 && latest.rate === liveRate
  )
    return view(liveRate > 0 ? 'Generating' : state, liveRate)
  return view(state)
}
