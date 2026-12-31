// A single bounded in-memory register backs the bell, page lists and verification.
const cases85 = new Map(),
  selected85 = new Map()
let jump85 = null
function current85() {
  return live13(s?.ts, Date.now() / 1000) && !document.body.classList.contains('stale')
}
const kinds85 = {
  cpu: [
    'decision',
    'Saturated cores can delay input, background processing and inference.',
    'CPU below the alert threshold',
  ],
  memory: [
    'list',
    'Compression and swapping can slow other applications or interrupt a large job.',
    'Normal memory pressure',
  ],
  thermal: ['machine80', 'Thermal throttling can slow CPU and GPU work.', 'Nominal or fair thermal state'],
  battery: [
    'energy',
    'An unexpected sleep or shutdown can interrupt unsaved work.',
    'Charge above the low limit, or confirmed charging on AC',
  ],
  power: [
    'energy',
    'The battery can continue to drain while connected.',
    'External power with nonnegative battery flow',
  ],
  disk: [
    'volumes',
    'Temporary files, checkpoints and large writes may fail.',
    'Local free space back above the reserve',
  ],
  route: [
    'links82',
    'Connections tied to the previous interface may reconnect or stop.',
    'A stable default interface and gateway after the change notice expires',
  ],
  wifi: [
    'duplex84',
    'Transfers over Wi-Fi may stall or switch routes.',
    'Wi-Fi signal above the configured threshold',
  ],
  wait: [
    'routing',
    'Submitting again may duplicate a pending request.',
    'Hermes receiving data with no overdue wait',
  ],
  runtime: [
    'inferenceBody',
    'An idle server can retain memory and draw power. Stopping an active server would interrupt requests.',
    'The managed server has stopped or has observable active work',
  ],
  scheduler: [
    'decision',
    'The intended priority may differ from the operating system setting.',
    'A new controller report with no errors',
  ],
  continuity: [
    'safety',
    'Managed work may be deferred while capacity recovers.',
    'The controller is ready with no capacity block',
  ],
  integrity: [
    'watch86',
    'Affected files may be unsafe to reuse. Asterlane verified copies are held.',
    'Two clean catalog cycles without findings, not a full rehash',
  ],
  mirror: [
    'mirror85',
    'A partial model cannot be treated as verified or ready for deployment.',
    'A fresh mirror report with no file issues',
  ],
  queue: [
    'queueBody',
    'Dependent tasks cannot rely on this result. Keep original data until verification succeeds.',
    'This job finishes successfully with no skipped entries',
  ],
}
function type85(x) {
  return x.key.startsWith('queue-') ? 'queue' : x.key
}
function job85(x) {
  return (s.queue || []).find((q) => 'queue-' + q.id === x.key)
}
function catalog85() {
  const r = s.sentinel86?.recheck86
  return r &&
    [r.completed, r.requested, r.clean].every((n) => Number.isSafeInteger(n) && n >= 0) &&
    r.clean <= 2 &&
    r.clean <= r.completed
    ? r
    : null
}
function proof85(x) {
  const t = s.ts,
    b = s.power,
    l = s.diagnosis.limits,
    r = s.radio || {},
    n = s.fabric?.network82 || {},
    m = s.downloads85?.mirror
  const j = job85(x),
    [total, free] = s.local
  const fresh = (at, age = 100) => Number.isFinite(at) && t >= at && t - at <= age
  const valid = Number.isFinite
  const result = (ok, reading, at = t) => ({ ok, reading, at })
  switch (type85(x)) {
    case 'cpu':
      return result(valid(s.cpu) && s.cpu < l.cpu, pc(s.cpu) + ' CPU · limit ' + l.cpu + '%')
    case 'memory':
      return result(s.pressure === 'Normal', s.pressure + ' · ' + gb(s.continuity.head) + ' headroom')
    case 'thermal':
      return result(['Nominal', 'Fair'].includes(s.thermal), s.thermal)
    case 'battery':
      return result(
        fresh(b.stamp) &&
          valid(b.level) &&
          (b.level > l.low || (b.ac === true && b.charging === true && power143.read().direction === 'in')),
        pc(b.level) + ' · ' + (b.now || 'unknown'),
        b.stamp,
      )
    case 'power':
      if (power143.read().direction === 'unknown') return result(false, 'Awaiting confirmed flow', b.stamp)
      return result(
        fresh(b.stamp) && b.ac === true && valid(b.net) && b.net >= 0,
        w(b.input) + ' input · ' + w(b.load) + ' demand · ' + w(b.net) + ' flow',
        b.stamp,
      )
    case 'disk': {
      const reserve = l.diskGB ? 2 * l.diskGB * 1e9 : Math.max(5e9, Math.min(50e9, 0.1 * total), 0.05 * total)
      return result(
        valid(free) && free >= reserve,
        spaceGB(free) + ' free · ' + spaceGB(reserve) + ' reserve',
      )
    }
    case 'wifi':
      return result(
        fresh(r.stamp, 50) && valid(r.wifi?.signal) && r.wifi.signal > l.wifi,
        (r.wifi?.signal ?? '—') + ' dBm · ' + (r.route || 'unknown route'),
        r.stamp,
      )
    case 'route':
      return result(
        fresh(n.ts, 60) && !!n.interface && !!n.gateway,
        [n.interface || 'No interface', n.gateway || 'No gateway'].join(' · '),
        n.ts,
      )
    case 'wait':
      return result(
        valid(s.wait) &&
          s.wait < l.wait &&
          s.clients?.some((v) => v.name === 'Hermes' && v.state === 'Receiving'),
        (s.wait ?? '—') + ' s waiting · ' + inferenceDisplay(s).status,
      )
    case 'runtime': {
      const state = s.life?.state,
        quiet = s.life?.quiet
      if (s.processScanValid === false || !Array.isArray(s.clients) || !state || state === 'Unknown')
        return result(false, 'Runtime telemetry unavailable', null)
      const workers = (s.jobs || []).filter((r) => r[0] === 'Qwen · Local')
      if (
        !Array.isArray(s.jobs) ||
        (state === 'Stopped' ? workers.length : !workers.length) ||
        workers.some((r) => !s.control?.ids?.[r[1]])
      )
        return result(false, 'Runtime identity unavailable', null)
      const idle = state === 'Idle candidate'
      if (idle && (!valid(quiet) || quiet < 120 || s.clients.length))
        return result(false, 'Idle evidence incomplete', null)
      const reading =
        state + (idle ? ' · ' + Math.floor(quiet) + ' s quiet' : '') + ' · ' + s.clients.length + ' clients'
      return result(state === 'Progress' || (state === 'Stopped' && !s.clients.length), reading)
    }
    case 'scheduler':
      return result(
        s.control?.errors?.length === 0,
        (s.control.errors || []).join(' · ') || 'No reported controller errors',
      )
    case 'continuity':
      return result(s.continuity.stage === 'Ready' && s.continuity.block === false, s.continuity.stage)
    case 'integrity': {
      const a = s.sentinel86,
        r = catalog85()
      const count =
        Number.isSafeInteger(a?.issues) && a.issues >= 0 ? a.issues + ' findings' : 'Count unavailable'
      const line =
        count + ' · ' + (r?.status || a?.state || 'Unavailable') + (r ? ' · cycle ' + r.completed : '')
      const confirmed =
        Number.isSafeInteger(r?.noticeClean) && r.noticeClean > 0 && r.noticeClean <= Math.min(2, r.completed)
      return result(
        !!r &&
          (confirmed || (r.clean > 0 && a.pending === 0)) &&
          fresh(r.at, 300) &&
          fresh(a.ts, 300) &&
          !a.error &&
          !a.initialReview &&
          a.issues === 0 &&
          Array.isArray(a.off) &&
          !a.off.length,
        line,
        r?.completed,
      )
    }
    case 'mirror':
      return result(
        fresh(m?.ts, 120) &&
          m.issues === 0 &&
          !m.stopped &&
          !m.mismatch &&
          !/No progress|Invalid report|Report stale/.test(m.phase),
        (m?.state || 'Unknown') + ' · ' + (m?.issues ?? '—') + ' issues',
        m?.ts,
      )
    case 'queue':
      return result(
        j?.state === 'Done' && j.skip === 0 && (j.kind !== 'SHA-256' || !!j.digest),
        j ? j.kind + ' · ' + j.id + ' · ' + j.state : 'Job report unavailable',
      )
    default:
      return result(false, 'No independent check available')
  }
}
// A completed observation and a cleared finding are independent outcomes.
function finishCheck85(c, message) {
  clearTimeout(c.check85.timer)
  c.check85 = null
  c.request = null
  c.outcome85 = message
}
function beginCheck85(c) {
  const seconds = { battery: 210, power: 210, wifi: 105, route: 125, mirror: 245 }[c.x.key] || 15
  const check = (c.check85 = { start: s.ts, last: s.ts, n: 0, seconds })
  c.outcome85 = null
  c.request = null
  check.timer = setTimeout(() => {
    if (cases85.get(c.x.key) !== c || c.check85 !== check) return
    finishCheck85(c, 'Check timed out · waiting for fresh evidence')
    tick85()
    if ($('inbox84').open) drawInbox84()
  }, seconds * 1000)
}
function runtimeSource85() {
  const workers = (s.jobs || []).filter((r) => r[0] === 'Qwen · Local')
  return (
    s.life.state +
    ' ' +
    workers
      .map((r) => r[1] + '@' + s.control?.ids?.[r[1]])
      .sort()
      .join(',')
  )
}
function observeCheck85(c, p, active) {
  const check = c.check85
  if (!check) return
  if (s.ts < check.start || s.ts - check.start >= check.seconds)
    return finishCheck85(c, 'Check timed out · waiting for fresh evidence')
  if (!Number.isFinite(p.at) || p.at > s.ts) {
    check.n = 0
    return
  }
  if (p.at <= check.last) return
  check.last = p.at
  const state = active ? 'Still active' : p.ok ? 'Clear reading' : 'Resolution unconfirmed'
  const source = c.x.key === 'runtime' ? runtimeSource85() : ''
  const key = state + source
  check.n = check.key === key ? check.n + 1 : 1
  check.key = key
  if (check.n === 2) finishCheck85(c, 'Checked · 2 of 2 · ' + state + ' · ' + stamp(p.at) + ' · ' + p.reading)
}
function tick85() {
  if (current85()) {
    for (const x of notices84) {
      let c = cases85.get(x.key)
      if (!c || c.verified) {
        c = { x, at: s.ts, start: proof85(x).reading }
        cases85.set(x.key, c)
      }
      c.x = x
      c.last = s.ts
      c.n = 0
      c.checked = proof85(x).at
      c.floor = c.checked
      c.verified = null
    }
    for (const [k, c] of cases85) {
      if (c.verified) continue
      if (k === 'integrity' && c.pending85) {
        if (catalog85()?.requested > c.pending85.id) {
          c.request = 'Catalog recheck accepted. No full rehash requested.'
          c.pending85 = null
        } else if (
          Date.now() - c.pending85.wall >= 15000 ||
          s.ts - c.pending85.ts >= 15 ||
          s.ts < c.pending85.ts
        ) {
          c.request = 'Recheck receipt unavailable. Monitoring independent catalog cycles.'
          c.pending85 = null
        } else continue
      }
      const active = prior84.has(k)
      if (active && !c.check85) continue
      const p = proof85(c.x)
      observeCheck85(c, p, active)
      if (active) continue
      if (k === 'integrity') {
        if (!p.ok || !Number.isSafeInteger(c.checked) || p.at < c.checked) {
          c.n = 0
          c.floor = c.checked = p.at
          continue
        }
      }
      if (!p.ok || !Number.isFinite(p.at)) {
        c.n = 0
        continue
      }
      if (!(p.at > (c.checked ?? c.at))) continue
      if (k === 'runtime') {
        const source = runtimeSource85()
        if (source !== c.source85 || p.at - c.checked > 15) c.n = 0
        c.source85 = source
      }
      if (k === 'route' && c.reading !== p.reading) c.n = 0
      c.checked = p.at
      c.reading = p.reading
      c.n =
        k === 'integrity'
          ? Math.min(Math.max(catalog85().clean, catalog85().noticeClean || 0), p.at - c.floor)
          : c.n + 1
      if (c.n >= 2) {
        if (c.check85) finishCheck85(c, null)
        c.verified = s.ts
        c.confirm = null
        c.request = null
        for (const [scope, key] of selected85) if (key === k) selected85.delete(scope)
        const past = clear84.find((row) => row.key === k && row.at >= c.at)
        if (past) past.verified = s.ts
      }
    }
    for (const [key, c] of cases85)
      if (!prior84.has(key) && cases85.size > 50 && ![...selected85.values()].includes(key))
        cases85.delete(key)
  }
  if (!compact) {
    let el = $('issues85-' + tab)
    if (!el) {
      el = document.createElement('div')
      el.className = 'issues85'
      el.id = 'issues85-' + tab
      $(tab).firstElementChild.after(el)
      el.addEventListener('click', click85)
    }
    renderIssues85(
      el,
      notices84.filter((x) => tab === 'signals' || x.page === tab),
      tab,
    )
    if (jump85 && jump85.page === tab) focusArea85(jump85, false)
  }
}
