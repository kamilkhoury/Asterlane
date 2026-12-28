function updateReceipts43() {
  if (!receipts43.length) return
  for (const r of receipts43)
    if (r.compare && !r.after && s.ts >= r.when + 10)
      r.after = { t: s.ts, cpu: s.cpu, head: s.continuity.head, rate: s.liveRate }
  $('actionHistory').hidden = false
  $('actionLog').innerHTML = receipts43
    .map((r) => {
      const a = r.after,
        b = r.before
      return (
        '<p>' +
        stamp(r.when) +
        ' · ' +
        esc(r.text) +
        '</p>' +
        (a
          ? detail('Observed ' + stamp(b.t) + ' → ' + stamp(a.t), 'Host measurements') +
            detail('CPU', pc(b.cpu) + ' → ' + pc(a.cpu)) +
            detail('RAM headroom', gb(b.head) + ' → ' + gb(a.head)) +
            detail('Output', speed(b.rate) + ' → ' + speed(a.rate))
          : r.compare
            ? '<small>Waiting for a reading at least 10 seconds after exit…</small>'
            : '')
      )
    })
    .join('')
}
function inspect43(f, pid) {
  let t = token43(f, pid)
  if (!heldFrames && t && sticky43 && sticky43.pid === pid && sticky43.token !== t) {
    liveTarget43 = ''
    $('actionLine').textContent = 'PID reused. Select the new process explicitly before taking action.'
    return
  }
  if (!heldFrames && t) sticky43 = { pid, token: t }
  if (liveTarget43 !== t) {
    asked43 = ''
    details43 = null
  }
  liveTarget43 = t
  if (nowAllowed43(t) && (asked43 !== t || Date.now() - askedTime43 > 6500)) {
    asked43 = t
    askedTime43 = Date.now()
    send('recovery', 'inspect/' + t)
  }
  renderCommands43()
}
function showTime44(r) {
  return num(r[10], 2, ' ms/s') + ' · ' + (r[11]?.join(', ') || 'no measured work')
}
function trace43(v) {
  const f = frame42(),
    pid = v?.pid,
    r = f.jobs.find((x) => x[1] === pid),
    panel = $('tracePanel')
  $('rankStrip').hidden = mode42 !== 'process'
  const health = s.lockHealth || {},
    study = s.waitStudy,
    holder = $('diagnostic44')
  holder.replaceChildren()
  const messages = []
  if (r) messages.push('GPU time · ' + (r[10] == null ? 'Unmeasured' : showTime44(r)))
  if (health.prevented?.length)
    messages.push(
      'Asterlane cycles prevented · ' +
        health.prevented.length +
        ' · ' +
        health.prevented.at(-1)[1].join(' → '),
    )
  if (health.waiting?.length)
    messages.push('Internal waits · ' + health.waiting.map((x) => x[0] + ' ' + num(x[1], 1, ' s')).join(', '))
  if (!heldFrames && study?.token && study.token === token43(f, pid)) {
    messages.push((study.ts ? stamp(study.ts) + ' · ' : '') + study.message)
    for (const [i, x] of (study.samples || []).entries())
      messages.push(
        'Window ' +
          (i + 1) +
          ' · ' +
          x.waits +
          ' of ' +
          x.threads +
          ' threads waiting · ' +
          Object.entries(x.types)
            .map(([k, n]) => k + ' ' + n)
            .join(' / '),
      )
  }
  for (const msg of messages) {
    let p = document.createElement('p')
    p.textContent = msg
    holder.append(p)
  }
  if (!r) {
    panel.innerHTML = ''
    $('actionLine').replaceChildren()
    liveTarget43 = ''
    return
  }
  inspect43(f, pid)
  const index = new Map(f.jobs.map((x) => [x[1], x])),
    parents = [],
    desc = [],
    seen = new Set([pid])
  let cur = r
  while (index.has(cur[2]) && !seen.has(cur[2]) && parents.length < 60) {
    cur = index.get(cur[2])
    parents.unshift(cur)
    seen.add(cur[1])
  }
  const children = new Map()
  for (let j of f.jobs) {
    if (!children.has(j[2])) children.set(j[2], [])
    children.get(j[2]).push(j)
  }
  const todo = [...(children.get(pid) || [])]
  while (todo.length) {
    const item = todo.pop()
    if (seen.has(item[1])) continue
    seen.add(item[1])
    desc.push(item)
    todo.push(...(children.get(item[1]) || []))
  }
  const chain = [...parents, r],
    family = [r, ...desc]
  const pageFrames = heldFrames || tape,
    stampId = token43(f, pid)
  let history = []
  for (const sample of pageFrames) {
    if (sample.t > f.t || sample.t < f.t - 180) continue
    const x = sample.jobs.find((x) => x[1] === pid)
    if (!x || stampId !== token43(sample, pid) || x[0] !== r[0]) {
      history = []
      continue
    }
    if (history.length && sample.t - history.at(-1)[0] > 12) history = []
    history.push([sample.t, x[field43], x[8], x[9]])
  }
  const host = f.host,
    cores = s.cores || 1,
    key = dimensions43[field43][0],
    fmt = dimensions43[field43][1]
  let values = history.map((a) => a[1]).filter(Number.isFinite)
  const sum = (k, rs) =>
    rs.some((x) => Number.isFinite(x[k])) ? rs.reduce((n, x) => n + (x[k] ?? 0), 0) : null
  const measured = f.jobs.filter((x) => x[field43] != null)
  let sorted = rank43(measured),
    position = sorted.indexOf(r),
    total = sum(field43, family)
  let msg = 'No confirmed bottleneck',
    why = 'Compare nearby samples. A high process reading alone cannot establish a hang.',
    alert = false
  const own = r[field43],
    ratio = host.cpu > 0 && r[3] != null ? r[3] / cores / host.cpu : null
  if (field43 === 10 && own != null) {
    const sumGPU = sum(10, measured)
    msg =
      host.gpu >= 92 && position === 0 && own >= 30
        ? 'High GPU load · leading measured client'
        : 'GPU activity'
    why =
      showTime44(r) +
      (sumGPU > 0 ? ' · ' + pc((100 * own) / sumGPU) + ' of reported client time.' : '') +
      ' Host utilization ' +
      pc(host.gpu) +
      '. This is not a per-core utilization percentage.'
    alert = !!f.device?.limited
  } else if (field43 === 3 && own != null) {
    if (host.cpuDistress && ratio >= 0.15) {
      msg = 'CPU contention · major contributor'
      why =
        'This process used about ' +
        pc(Math.min(1, ratio) * 100) +
        ' of measured host CPU demand. Check the rest of its family.'
      alert = true
    } else if (own >= 90) {
      msg = 'Heavy CPU use'
      why =
        'Using about ' +
        num(own / 100, 1) +
        ' core equivalents. Host CPU is ' +
        pc(host.cpu) +
        '. A busy worker may still be progressing.'
    }
  } else if ((field43 === 4 || field43 === 7) && own != null) {
    if (['Elevated', 'Critical'].includes(host.pressure) && position >= 0 && position < 5 && own > 0) {
      msg = 'Memory pressure · top contributor'
      alert = true
      why =
        'Ranked in the top five for ' +
        key.toLowerCase() +
        '. Inspect memory growth and swap. Shared pages can overlap.'
    } else if (r[7] > 50e6) {
      msg = 'Rapid memory growth'
      why = 'Check whether growth persists across the trace. A short rise does not establish a leak.'
    }
  } else if (own > 50e6) {
    msg = 'Heavy process I/O'
    why =
      'Check the volume, disk totals and other jobs. Process counters can include cached or delayed writes.'
  }
  const sockets = (f.clients || []).filter((x) => x.pid === pid)
  if (sockets.some((c) => c.state === 'No reply yet' && c.seconds >= 30)) {
    msg = 'Waiting for local inference'
    why =
      'At least one socket has no observed reply for 30 seconds. This client could be waiting on a shared backend.'
    alert = true
  }
  if (r[8]?.startsWith('T')) {
    msg = 'Stopped process'
    why = 'The OS reports a stopped task. Check deliberate pauses before taking action.'
    alert = true
  }
  let first = history[0]?.[0] ?? f.t,
    scale = Math.max(...values.map(Math.abs), 1)
  let trend = history
    .map(
      ([t, y]) =>
        '<button class="' +
        (t === f.t ? 'last' : '') +
        '" title="' +
        stamp(t) +
        ' · ' +
        esc(fmt(y)) +
        '" aria-label="' +
        stamp(t) +
        ' ' +
        esc(fmt(y)) +
        '" onclick="pickSample43(' +
        t +
        ',' +
        pid +
        ')"><i style="height:' +
        (Number.isFinite(y) ? Math.max(3, (100 * Math.abs(y)) / scale) : 0) +
        '%;' +
        (y < 0 ? 'background:var(--lav)' : '') +
        '"></i></button>',
    )
    .join('')
  let html =
    '<div id="route43">' +
    chain
      .map(
        (x) =>
          '<button onclick="move43(' +
          x[1] +
          ')" title="' +
          esc(x[0]) +
          '">' +
          esc(x[0].slice(0, 23)) +
          ' #' +
          x[1] +
          '</button>',
      )
      .join(' → ') +
    '</div>'
  html +=
    '<div id="traceSummary" class="' +
    (alert ? 'warning' : '') +
    '"><strong>' +
    esc(msg) +
    '</strong>' +
    esc(why) +
    '<small>' +
    esc(host.pressure) +
    ' memory · CPU ' +
    pc(host.cpu) +
    ' · GPU ' +
    pc(host.gpu) +
    ' · swap out ' +
    rate(host.swapOut) +
    ' · ' +
    (f.clients == null
      ? 'Inference connections unavailable'
      : sockets.length
        ? sockets.length + ' local inference connections'
        : 'No observed inference connection for this PID') +
    '</small></div>'
  html +=
    '<div id="traceGrid"><div><div class="spread"><h2>' +
    key +
    ' · ' +
    esc(fmt(own)) +
    '</h2><span>' +
    (position < 0 ? 'Unmeasured' : '#' + (position + 1) + ' of ' + measured.length) +
    '</span></div><div id="samples43">' +
    trend +
    '</div><div class="spread"><small>' +
    stamp(first) +
    '</small><small>' +
    stamp(f.t) +
    '</small></div><small>Select a sample to freeze. ' +
    values.length +
    ' readings · ' +
    (values.length
      ? 'mean ' +
        fmt(values.reduce((a, b) => a + b, 0) / values.length) +
        ' · peak ' +
        fmt(Math.max(...values))
      : 'Waiting for data') +
    '</small></div>'
  html +=
    '<div>' +
    detail('Process age', r[9]) +
    detail('State', r[8]) +
    detail('Footprint', gb(r[4])) +
    detail('Reads / writes', rate(r[5]) + ' / ' + rate(r[6])) +
    detail('Memory change', rate(r[7])) +
    detail('Family ' + key.toLowerCase(), fmt(total)) +
    '</div></div>'
  html +=
    '<div id="familyLinks">' +
    (desc.length
      ? '<select aria-label="Explore descendants" onchange="move43(+this.value)"><option value="" disabled selected>' +
        desc.length +
        ' descendants</option>' +
        rank43(desc)
          .map(
            (d) =>
              '<option value="' +
              d[1] +
              '">' +
              esc(d[0]) +
              ' #' +
              d[1] +
              ' · ' +
              esc(fmt(d[field43])) +
              '</option>',
          )
          .join('') +
        '</select>'
      : '') +
    (sockets.length ? '<button onclick="mapMode(&quot;client&quot;)">Client connections</button>' : '') +
    '<button onclick="go(&quot;system&quot;)">Hardware</button><button onclick="go(&quot;priorities&quot;)">Priorities</button></div>'
  html +=
    '<small>CPU uses 100% per core. Family totals include measured descendants and can overlap. Violet bars show negative growth. ' +
    (stampId ? '' : 'Start time unavailable. PID continuity is unverified. ') +
    'GPU time measures reported client activity. Wait samples cannot prove lock ownership in another app.</small>'
  const divider80 = $('trace80') || grip80('trace80', 'Trace detail width')
  const refocus80 = document.activeElement === divider80
  panel.innerHTML = html
  if ($('traceGrid')) {
    $('traceGrid').append(divider80)
    if (refocus80) divider80.focus({ preventScroll: true })
  }
  $('route43').scrollLeft = $('route43').scrollWidth
}
function pickSample43(t, pid) {
  if (!heldFrames) {
    heldFrames = tape.slice()
    frozenMetrics = new Map(buffer)
  }
  let i = heldFrames.findIndex((x) => x.t === t)
  if (i < 0) return
  $('mapTime').max = heldFrames.length - 1
  $('mapTime').value = i
  move43(pid)
}
setInterval(() => {
  if (tab === 'map' && !compact && liveTarget43 && !nowAllowed43(liveTarget43)) renderCommands43()
}, 1500)
