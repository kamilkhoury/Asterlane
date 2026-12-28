const limit101 = (cpu = true) =>
  cpu &&
  Number.isFinite(s?.diagnosis?.limits?.cpu) &&
  s.diagnosis.limits.cpu >= 60 &&
  s.diagnosis.limits.cpu <= 99
    ? s.diagnosis.limits.cpu
    : 90
function peak101() {
  if (!visibleSamples.length) return
  hoverAt = visibleSamples.reduce((a, b) => (a[1] >= b[1] ? a : b))[0]
  point84?.()
}
function seedSensors(sensors) {
  const p = s.power,
    stale = powerStatus()
  const vals = [
    pc(s.cpu),
    pc(s.gpu),
    spaceGB(s.local[1], 1),
    stale || pc(p.level),
    '↓ ' + rate52(s.physicalRx),
  ]
  const desc = [
    s.cores + ' logical cores',
    s.gpuMem == null ? 'Shared memory' : gb(s.gpuMem) + ' shared',
    pc((100 * s.local[1]) / s.local[0]) + ' available',
    stale ? powerLast() : p.arrow
      ? p.arrow + ' ' + p.now
      : p.ac
        ? 'External power'
        : p.ac === false
          ? 'On battery'
          : 'Power source unknown',
    '↑ ' + rate52(s.physicalTx),
  ]
  for (let i of [0, 1, 2, 4]) {
    const first = activity61(i)[0]
    if (first) desc[i] = (i === 4 ? desc[i] + ' · ' : '') + first.name + (i === 0 ? ' ' + first.text : '')
  }
  sensors.forEach((el, i) => {
    if (el.querySelector('.wave83')) return
    el.children[1].textContent = vals[i]
    el.children[2].textContent = desc[i]
    el.title = i === 4 ? 'Ethernet + Wi-Fi · ↓ ' + rate52(s.physicalRx) + '  ↑ ' + rate52(s.physicalTx) : desc[i]
  })
}
function scope() {
  const network = probe === 4,
    key = network ? band52 + 'Rx' : probes[probe][0],
    color = probes[probe][3],
    title = network
      ? { physical: 'Network', lan: 'Ethernet', wifi: 'Wi-Fi' }[band52] + ' · ↓ In'
      : probes[probe][4]
  panel52()
  bands70(network)
  const sensors = sensors115.slice(0,5)
  sensors.forEach((el, i) => el.setAttribute('aria-pressed', i === probe))
  // The history panel owns these labels once the interactive graphs are mounted.
  if (sensors.some((el) => !el.querySelector('.wave83'))) seedSensors(sensors)
  $('scope').style.setProperty('--ink', color)
  $('chartName').textContent = title
  if (network)
    $('chartName').innerHTML =
      title.split(' · ')[0] +
      ' <span style="color:var(--note102)">↓ In ━</span> <span style="color:var(--note102)">↑ Out ┄</span>'
  const other = network ? [band52 + 'Tx', '↑ Out', null, '#f3ba71'] : probes[probe === 0 ? 1 : 0],
    both = network || (compare && probe < 2 && s.gpu != null)
  $('compare').hidden = probe >= 2 || s.gpu == null
  $('compare').textContent = (both ? '✓ ' : '+ ') + other[1]
  $('compare').setAttribute('aria-pressed', both)
  $('scope').style.setProperty('--other', other[3])
  for (const b of $('scales').children) {
    b.setAttribute('aria-pressed', +b.value === windowSpan)
    b.hidden = !!s.portable && +b.value > 300
  }
  if (s.portable && windowSpan > 300) {
    windowSpan = 300
    $('scales').firstElementChild.setAttribute('aria-pressed', 'true')
  }
  const inWindow = t => t >= s.ts - windowSpan && t <= s.ts
  const rows = new Map([...buffer].filter(([t]) => inWindow(t)))
  // Restore real samples between sparse dashboard updates, never derived values.
  if (['cpu', 'gpu', 'level', 'physicalRx'].includes(key))
    for (const [t, [cpu, gpu, , , level, physicalRx, physicalTx]] of history88)
      if (inWindow(t) && !rows.has(t)) rows.set(t, {cpu, gpu, level, physicalRx, physicalTx})
  const points = [...rows].sort((a, b) => a[0] - b[0])
  const samples = points.filter(([, v]) => Number.isFinite(v[key])).map(([t, v]) => [t, v[key]])
  visibleSamples = samples
  const loadChart = key === 'cpu' || key === 'gpu',
    ref = reading124(key)
  const live = signal115(key, samples.at(-1)?.[1], samples.at(-1)?.[0])
  if (loadChart) {
    const labels = $('heat101').querySelectorAll('span')
    ;[
      'Live · ' + state124(key),
      'Watch ' + format124(ref?.watch, '%'),
      'High ' + format124(ref?.high, '%'),
    ].forEach((v, i) => (labels[i].lastChild.nodeValue = v))
    labels[0].firstChild.style.background = live.tone
  }
  $('heat101').hidden = !loadChart || !samples.length
  $('peak101').disabled = !samples.length
  const W = $('plot').clientWidth,
    H = 155,
    L = network ? 74 : key === 'ssd' ? 62 : 32,
    R = W - 5,
    B = 128
  if (!W) return
  let svg = '',
    valsY = samples.map((a) => a[1]),
    max = Math.max(...valsY),
    min = Math.min(...valsY)
  const fmt = network ? rate52 : metrics[key][1],
    ink = color
  const up = network ? points.map((a) => a[1][other[0]]).filter((v) => v != null) : [],
    ceiling = network ? Math.max(1, max, ...up) : 100
  if (!samples.length) {
    point84 = null
    stops84 = []
    $('trace').innerHTML = ''
    $('readout').textContent = network
      ? 'No measured traffic samples for this selection. Check adapter status.'
      : 'No readings available for this interval'
    return
  }
  const x = (t) => R - ((R - L) * (s.ts - t)) / windowSpan,
    y = (v) =>
      B -
      120 * (network ? v / ceiling : key === 'ssd' ? (max === min ? 0.5 : (v - min) / (max - min)) : v / 100)
  const line = (x1, y1, x2, y2, c, d = '') =>
    '<line x1="' + x1 + '" y1="' + y1 + '" x2="' + x2 + '" y2="' + y2 + '" stroke="' + c + '" ' + d + '/>'
  const label = (x, y, v, a) =>
    '<text x="' + x + '" y="' + y + '" class="axis" text-anchor="' + a + '">' + v + '</text>'
  for (let i = 0; i < 5; i++) {
    let v = 8 + i * 30
    svg +=
      line(L, v, R, v, 'var(--grid101)', 'stroke-dasharray="2 3"') +
      label(
        L - 7,
        v + 3,
        network
          ? i % 2
            ? ''
            : fmt((ceiling * (4 - i)) / 4)
          : key === 'ssd'
            ? i === 0 && max !== min
              ? '+' + bytes(max - min)
              : i === 4
                ? 'Base'
                : ''
            : 100 - 25 * i,
        'end',
      )
  }
  for (let j = 0; j <= 4; j++) {
    let xx = L + ((R - L) * j) / 4
    svg +=
      line(xx, 8, xx, B, 'var(--grid101)') +
      label(
        xx,
        148,
        j === 4 ? 'Now' : '−' + (windowSpan * (4 - j)) / 240 + 'm',
        j === 0 ? 'start' : j === 4 ? 'end' : 'middle',
      )
  }
  const primary = paint115('loadGradient101',key,samples,x)
  svg += primary.defs
  if (loadChart) {
    for (const n of [ref?.watch, ref?.high].filter(Number.isFinite))
      svg += line(L, y(n), R, y(n), 'var(--note102)', 'stroke-dasharray="4 5" opacity=".42"')
  }
  function segments(field) {
    const result = []
    let current = null
    for (const [t, row] of points) {
      if (!Number.isFinite(row[field])) {
        current = null
        continue
      }
      if (!current || traceGap85(current.at(-1)[0], t)) {
        current = []
        result.push(current)
      }
      current.push([t, row[field]])
    }
    return result
  }
  const groups = segments(key)
  const breaks = groups.slice(1).map((group, i) => [groups[i].at(-1)[0], group[0][0]])
  if (samples.at(-1)[0] < points.at(-1)[0]) breaks.push([samples.at(-1)[0], points.at(-1)[0]])
  if (samples[0][0] > points[0][0]) breaks.unshift([points[0][0], samples[0][0]])
  stops84 = samples.map(([t]) => t).concat(breaks.map(([a, b]) => (a + b) / 2)).sort((a, b) => a - b)
  for (const [start, end] of breaks) {
    const left = x(start), width = x(end) - left
    svg += '<rect x="' + left + '" y="8" width="' + width +
      '" height="120" fill="var(--note102)" opacity=".09"/>'
    if (width > 102)
      svg += label(left + width / 2, 70, 'No readings', 'middle')
  }
  const path = group => group.map(([t, v], i) => (i ? 'L' : 'M') + x(t) + ' ' + y(v)).join('')
  svg +=
    '<defs><linearGradient id="glow" x2="0" y2="1"><stop stop-color="' +
    ink +
    '" stop-opacity=".22"/><stop offset="1" stop-color="' +
    ink +
    '" stop-opacity=".01"/></linearGradient></defs>'
  for (let g of groups) {
    if (g.length === 1) {
      svg += '<circle cx="' + x(g[0][0]) + '" cy="' + y(g[0][1]) + '" r="1.5" fill="' + primary.stroke + '"/>'
      continue
    }
    const d = path(g)
    svg +=
      '<path d="' +
      d +
      ' V128 H' +
      x(g[0][0]) +
      ' Z" fill="url(#glow)"/><path d="' +
      d +
      '" fill="none" stroke="' +
      primary.stroke +
      '" stroke-width="2" stroke-linejoin="round"/>'
  }
  if (both) {
    const line2 = segments(other[0]).map(path).join('')
    const secondary = paint115('compare101',other[0],segments(other[0]).flat(),x)
    svg += secondary.defs
    svg +=
      '<path stroke-dasharray="5 3" d="' +
      line2 +
      '" stroke="' +
      secondary.stroke +
      '" stroke-width="1.5" stroke-linejoin="round" fill="none"/>'
  }
  const mean84 = valsY.reduce((a, b) => a + b, 0) / valsY.length,
    upMean84 = up.reduce((a, b) => a + b, 0) / up.length
  $('trace').setAttribute('viewBox', '0 0 ' + W + ' ' + H)
  const tip = samples.at(-1)
  const latest = tip[0] === points.at(-1)[0] && s.ts - tip[0] < 15
  if (latest && Math.abs(Date.now() / 1000 - s.ts) < 18) {
    svg +=
      '<circle class="latestPoint" cx="' +
      x(tip[0]) +
      '" cy="' +
      y(tip[1]) +
      '" r="4" fill="' +
      live.tone +
      '"/>'
  }
  $('trace').innerHTML =
    svg +
    '<g id="probe84" pointer-events="none" fill="' +
    ink +
    '"><line y1="4" y2="128" stroke="' +
    ink +
    '" stroke-dasharray="3 3"/><circle r="6" opacity=".2"/><circle r="3"/></g>'
  const g = $('probe84')
  $('plot').setAttribute('aria-describedby', 'readout')
  point84 = () => {
    if (!g.isConnected) return
    const gap = hoverAt == null ? null : breaks.find(([a, b]) =>
      hoverAt >= a && hoverAt <= b && !Number.isFinite(rows.get(hoverAt)?.[key]))
    g.style.visibility = gap ? 'hidden' : 'visible'
    if (gap) {
      g.firstElementChild.style.visibility = 'hidden'
      $('readout').textContent = (traceGap85(...gap) ? 'Sampling gap' : 'Reading unavailable') +
        ' · ' + gapLabel85(...gap)
      return
    }
    const pt = nearest84(samples, hoverAt)
    if (!pt) {
      g.style.visibility = 'hidden'
      g.firstElementChild.style.visibility = 'hidden'
      $('readout').textContent = 'No sample · ' + stamp(hoverAt)
      return
    }
    const cue = signal115(key,pt[1],pt[0])
    g.setAttribute('fill', cue.tone)
    g.setAttribute('transform', 'translate(' + x(pt[0]) + ' 0)')
    g.firstElementChild.style.visibility = hoverAt == null ? 'hidden' : 'visible'
    for (const circle of g.querySelectorAll('circle')) circle.setAttribute('cy', y(pt[1]))
    $('readout').innerHTML =
      '<b>' +
      (hoverAt == null && latest ? 'Latest' : stamp(pt[0])) +
      ' ' +
      fmt(pt[1]) +
      ' · ' + cue.label +
      '</b>' +
      (both
        ? '<span>' + other[1] + ' ' + (network ? fmt : pc)(rows.get(pt[0])?.[other[0]]) + '</span>'
        : '') +
      (network ? ' ↓ avg ' : 'Sample avg ') +
      fmt(mean84) +
      '　Max ' +
      fmt(max) +
      (network && up.length ? '　↑ avg ' + fmt(upMean84) + '　Max ' + fmt(Math.max(...up)) : '') +
      (key === 'ssd' ? '　Base ' + fmt(min) : '') +
      (breaks.length ? ' · ' + breaks.length + (breaks.length === 1 ? ' gap' : ' gaps') : '')
  }
  point84()
}
let point84 = null, stops84 = []
function nearest84(rows, t) {
  if (t == null) return rows.at(-1)
  // Never project a known reading into unobserved time.
  if (!Number.isFinite(t) || !rows.length || t < rows[0][0] || t > rows.at(-1)[0]) return
  let l = 0,
    r = rows.length
  while (l < r) {
    const m = (l + r) >> 1
    if (rows[m][0] < t) l = m + 1
    else r = m
  }
  return !l ? rows[0] : l === rows.length || t - rows[l - 1][0] < rows[l][0] - t ? rows[l - 1] : rows[l]
}
function track84(el, update) {
  let frame = 0,
    clientX
  el.addEventListener('pointermove', (e) => {
    clientX = e.clientX
    if (!frame)
      frame = requestAnimationFrame(() => {
        frame = 0
        update(clientX)
      })
  })
  el.addEventListener('pointerleave', () => {
    cancelAnimationFrame(frame)
    frame = 0
    update(null)
  })
}
track84($('plot'), (x) => {
  const r = $('plot').getBoundingClientRect()
  hoverAt =
    x == null
      ? null
      : s.ts -
        windowSpan *
          Math.max(
            0,
            Math.min(
              1,
              (r.right - 5 - x) / Math.max(1, r.width - (probe === 4 ? 79 : probe === 2 ? 67 : 37)),
            ),
          )
  point84?.()
})
$('plot').onkeydown = (e) => {
  if (!visibleSamples.length) return
  if (e.key === 'Escape') hoverAt = null
  else if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
    e.preventDefault()
    const left = e.key === 'ArrowLeft'
    const selected = hoverAt ?? stops84.at(-1)
    hoverAt = left
      ? stops84.findLast(t => t < selected) ?? stops84[0]
      : stops84.find(t => t > selected) ?? stops84.at(-1)
  } else return
  point84?.()
}
new ResizeObserver(() => {
  if (s && tab === 'overview' && !compact) scope()
}).observe($('plot'))
function instrument() {
  scope()
  renderMemory112(memoryCapacity112(s))
  const { lead } = assessment()
  $('summary').innerHTML =
    icon('signals') +
    '<div><strong>' +
    esc(lead.title) +
    '</strong>' +
    esc(lead.action) +
    '</div><button onclick="go(&quot;signals&quot;)">Alerts ↗</button>'
}

const tape = []
let frozenMetrics = null,
  heldFrames = null,
  mode42 = 'process',
  focus42 = null,
  node42 = '',
  vertices = [],
  edges = []
function capture42() {
  if (tape.at(-1)?.t === s.ts) return
  const jobs = s.jobs.map((r) => [
    r[10] || r[0],
    r[1],
    r[2],
    r[12] ?? r[4],
    r[6],
    r[7],
    r[8],
    r[11],
    r[3],
    r[9],
    s.gpuJobs?.scores?.[r[1]]?.[0],
    s.gpuJobs?.scores?.[r[1]]?.[1],
  ])
  tape.push({
    t: s.ts,
    jobs,
    clients: s.clients,
    live: s.liveRate,
    ids: s.control.ids,
    device: s.gpuJobs,
    host: {
      cpu: s.cpu,
      cpuDistress: distress124('cpu'),
      band: checkedBand116(s.band),
      waitLimit: s.limits124?.wait,
      gpu: s.gpu,
      pressure: s.pressure,
      swapOut: s.swapOut,
      disk: s.read == null || s.write == null ? null : s.read + s.write,
      read: s.read,
      write: s.write,
      wait: s.wait,
    },
  })
  updateReceipts43()
  if (tape.length > 90) tape.shift()
}
