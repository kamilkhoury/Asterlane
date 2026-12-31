const cap84 = (x) => Math.max(0, Math.min(100, x))
function dial84(percent, label, tone) {
  const v = Number.isFinite(percent) ? cap84(percent) : null
  return (
    '<svg class="dial84" viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="40" fill="none" stroke="#dadcd3" stroke-width="9"/>' +
    (v == null || v === 0
      ? ''
      : '<circle cx="50" cy="50" r="40" pathLength="100" stroke-dasharray="' +
        v +
        ' 100" transform="rotate(-90 50 50)" fill="none" stroke="' +
        tone +
        '" stroke-width="9"/>') +
    '<text x="50" y="52" text-anchor="middle">' +
    (v == null ? '—' : Math.round(v) + '%') +
    '</text><text x="50" y="65" text-anchor="middle" font-size="11">' +
    esc(label) +
    '</text></svg>'
  )
}
function traffic84() {
  const keys = ['lanRx', 'lanTx', 'wifiRx', 'wifiTx']
  const bins = keys.map(() => Array(90).fill(null))
  const times = keys.map(() => Array(90).fill(null))
  for (const [t, x] of buffer)
    if (t > s.ts - 300 && t <= s.ts) {
      const j = Math.max(0, 89 - Math.floor((s.ts - t) * 0.3))
      keys.forEach((k, i) => {
        if (Number.isFinite(x[k]) && x[k] >= 0 && (bins[i][j] == null || x[k] >= bins[i][j])) {
          bins[i][j] = x[k]
          times[i][j] = t
        }
      })
    }
  const peak = Math.max(1, ...bins.flat())
  const trace = (i, id, h) => profile84(bins[i], peak, id, 32, h, 360, keys[i], times[i])
  return ['Ethernet', 'Wi-Fi']
    .map(
      (label, i) =>
        '<button class="duo84" onclick="band52=\'' +
        (i ? 'wifi' : 'lan') +
        "';probe=4;go('overview');$('instrument').scrollIntoView({block:'start'})\">" +
        named84(label + '  ↗', '↓ ' + rate52(s[keys[2 * i]]), '↑ ' + rate52(s[keys[2 * i + 1]])) +
        '<svg viewBox="0 0 360 64" preserveAspectRatio="none"><path d="M0 32H360" stroke="#9fa9a5"/>' +
        trace(i * 2, 'net' + i, 29) +
        trace(i * 2 + 1, 'up' + i, -29) +
        '</svg></button>',
    )
    .join('')
}
function design84() {
  if (!s) return
  if (compact) {
    mini84()
    return
  }
  const c = s.continuity,
    ctrl = s.control
  if (tab === 'network')
    mount84(
      'duplex84',
      '<div class="caption84">Physical interfaces　 /　 5 min peaks　 ·　 shared scale</div>' + traffic84(),
    )
  if (tab === 'continuity') {
    const ram = memoryCapacity112(s)
    const {total, used, head, reserve, balance, margin, percent, boundary} = ram
    const signal = memorySignal114(ram, s.pressure, current85())
    const measured = used != null
    const marker = measured && boundary != null
      ? '<b style="left:' + boundary + '%"></b>'
      : ''
    const parts = [
      ['In use', used],
      ['Remaining', head],
      ['Reserve target', reserve],
      [margin, balance == null ? null : Math.abs(balance)],
    ]
    mount84(
      'capacity84',
      '<div class="caption84">Memory allocation · ' +
        (total == null ? 'Installed RAM unknown' : esc(gb(total)) + ' installed') +
        (measured ? ' · ' + num(percent, 2, '% used') : ' · Usage unavailable') +
        (total && reserve > total ? ' · Reserve exceeds capacity' : '') + ' · ' + signal.reason +
        '</div>' +
        (measured
          ? '<div class="allocation84" aria-hidden="true"><i style="background:' + signal.tone + ';width:' + percent + '%"></i>' + marker + '</div>'
          : '') +
        '<div class="split84">' +
        parts.map(([label, value]) => named84(label, memoryAmount112(value))).join('') +
        "<button onclick=\"$('budgets').scrollIntoView({block:'center'})\">Plan capacity ↓</button></div>",
    )
  }
  if (tab === 'system') {
    const cores = s.coresLive || []
    mount84(
      'silicon84',
      named84('Processor', s.chip || 'Unknown', s.cores + ' logical cores · ' + (s.thermal || 'Unknown')) +
        '<button onclick="choose80(0);$(\'machine80\').scrollIntoView({block:\'center\'})" aria-label="Open hardware topology">' +
        cores
          .map((v, i) => {
            const signal = signal115('core' + (i + 1), v)
            const label = 'Logical CPU ' + (i + 1) + ' · ' + pc(v) + ' · ' + signal.label
            return '<span title="' + esc(label) + '"><b>' + pc(v) +
              '</b><i style="--usage:' + cap84(v || 0) + '%;--col:' + signal.tone + '"></i>' + (i + 1) + '</span>'
          })
          .join('') +
        '</button>',
    )
  }
  if (tab === 'signals') {
    const t = s.diagnosis.limits
    mount84(
      'limits84',
      [
        ['CPU', s.cpu, t.cpu, '%', 100, 'cpu'],
        [
          'Battery',
          powerStatus() ? null : s.power.level,
          t.low,
          '%',
          100,
          'low',
        ],
        ['Reply delay', s.wait, t.wait, ' s', Math.max(60, t.wait * 1.3), 'wait'],
        [
          'AC deficit',
          power143.read().direction !== 'unknown' && s.power.ac && Number.isFinite(s.power.net) ? Math.max(0, -s.power.net) : null,
          t.drain,
          ' W',
          Math.max(20, t.drain * 1.3),
          'drain',
        ],
      ]
        .map(([label, v, limit, u, max, id]) => {
          const valid = current85() && [v, limit, max].every(Number.isFinite) && max > 0
          const active = valid && (id === 'low' ? v <= limit : v >= limit)
          const signal = id === 'cpu' || id === 'low' ? signal115(id === 'cpu' ? 'cpu' : 'level', v) : null
          const tone = !valid ? 'var(--note102)' : signal?.tone || (active ? 'var(--warm101)' : 'var(--info102)')
          return (
            '<button onclick="$(\'limit' +
            id +
            '\').focus()" title="Edit ' +
            esc(label) +
            ' threshold · ' + esc(valid ? signal?.label || (active ? 'Limit reached' : 'Below limit') : 'Unavailable') + '">' +
            named84(label, Number.isFinite(v) ? Math.round(v) + u : '—') +
            '<div class="track84"><i style="width:' +
            (valid ? cap84((v * 100) / max) : 0) +
            '%;background:' +
            tone + '"></i>' +
            (Number.isFinite(limit) && max > 0 ? '<b style="left:' + cap84((limit * 100) / max) + '%"></b>' : '') +
            '</div><small>' +
            (id === 'low' ? 'Low' : 'Limit') +
            ' · ' +
            (Number.isFinite(limit) ? limit : '—') +
            u +
            '</small></button>'
          )
        })
        .join(''),
    )
  }
  if (tab === 'queue') {
    const totals = { All: s.queue.length, Pending: 0, Done: 0, Error: 0, Canceled: 0 }
    for (const j of s.queue) totals[['Done', 'Canceled', 'Error'].includes(j.state) ? j.state : 'Pending']++
    mount84(
      'queue84',
      Object.entries(totals)
        .map(
          ([k, n]) =>
            '<button aria-pressed="' +
            ($('state42').value === k) +
            "\" onclick=\"$('state42').value='" +
            k +
            '\';paint()">' +
            named84(k, n) +
            '</button>',
        )
        .join(''),
    )
  }
  if (tab === 'jobs') {
    const top = order(aggregate(frozen || s.jobs), 4)
      .filter((r) => r[4] > 0)
      .slice(0, 5)
    const sum = top.reduce((v, r) => v + r[4], 0)
    mount84(
      'mix84',
      '<div class="caption84">' +
        (frozen ? 'Frozen' : 'Live') +
        ' CPU · Bar shows share of top five · 100% per core</div><div class="mixline84">' +
        top.map((r, i) => '<i style="flex:' + r[4] / sum + ';background:var(--mix' + i + ')"></i>').join('') +
        '</div><div class="split84">' +
        (top
          .map(
            (r, i) =>
              '<button data-label="' +
              esc(r[0]) +
              '" onclick="$(\'search\').value=this.dataset.label;paint()" title="Filter by ' +
              esc(r[0]) +
              '" style="--job:var(--mix' +
              i +
              ')">' +
              named84(r[0], num(r[4], 1, '%')) +
              '</button>',
          )
          .join('') || ((frozen || s.jobs).some((r) => Number.isFinite(r[4])) ? 'No CPU activity' : 'CPU readings unavailable')) +
        "<button onclick=\"$('search').value='';paint()\">Clear filter</button></div>",
    )
  }
  if (tab === 'priorities') {
    const valid = live13(s.ts, Date.now()/1000) && s.processScanValid === true
    const counts = [
      valid && ctrl.enabled && !ctrl.errors.includes('offline') ?
        (ctrl.decisions ? priorityCount(ctrl.decisions.candidates) ?? '—' : ctrl.ranks.length) : '—',
      confirmedReductions(ctrl) ?? '—',
      valid ? ctrl.pins.length : '—',
    ]
    $('decision').insertAdjacentHTML(
      'afterbegin',
      '<div id="policy84">' +
        ['All candidates', 'Lowered', 'Protected']
          .map(
            (n, i) =>
              '<button aria-pressed="' +
              ($('candidate42').selectedIndex === i) +
              '" onclick="$(\'candidate42\').selectedIndex=' +
              i +
              ';paint()">' +
              named84(n, counts[i]) +
              '</button>',
          )
          .join('') +
        '</div>',
    )
  }
  if (tab === 'storage') {
  }
  if (tab === 'inference') {
    const output = inferenceDisplay(s)
    const latest = s.speed.latest
    const name = latest?.model || s.ai?.model
    const stats = name && s.speed.records?.[name]?.decode
    const rows = [
      ['Average', stats?.avg],
      ['Median', stats?.median],
      ['95th percentile', stats?.p95],
      ['Peak', stats?.peak?.[0]],
    ].filter(([, v]) => Number.isFinite(v) && v >= 0)
    const max = Math.max(1, ...rows.map(([, v]) => v))
    const runtime = output.status === 'Generating' && latest?.model ? latest.model : 'Load unconfirmed'
    const broker = live13(s.ts, Date.now() / 1000) && s.broker?.online ? s.broker : null
    const times = ['interactive', 'background'].map((lane) => {
      const r = broker?.stats?.[lane]
      if (!r?.count) return ''
      const seconds = t => Number.isFinite(t) && t >= 0 ? num(t, 2, ' s') : 'Unknown'
      return detail(lane + ' · ' + r.count + ' requests',
        'Wait ' + seconds(r.wait) + ' · First content ' + seconds(r.first))
    }).join('')
    mount84(
      'decode84',
      '<button onclick="lens(\'liveRate\')">' +
        named84('Live output ↗', speed(output.rate), output.status) +
        '</button><div>' + detail('Configured', s.ai?.model || 'Unknown') +
        detail('Current model', runtime) +
        detail('Client connections', live13(s.ts, Date.now() / 1000) ? s.clients?.length ?? 'Unavailable' : 'Stale') +
        (times ? '<div class="caption84">Mean times · first content includes queue wait</div>' + times :
          note53(broker ? 'No broker timings yet' : 'Queue and first content timings unavailable')) +
        '<div class="caption84">' + esc(name || 'No recorded model') +
        ' · Decode · tokens/s · retained history</div>' +
        (rows.length && stats.count > 0 ?
          rows.map(([n, v]) => '<div class="speed84"><span>' + n +
            '</span><div class="track84"><i style="width:' + cap84(100 * v / max) +
            '%"></i></div><b>' + num(v, 2) + '</b></div>').join('') +
          note53(stats.count + ' timed runs · peak ' + (stats.peak?.[4] ? time53(stats.peak[4]) : 'time unknown'))
          : note53('No timed decode samples for this model')) + '</div>',
    )
  }
  if (tab === 'history') {
    const k = $('metric').value,
      a = series(k),
      vals = a.map((r) => r[1]),
      fmt = metrics[k][1]
    mount84(
      'record84',
      [
        ['Low', Math.min(...vals)],
        ['Sample mean', a.summary?.mean ?? vals.reduce((u, v) => u + v, 0) / vals.length],
        ['Peak', Math.max(...vals)],
        ['Latest', vals.at(-1)],
      ]
        .map(
          ([label, v], i) =>
            '<button ' +
            (a.length ? '' : 'disabled') +
            " onclick=\"$('scrub').value=" +
            (i === 3
              ? a.length - 1
              : vals.reduce((b, x, j) => (Math.abs(x - v) < Math.abs(vals[b] - v) ? j : b), 0)) +
            ';pointHistory()" title="Inspect nearest sample">' +
            named84(label, Number.isFinite(v) ? fmt(v) : '—') +
            '</button>',
        )
        .join(''),
    )
  }
}
function mini84() {
  const el = $('miniBody')
  if (miniPage) return
  for (const [i, card] of [...el.querySelectorAll('.card')].entries()) {
    const key = ['compressed', 'gpu', 'cpu', 'net'][i],
      chart = card.querySelector('.chart')
    if (!chart) continue
    const a = Array(64).fill(null), times = Array(64).fill(null)
    for (const [t, row] of buffer)
      if (t > s.ts - 300 && t <= s.ts && Number.isFinite(row[key])) {
        const bin = 63 - Math.floor(((s.ts - t) * 64) / 300)
        if (times[bin] == null || t > times[bin]) {
          times[bin] = t
          a[bin] = row[key]
        }
      }
    const lo = i === 0 || i === 3 ? Math.min(0, ...a) : 0,
      hi = i === 0 || i === 3 ? Math.max(1, ...a) : 100
    chart.setAttribute('viewBox', '0 0 200 32')
    chart.style.color = 'var(--info102)'
    chart.innerHTML = profile84(a, hi - lo, 'mini' + i, 30, 28, 200, key, times, lo)
    // Each short tick marks a measured interval, including a true zero.
    const ticks = times.map((t,j) => t==null ? '' : 'M'+((j+.5)*200/64).toFixed(1)+' 30v2').join('')
    if (ticks) chart.insertAdjacentHTML('beforeend','<path stroke="var(--action)" stroke-width="2" d="'+ticks+'"/>')
    let coverage = compactCoverage109(a) + ' · Ticks show sampled intervals'
    if (key === 'compressed') {
      const m = memoryCapacity112(s)
      const signal = memorySignal114(m, s.pressure, current85())
      card.style.setProperty('--memory114', signal.tone)
      card.style.setProperty('--used114', (m.percent ?? 0) + '%')
      card.dataset.state = signal.state
      coverage = signal.reason + ' · Compressed memory history · ' + coverage
    } else {
      const signal = key === 'net' ? power143.flowCue(power143.read()) : signal115(key, s[key])
      card.dataset.state = signal.state
      coverage = signal.label + ' · ' + coverage
    }
    card.title = coverage
    card.setAttribute('aria-label', card.innerText.trim() + ' · ' + coverage)
  }
}
function miniLead() {
  const key = ['overview', 'inference', 'network', 'system'][miniPage]
  let head, plot
  if (miniPage === 1) {
    const output = inferenceDisplay(s)
    head = named84('Model output', speed(output.rate), output.status)
    plot = Number.isFinite(output.rate) ? graph('liveRate', 'mint') : ''
  } else if (miniPage === 2) {
    head = named84('Interface traffic ↓', rate52(s.physicalRx), '↑ ' + rate52(s.physicalTx))
    plot = graph84()
  } else {
    const reading = power143.read()
    const {b,status,label,age,reserve,when} = reading
    const source = b.ac === true ? powerPaths.current()?.name || 'Plugged in' : b.ac === false ? 'On battery' : 'Source unknown'
    head = named84(status ? 'Battery' : pc(b.level) + ' · ' + source, label,
      status ? when || powerLast() : [age,reserve || b.condition].filter(Boolean).join(' · '), reading)
    const signal = signal115('level', status ? null : b.level)
    plot = dial84(status ? null : b.level, 'charge', signal.tone)
  }
  return '<button id="peek84" data-key="lead-' + key + '" onclick="go(&quot;' + key +
    '&quot;)">' + head + plot + '</button>'
}
function graph84() {
  const data = [...buffer].filter(([t]) => t >= s.ts - 300 && t <= s.ts).sort((a,b) => a[0] - b[0]),
    xAt = t => 200 - (s.ts - t) / 1.5,
    peak = Math.max(1, ...data.flatMap(([, x]) => [x.physicalRx || 0, x.physicalTx || 0]))
  return (
    '<svg viewBox="0 0 200 60" preserveAspectRatio="none" aria-label="Five minutes of received and sent traffic including LAN">' +
    ['physicalRx', 'physicalTx']
      .map(
        (k, i) => {
          const ink = paint115('physicalMini' + i, k, data.map(([t, x]) => [t, x[k]]), xAt)
          return ink.defs + '<path style="stroke:' + ink.stroke + '" d="' +
          data
            .map(([t, x]) =>
              Number.isFinite(x[k]) && x[k] > 0
                ? 'M' + xAt(t) + ' 30v' + (i ? 1 : -1) * Math.max(0.5, (29 * x[k]) / peak)
                : '',
            )
            .join('') +
          '"/>'
        },
      )
      .join('') +
    '</svg>'
  )
}
// Curves stay between adjacent observations. Break at every missing bin.
function profile84(values, max, id, base, h, width, key, times, low = 0) {
  const step = width / values.length,
    ink = h < 0 ? 'var(--info102)' : 'currentColor'
  // Use the actual sample that won each bin and its original value before scaling the plot.
  const xAt = t => (values.length - 0.5 - Math.floor((s.ts - t) * values.length / 300)) * step
  const points = times.flatMap((t, i) => t == null ? [] : [[t, values[i]]])
  const trace = paint115('profile' + id, key, points, xAt)
  let line = '',
    fill = '',
    part = '',
    last = 0,
    start = 0,
    oldY = 0
  function close() {
    if (!part) return
    part += ' H' + last.toFixed(2)
    line += part
    fill += part + ' V' + base + ' H' + start.toFixed(2) + ' Z'
    part = ''
  }
  values.forEach((v, j) => {
    if (!Number.isFinite(v)) {
      close()
      return
    }
    const x = step * (j + 0.5),
      y = +(base - (h * (v - low)) / max).toFixed(2)
    if (!part) {
      start = step * j
      part = 'M' + start.toFixed(2) + ' ' + y + ' H' + x.toFixed(2)
    } else {
      const m = (j * step).toFixed(2)
      part += ' C' + m + ' ' + oldY + ' ' + m + ' ' + y + ' ' + x.toFixed(2) + ' ' + y
    }
    last = (j + 1) * step
    oldY = y
  })
  close()
  return (
    trace.defs + '<defs><linearGradient id="tint84' +
    id +
    '" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="' +
    (base - h) +
    '" y2="' +
    base +
    '"><stop stop-color="' +
    ink +
    '" stop-opacity=".32"/><stop offset="1" stop-color="' +
    ink +
    '" stop-opacity=".025"/></linearGradient></defs><path d="' +
    fill +
    '" fill="url(#tint84' +
    id +
    ')"/><path d="' +
    line +
    '" fill="none" vector-effect="non-scaling-stroke" style="stroke:' +
    trace.stroke +
    '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
  )
}
