function powerCause123(row, stale, active) {
  if (!row) return
  const hits = notices84.filter((f) =>
    active[f.key]?.state !== 'recovering' && ['power', 'battery', 'mismatch', 'sensor', 'recovering'].includes(f.key),
  )
  let badge = row.querySelector('.cause123')
  if (!hits.length) {
    badge?.remove()
    row.removeAttribute('aria-describedby')
    return
  }
  const b = s.power || {},
    status = powerStatus()
  const reason = (f) => {
    if (stale || active[f.key]?.state === 'unknown' || status === 'Stale') return 'Reading stale'
    if (status) return status
    if (f.key === 'power' && power143.read().direction === 'unknown') return 'Awaiting flow'
    if (f.key === 'power')
      return b.ac === true && Number.isFinite(b.net) && b.net < 0
        ? (-b.net).toFixed(1) + ' W deficit'
        : 'Check flow'
    return f.key === 'battery' ? (f.level === 'red' ? 'Charge critical' : 'Low charge') : 'Check sensor'
  }
  if (!badge) {
    badge = document.createElement('b')
    badge.className = 'cause123'
    badge.id = 'flowCause123'
    badge.innerHTML =
      '<svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M2 5h8v2a4 4 0 0 1-8 0zM4 2v3m4-3v3M6 11v3m6-5v5m-2-2 2 2 2-2"/></svg><em style="font:inherit"></em>'
    row.append(badge)
    row.setAttribute('aria-describedby', badge.id)
  }
  const text = reason(hits[0]) + (hits.length > 1 ? ' +' + (hits.length - 1) : '')
  if (badge.lastChild.textContent !== text) badge.lastChild.textContent = text
  badge.title = stale
    ? 'Waiting for a current sample'
    : hits.map((f) => [f.title, f.why, f.action].filter(Boolean).join(' · ')).join(' / ')
}
// Evaluate each current finding independently. A hidden target cannot consume another target's cue.
function needsAttention(f) {
  const episode = s.board121?.active?.[f.key]
  return current85() && f.level === 'red' && (!episode || (episode.state === 'open' && !episode.ack))
}

function board121() {
  assistance122()
  for (const el of document.querySelectorAll('#bridge121 [data-policy]')) {
    el.disabled = !policyAllowed122(el.dataset.policy)
  }
  const b = s.board121 || {},
    active = b.active || {},
    stage = s.continuity?.stage,
    stale = document.body.classList.contains('stale'),
    targets = new Map()
  const ordered = Object.entries(active).sort(
    ([, a], [, b]) => (b.level === 'red') - (a.level === 'red') || a.start - b.start,
  )
  const host =
    !stale &&
    stage === 'Emergency' &&
    (s.pressure === 'Critical' ||
      s.thermal === 'Critical' ||
      (active.battery?.level === 'red' && active.battery.state === 'open' && s.power?.net < 0) ||
      (active.disk?.level === 'red' && active.disk.state === 'open'))
  const set = (el, level, urgent = false) => {
    if (!el) return
    const prior = targets.get(el)
    const rank = { productive: 0, unknown: 1, watch: 2, critical: 3 }
    if (!prior || rank[level] >= rank[prior[0]]) targets.set(el, [level, urgent || !!prior?.[1]])
  }
  const emergency = $('emergency121')
  emergency.hidden = !host
  if (host) {
    set($('overview'), 'critical', notices84.some(needsAttention))
    emergency.textContent =
      '!  System emergency　·　' + (s.continuity.reason || []).join(' · ') + '　→ Review'
  }
  if (demo122 && (tab !== 'overview' || compact || Date.now() >= demo122.end)) stop122(false)
  const sensors = sensors115
  if (tab === 'overview' && !compact) {
    baselineView123()
    color123(sensors)
  }
  powerCause123(sensors[3], stale, active)
  const fullCPU =
    current85() &&
    past88 == null &&
    cursor83 === null &&
    Number.isFinite(s.cpu) &&
    s.cpu <= 100 &&
    pc(s.cpu) === '100%'
  if (fullCPU) {
    const level =
      state124('cpu') === 'critical' && reading124('cpu')?.contention
        ? 'critical'
        : state124('cpu') === 'warning'
          ? 'watch'
          : 'productive'
    const urgent = level === 'critical' && needsAttention({ key: 'cpu', level: 'red' })
    set(sensors[0], level, urgent)
    set($('scope'), level, urgent)
  }
  for (const f of notices84) {
    if (f.level === 'blue') continue
    const r = active[f.key],
      level = r?.state === 'unknown' ? 'unknown' : f.level === 'red' ? 'critical' : 'watch',
      urgent = needsAttention(f)
    const [el] = surface122(f.key)
    // The detailed card still reflects live status when the timeline is held.
    // The visibility observer allows only one active pulse.
    if (f.key === 'memory') {
      set($('memory'), level, urgent)
      set($('ramBalance'), level, urgent)
    }
    const inspecting = past88 != null || cursor83 !== null
    if (el !== $('bell84') && el !== $('overview') && !(inspecting && el?.closest('#sensors, #scope')))
      set(el, level, urgent)
    if (!inspecting && (f.key === 'cpu' || f.key === 'thermal')) set($('scope'), level, urgent)
    set($('issues85-' + f.page), level, urgent)
  }
  for (const el of marked121)
    if (!targets.has(el)) {
      delete el.dataset.alert121
      el.removeAttribute('data-urgent')
      marked121.delete(el)
    }
  for (const [el, [level, urgent]] of targets) {
    if (demo122?.target === el && el.dataset.demo122) stop122(false)
    el.dataset.alert121 = level
    el.toggleAttribute('data-urgent', urgent && !stale)
    marked121.add(el)
  }
  if (tab !== 'signals' || compact) {
    syncAttention109()
    return
  }
  stats121()
  const gaps = (s.quality90 || [])
    .filter((x) => ['Unavailable', 'Delayed', 'Conflict'].includes(x[2]) || s.ts - x[3] > x[4])
    .map((x) => x[0])
  $('coverage121').textContent =
    (!b.active ? 'Ledger unavailable' : ordered.length + ' tracked episodes') +
    ' · ' +
    (gaps.length ? 'Check sources · ' + gaps.join(', ') : 'No reported source gaps') +
    (stale ? ' · Last known state' : '')
  const priority = notices84.find(needsAttention) || notices84[0]
  const status = $('priorityIncident')
  status.hidden = !priority
  if (priority) {
    const label = (stale ? 'Last known' : noticeLabel109(priority)) + ' · ' + priority.title
    if (status.textContent !== label) status.textContent = label
    status.onclick = () => {
      const hit = active[priority.key]
      if (hit && $('r' + hit.id)) $('r' + hit.id).querySelector('button').focus()
      else open84()
    }
  }
  const box = $('active121'),
    keep = new Set()
  for (const [k, r] of ordered) {
    keep.add(r.id)
    let e = $('r' + r.id)
    if (!e) {
      e = document.createElement('article')
      e.id = 'r' + r.id
      e.className = 'entry121'
      e.innerHTML =
        '<div><b></b><p></p><small></small><p></p></div><button>Inspect</button><button>Acknowledge</button>'
      box.append(e)
    }
    const f = notices84.find((x) => x.key === k) || s.diagnosis?.findings?.find((x) => x.key === k),
      human = ['thermal', 'battery', 'disk'].includes(k) && r.level === 'red',
      unknown = stale || r.state === 'unknown',
      duration = Math.max(0, (unknown ? r.last : s.ts) - (human && r.state === 'open' ? r.at : r.start))
    e.dataset.band = unknown ? 'unknown' : r.level
    e.toggleAttribute('data-urgent', needsAttention({ key: k, level: r.level }))
    e.title = 'Incident ' + r.id
    e.querySelector('b').textContent =
      (unknown ? '? Last known' : r.state === 'recovering' ? 'Recovering' : r.level === 'red' ? '! Critical' : r.level === 'violet' ? 'Related' : 'Watch') + ' · ' + (f?.title || r.kind)
    e.querySelector('p').textContent = unknown
      ? 'Confirm fresh evidence before acting.'
      : r.state === 'recovering'
        ? 'Checking recovery against a second observation.'
        : (f?.why || '') + ' ' + (f?.action || 'Review source readings.')
    e.querySelector('small').textContent =
      (unknown ? 'Last confirmed' : human && r.state === 'open' ? 'Action needed' : 'Episode') +
      ' · ' +
      Math.floor(duration / 60) +
      'm ' +
      Math.floor(duration % 60) +
      's · ' + (r.ack ? 'Acknowledged' : r.state)
    const advice = b.advice?.[r.id]
    e.querySelectorAll('p')[1].textContent =
      advice && !unknown && r.state === 'open'
        ? 'Local model · ' + (advice.advice || advice.reason)
        : b.direct && r.level === 'red'
          ? 'Advice deferred until power, workload and memory permit.'
          : ''
    const [inspect, ack] = e.querySelectorAll('button')
    inspect.onclick = () => {
      if (f) {
        go(f.page, f.key)
        focusArea85(f)
      } else open84()
    }
    ack.disabled = !!s.portable || r.ack || unknown || r.state !== 'open'
    ack.textContent = r.ack ? 'Acknowledged' : 'Acknowledge'
    ack.onclick = () => send('ack121', r.id)
  }
  for (const e of [...box.children]) if (!keep.has(e.id.slice(1))) e.remove()
  // Keep a focused or hovered row stationary while the leading summary updates.
  if (!box.contains(document.activeElement) && !box.matches(':hover')) {
    ordered.forEach(([, episode], i) => {
      const row = $('r' + episode.id)
      if (row && box.children[i] !== row) box.insertBefore(row, box.children[i] || null)
    })
  }
  $('history121').innerHTML = (b.events || [])
    .slice()
    .reverse()
    .map(
      (e) =>
        '<p>' +
        esc(stamp(e.at) + ' · ' + e.kind + ' · ' + e.state + ' · ' + e.level + ' · ' + e.id.slice(0, 8)) +
        '</p>',
    )
    .join('')
  syncAttention109()
  const holdSummary = holdSummary122(b, stale)
  $('agentState121').textContent = (b.mode || 'Unavailable') + (holdSummary ? ' · ' + holdSummary : '')
  $('modelState121').textContent = b.status || 'Waiting for local status'
  if (typeof permissions121 === 'function') permissions121(s)
}
