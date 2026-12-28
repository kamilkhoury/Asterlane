// Heartbeats and progress change continuously. Sort only by start and identity.
function orderedTransfers(rows, identity = row => row.id, start = row => row?.start) {
  if (rows.length < 2) return rows
  return rows
    .map(row => {
      const at = start(row)
      const time = Number.isFinite(at) && at > 0 && at <= s.ts ? at : Infinity
      return { row, time, key: String(identity(row)) }
    })
    .sort((a, b) => a.time - b.time || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0))
    .map(item => item.row)
}
function modelIdentity(x, title, now = s.ts) {
  return JSON.stringify([
    title, x.destination, x.app, x.revision || x.repos[0]?.revision,
    x.workerId, workerStart(x, now), x.health?.session,
  ])
}
function workerStart(x, now = s.ts) {
  return Number.isSafeInteger(x.started) && x.started > 0 && x.started <= x.ts && x.started <= now
    ? x.started : null
}
const transferTimes = new Map()
function transferTiming(x, title, now) {
  const h = x.health,
    checking = x.readback || x.phase === 'readback' || (h?.checkingFiles > 0 && h.streams === 0)
  const id = modelIdentity(x, title, now)
  const at = h?.heartbeat ?? x.ts
  const value = checking ? (x.registered ? x.verified : h?.checking) : x.received
  const limit = checking ? (x.registered ? x.total : h?.checkingTotal) : x.total
  let rec = transferTimes.get(id)
  if (!rec) {
    if (transferTimes.size >= 64) transferTimes.delete(transferTimes.keys().next().value)
    const first = x.repos.map((r) => r.first).filter((t) => Number.isFinite(t) && t <= now)
    const started = workerStart(x, now)
    rec = {
      start: started ?? (first.length ? Math.min(...first) : now),
      label: started ? 'Started ' : first.length ? 'First check ' : 'First seen ',
      points: [],
    }
    transferTimes.set(id, rec)
  }
  const elapsed = Math.max(0, Math.floor((x.complete ? x.ts : now) - rec.start))
  const span = (v) =>
    [Math.floor(v / 3600), Math.floor(v / 60) % 60, v % 60].map((n) => String(n).padStart(2, '0')).join(':')
  const start =
    rec.label + stamp(rec.start) + ' · ' + span(elapsed) + ' elapsed'
  if (!Number.isFinite(at) || at > now || at < rec.latest)
    return { phase: 'review', eta: 'Out-of-order report', start, moving: false }
  rec.latest = at
  const stale = now - at > (h ? 25 : 120)
  const wait =
    (x.registered && !['receiving', 'readback'].includes(x.workerPhase)) ||
    x.stopped ||
    x.mismatch ||
    stale ||
    /paused|failed|stale|invalid|no progress|conflict|watch/i.test(x.phase || '')
  const phase = x.complete
    ? 'done'
    : wait
      ? 'review'
      : checking
        ? 'checking'
        : x.registered || h?.streams > 0
          ? 'downloading'
          : 'review'
  const samples = rec.points,
    last = samples.at(-1)
  if (last && last.at === at && last.value !== value && phase === rec.phase && limit === rec.limit)
    return { phase: 'review', eta: 'Conflicting readings', start, moving: false }
  if (
    wait ||
    rec.limit !== limit ||
    phase !== rec.phase ||
    (last && (at < last.at || value < last.value || at - last.at > 30))
  )
    samples.length = 0
  rec.limit = limit
  rec.phase = phase
  let eta = 'Measuring rate'
  if (phase === 'done') eta = 'Finished ' + stamp(x.ts)
  else if (phase === 'review' || !Number.isFinite(value) || !Number.isFinite(limit) || value >= limit)
    eta = 'No reliable finish estimate'
  else {
    if (!samples.length || at > samples.at(-1).at) samples.push({ at, value })
    while (samples.length > 1 && at - samples[0].at > 90) samples.shift()
    const first = samples[0],
      seconds = at - first.at
    const moving = samples.length > 1 && value > samples.at(-2).value
    if (seconds >= 15 && moving && now - at < 25) {
      const remaining = Math.ceil(((limit - value) * seconds) / (value - first.value))
      if (remaining > 0 && remaining <= 604800)
        eta =
          (checking ? 'Readback' : 'Transfer') +
          ' ETA ≈ ' +
          stamp(at + remaining) +
          ' · ' +
          Math.ceil(remaining / 60) +
          ' min'
    } else if (seconds >= 15 || now - at >= 25) eta = 'Waiting for new progress'
  }
  const receiving =
    phase === 'downloading' &&
    (!h || (h.streams > 0 && now - h.lastByte106 < 10 && h.lastByte106 <= now && x.growth > 0))
  const moving = grew('transfer/' + id + '/' + (checking ? 'verify' : 'receive'), value, limit, at, receiving)
  if (last && value > last.value && at > last.at && !wait && samples.length > 1) rec.lastAdvance = at
  return { phase, eta, start, moving, lastAdvance: rec.lastAdvance }
}
