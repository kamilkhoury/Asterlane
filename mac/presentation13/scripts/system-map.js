let previousMap126
function openClients126() {
  if (!previousMap126 || heldFrames || mode42 !== 'client') {
    previousMap126 = { mode42, node42, focus42, heldFrames, frozenMetrics, sticky43,
      time: $('mapTime').value, query: $('mapQuery').value, metric: $('mapMetric').value }
  }
  $('mapBack126').hidden = false
  mode42 = 'client'
  node42 = ''
  heldFrames = frozenMetrics = sticky43 = null
  $('mapQuery').value = ''
  go('map')
}
function backMap126() {
  if (!previousMap126) return
  const prior = previousMap126
  previousMap126 = null
  $('mapBack126').hidden = true
  mode42 = prior.mode42
  node42 = prior.node42
  focus42 = prior.focus42
  heldFrames = prior.heldFrames
  frozenMetrics = prior.frozenMetrics
  sticky43 = prior.sticky43
  $('mapQuery').value = prior.query
  $('mapMetric').value = prior.metric
  $('mapTime').max = (heldFrames || tape).length - 1
  $('mapTime').value = prior.time
  drawMap()
  $('mapHold').focus()
}
function frame42() {
  return heldFrames?.[+$('mapTime').value] || tape.at(-1)
}
function holdFrame() {
  heldFrames = heldFrames ? null : tape.slice()
  frozenMetrics = heldFrames ? new Map(buffer) : null
  if (heldFrames) $('mapTime').value = heldFrames.length - 1
  node42 = ''
  drawMap()
}
function seekFrame() {
  if (!heldFrames) {
    heldFrames = tape.slice()
    frozenMetrics = new Map(buffer)
  }
  node42 = ''
  drawMap()
}
function focusPid(n) {
  sticky43 = null
  focus42 = n
  node42 = ''
  drawMap()
}
function mapMode(v) {
  mode42 = v
  node42 = ''
  drawMap()
}
function openMap(n) {
  focus42 = n
  mode42 = 'process'
  heldFrames = null
  node42 = ''
  $('mapQuery').value = ''
  go('map')
}
function mapSearch() {
  const q = $('mapQuery').value.trim().toLowerCase()
  const rows = frame42()
    .jobs.filter((r) => !q || (r[0] + ' ' + r[1]).toLowerCase().includes(q))
    .sort((a, b) => b[3] - a[3])
  $('mapPick').innerHTML =
    rows
      .slice(0, 100)
      .map((r) => '<option value="' + r[1] + '">' + esc(r[0]) + ' #' + r[1] + '</option>')
      .join('') || '<option disabled>No results</option>'
  focusPid(rows.length ? rows[0][1] : -1)
}
const mapKeys = [
  'cpu',
  'gpu',
  'liveRate',
  'swapOut',
  'compressed',
  'wired',
  'net',
  'level',
  'load',
  'read',
  'write',
  'rx',
  'tx',
  'ssd',
  'wait',
]
$('mapMetric').innerHTML = mapKeys
  .map((k) => '<option value="' + k + '">' + metrics[k][0] + '</option>')
  .join('')
function correlation(k, l, end) {
  const pairs = [...(heldFrames && frozenMetrics ? frozenMetrics : buffer)]
    .filter(([t, d]) => t <= end && t > end - 900 && Number.isFinite(d[k]) && Number.isFinite(d[l]))
    .sort((a, b) => a[0] - b[0])
  const bins = [...new Map(pairs.map((p) => [Math.floor(p[0] / 10), p])).values()]
  let dif = []
  for (let i = 1; i < bins.length; i++) {
    let [t, a] = bins[i],
      [u, b] = bins[i - 1]
    if (t - u <= 35) dif.push([(a[k] - b[k]) / (t - u), (a[l] - b[l]) / (t - u)])
  }
  if (dif.length < 12) return null
  let mean = (j) => dif.reduce((z, v) => z + v[j], 0) / dif.length
  let x = mean(0),
    y = mean(1),
    xx = 0,
    xy = 0,
    yy = 0
  for (let [i, j] of dif) {
    xx += (i - x) ** 2
    yy += (j - y) ** 2
    xy += (i - x) * (j - y)
  }
  if (!xx || !yy) return null
  return { r: Math.max(-1, Math.min(1, xy / Math.sqrt(xx * yy))), n: dif.length }
}
function drawMap() {
  if (!tape.length) return
  let f = frame42(),
    now = !heldFrames,
    a = f.jobs,
    byPid = new Map(a.map((r) => [r[1], r]))
  // Do not follow a recycled PID after a connection jump.
  if (now && route119?.page === 'map' && focus42 === route119.flow.pid &&
      !process119(route119.flow)) {
    focus42 = -1
    node42 = ''
  }
  const proc = mode42 === 'process',
    corr = mode42 === 'corr',
    key = $('mapMetric').value
  Array.from($('mapTabs').children).forEach((b, i) =>
    b.setAttribute('aria-pressed', ['process', 'client', 'corr'][i] === mode42),
  )
  $('mapMetric').hidden = !corr
  $('mapQuery').hidden = $('mapPick').hidden = !proc
  $('mapHold').textContent = now ? 'Freeze map' : 'Return live'
  $('mapTime').max = (heldFrames || tape).length - 1
  if (now) $('mapTime').value = tape.length - 1
  $('mapStamp').textContent = (!now ? 'Frozen · ' : live13(f.t, Date.now()/1000) && current85() && !s.frozen ? 'Live · ' : 'Last sample · ') + stamp(f.t)
  $('mapKey').textContent = corr
    ? 'Dashed links · changes over 15 min, no causal inference'
    : proc
      ? 'Solid links · reported parent PID'
      : 'Solid links · observed local TCP sessions'
  let columns = [],
    focus = ''
  vertices = []
  edges = []
  function node(id, col, title, sub, why, extra = {}) {
    vertices.push({ id, x: [32, 315, 598][col], title, sub, why, ...extra })
    return id
  }
  function edge(u, v, score = null) {
    edges.push({ u, v, score })
  }
  const person = (r, col, why) =>
    node(
      'pid' + r[1],
      col,
      r[0],
      '#' + r[1] + '  ·  ' + show43(r),
      why + '  Footprint ' + gb(r[4]) + '. Parent PID ' + r[2] + '.',
      { pid: r[1] },
    )
  $('family109').hidden = true
  if (proc) {
    const top = rank43(a)
    if (focus42 == null) {
      const totals = new Map()
      for (const r of top)
        if (r[2] > 1 && byPid.has(r[2])) {
          let score = totals.get(r[2]) || [0, 0]
          score[0]++
          score[1] += r[field43] || 0
          totals.set(r[2], score)
        }
      const branches = [...totals].filter(([pid, [count]]) => count >= 3).sort((a, b) => b[1][1] - a[1][1])
      focus42 = branches[0]?.[0] ?? top[0]?.[1]
    }
    const j = byPid.get(focus42)
    if ((document.activeElement !== $('mapPick') || !$('mapPick').children.length) && !$('mapQuery').value) {
      const opts = top.slice(0, 60)
      if (j && !opts.includes(j)) opts.unshift(j)
      $('mapPick').innerHTML = opts
        .map((r) => '<option value="' + r[1] + '">' + esc(r[0]) + ' #' + r[1] + '</option>')
        .join('')
      $('mapPick').value = focus42
    }
    if (j) {
      let par = byPid.get(j[2]),
        kids = top.filter((r) => r[2] === j[1] && r[1] !== j[1])
      const children = new Map()
      for (const child of kids) {
        if (!children.has(child[0])) children.set(child[0], [])
        children.get(child[0]).push(child)
      }
      family109(f, j, children, kids.length)
      focus = person(
        j,
        1,
        'Selected process. ' +
          kids.length +
          ' direct children. Showing up to six leading names by ' +
          dimensions43[field43][0] +
          '.',
      )
      if (par && par !== j) edge(person(par, 0, 'Reported parent of PID ' + j[1] + '.'), focus)
      const leads = [...children.values()].slice(0, 6)
      leads.forEach(([r, ...others]) => {
        const label = others.length ? ' Highest ranked of ' + (others.length + 1) + ' with this name.' : ''
        edge(focus, person(r, 2, 'Reported child of PID ' + j[1] + '.' + label))
        if (others.length) vertices.at(-1).title = (others.length + 1) + ' × ' + r[0]
      })
      columns = ['PARENT', 'FOCUS', 'CHILDREN  /  ' + kids.length]
    }
  } else if (!corr) {
    let all = f.clients || [],
      pids = [...new Set(all.map((x) => x.pid))].slice(0, 6)
    columns = ['PARENT', f.clients == null ? 'CLIENTS  /  UNKNOWN' : 'CLIENTS  /  ' + all.length + ' SESSIONS', 'LOCAL ENDPOINT']
    focus = node(
      'endpoint',
      2,
      'Local inference',
      f.clients == null ? 'Counters unavailable' : all.length + ' connections',
      'Established loopback connections at this sample. Traffic counters do not identify request content, model ownership or GPU usage.',
      { page: 'inference' },
    )
    const parents = [...new Set(pids.map((pid) => byPid.get(byPid.get(pid)?.[2])).filter(Boolean))]
    parents.forEach((r) => person(r, 0, 'Parent of a connected process.'))
    pids.forEach((pid) => {
      const r = byPid.get(pid),
        list = all.filter((x) => x.pid === pid),
        parent = byPid.get(r?.[2])
      let n = node(
        'socket' + pid,
        1,
        list[0].name,
        '#' + pid + ' · ' + list.length + ' sockets',
        list.map((c) => c.state + ' · sent ' + bytes(c.tx) + ' · received ' + bytes(c.rx)).join(' / '),
        { pid },
      )
      if (parent) edge('pid' + parent[1], n)
      edge(n, focus)
    })
  } else {
    let out = mapKeys
      .filter((k) => k !== key)
      .map((k) => [k, correlation(key, k, f.t)])
      .filter((x) => x[1])
      .sort((a, b) => Math.abs(b[1].r) - Math.abs(a[1].r))
    columns = ['INVERSE', 'REFERENCE', 'TOGETHER']
    focus = node(
      'base',
      1,
      metrics[key][0],
      out.length + ' valid comparisons',
      'Pearson correlation of changes per second. Last paired reading per 10-second bucket, gaps over 35 seconds skipped. At least 12 intervals and varying values required. Up to five strongest on each side. Shared sensors and unrelated workloads can affect the result.',
      { metric: key },
    )
    for (let dir of [-1, 1]) {
      let list = out.filter((x) => (dir < 0 ? x[1].r < 0 : x[1].r >= 0)).slice(0, 5)
      list.forEach(([k, v]) => {
        let id = node(
          k,
          dir < 0 ? 0 : 2,
          metrics[k][0],
          'r ' + (v.r > 0 ? '+' : '') + v.r.toFixed(2) + ' · n ' + v.n,
          'Compared with ' +
            metrics[key][0] +
            ' across ' +
            v.n +
            ' paired changes ending by ' +
            stamp(f.t) +
            '. This is an association only. Near-zero values indicate little linear relationship.',
          { metric: k },
        )
        edge(focus, id, v.r)
      })
    }
  }
  priorities43(f)
  incidents43()
  if (!vertices.some((v) => v.id === node42)) node42 = focus
  // Keep every diagram legible, including a single reported process.
  const lanes = [32,315,598].map(x => vertices.filter(v => v.x === x))
  const rows = Math.max(1,...lanes.map(lane => lane.length))
  const height = 64 + 64 * rows
  lanes.forEach(lane => lane.forEach((v,i) => {
    v.y = height / 2 + 12 + (i - (lane.length-1)/2) * 64
  }))
  let html = columns
    .map((x, i) => '<text x="' + [32, 315, 598][i] + '" y="27" class="axisMap">' + x + '</text>')
    .join('')
  lanes.forEach((lane,i) => {
    if (lane.length || !vertices.length) return
    const missing = corr ? 'No matching comparison' : proc ? (i ? 'No children observed' : 'Parent outside sample') :
      (i ? (f.clients == null ? 'Clients unavailable' : 'No clients observed') : 'No parent observed')
    html += '<text class="absent153" x="'+([32,315,598][i]+91)+'" y="'+(height/2+16)+'">'+missing+'</text>'
  })
  for (let [edgeIndex,{ u, v, score }] of edges.entries()) {
    let l = vertices.find((x) => x.id === u),
      r = vertices.find((x) => x.id === v)
    if (l.x > r.x) [l, r] = [r, l]
    let x = l.x + 182,
      y = l.y,
      z = r.x,
      w = r.y,
      c = score == null ? 'var(--action)' : score >= 0 ? 'var(--trace)' : 'var(--secondary)'
    html +=
      '<path class="wire" data-link153="'+edgeIndex+'" stroke="' +
      c +
      '" opacity="' +
      (score == null ? 0.8 : 0.25 + 0.75 * Math.abs(score)) +
      '" ' +
      (score == null ? '' : 'stroke-dasharray="5 5"') +
      ' d="M' +
      x +
      ' ' +
      y +
      ' C' +
      (x + 50) +
      ' ' +
      y +
      ' ' +
      (z - 50) +
      ' ' +
      w +
      ' ' +
      z +
      ' ' +
      w +
      '"/>' +
      (proc && score == null
        ? '<path fill="currentColor" d="M' + (z - 12) + ' ' + (w - 5) + 'l9 5 -9 5Z"/>'
        : '<circle cx="' + z + '" cy="' + w + '" r="3" fill="' + c + '"/>')
  }
  const compactNodes = []
  for (let [i, v] of vertices.entries()) {
    const identity = JSON.stringify([v.id, v.metric, v.pid == null ? null : (f.ids?.[v.pid] ?? v.title)])
    const related = edges.filter(e => e.u === v.id || e.v === v.id)
      .map(e => vertices.find(n => n.id === (e.u === v.id ? e.v : e.u))?.title).filter(Boolean)
    const role = columns[[32, 315, 598].indexOf(v.x)]
    compactNodes.push('<button type="button" data-vertex="' + i + '" data-focus120="' + esc(identity) +
      '" onclick="chooseNode(' + i + ')"><small>' + esc(role || 'Node') + '</small><strong>' +
      esc(v.title) + '</strong><span>' + esc(v.sub) + '</span><small>' +
      esc(related.length ? (corr ? 'Compared with ' : 'Linked to ') + related.join(', ') : 'No reported link') +
      '</small></button>')
    html +=
      '<g data-focus120="' +
      esc(identity) +
      '" class="vertex ' +
      (node42 === v.id ? 'chosen' : '') +
      '" style="--node:' +
      (v.id === focus ? 'var(--action)' : v.x < 315 ? 'var(--secondary)' : 'var(--trace)') +
      '" tabindex="0" role="button" aria-label="' +
      esc(role + ' ' + v.title + ' ' + v.sub) +
      '" transform="translate(' +
      v.x +
      ' ' +
      (v.y - 24) +
      ')" onclick="chooseNode(' +
      i +
      ')" onkeydown="if(event.key===&quot;Enter&quot;||event.key===&quot; &quot;){event.preventDefault();chooseNode(' +
      i +
      ')}"><title>' +
      esc(v.title + ' · ' + v.sub) +
      '</title><rect width="182" height="48" rx="6"/><path class="port153" d="M9 14V34"/><text x="18" y="19">' +
      esc(v.title) +
      '</text><text class="sub" x="18" y="36">' +
      esc(v.sub) +
      '</text></g>'
  }
  $('mapBoard').innerHTML = vertices.length
    ? '<svg viewBox="0 0 812 '+height+'" role="group" aria-label="Relationships. Arrow keys move focus. Enter inspects.">' + html + '</svg><div class="mapList150">' + compactNodes.join('') + '</div>'
    : '<p>PID unavailable at this time. Choose another process or move the timeline.</p>'
  fit92($('mapBoard'), 27)
  mapEvidence()
}
function navigateMap153(event) {
  const node = event.target.closest('.vertex,[data-vertex]')
  if (!node || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return
  const list = node.hasAttribute('data-vertex')
  const nodes = [...$('mapBoard').querySelectorAll(list ? '[data-vertex]' : '.vertex')]
  const index = nodes.indexOf(node)
  const dir = ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].indexOf(event.key)
  if (dir < 0 || index < 0) return
  event.preventDefault()
  // Focus alone never selects a recovery target.
  const origin = vertices[index]
  const sign = dir % 2 ? 1 : -1
  const next = list ? index + sign : vertices.map((v,i) => {
    const dx = v.x-origin.x, dy = v.y-origin.y
    return {i, distance: dir < 2 ? (dx*sign>0 ? Math.abs(dx)+Math.abs(dy) : Infinity) :
      (dx===0 && dy*sign>0 ? Math.abs(dy) : Infinity)}
  }).filter(n=>Number.isFinite(n.distance)).sort((a,b)=>a.distance-b.distance)[0]?.i
  nodes[next]?.focus()
}
function chooseNode(i) {
  sticky43 = null
  node42 = vertices[i].id
  mapEvidence()
}
function mapEvidence() {
  const v = vertices.find((x) => x.id === node42)
  $('mapBoard')
    .querySelectorAll('.vertex')
    .forEach((g, i) => {
      g.classList.toggle('chosen', vertices[i] === v)
      g.setAttribute('aria-pressed', String(vertices[i] === v))
    })
  $('mapBoard').querySelectorAll('[data-vertex]').forEach((button,i) => {
    button.setAttribute('aria-pressed', String(vertices[i] === v))
  })
  $('mapBoard').querySelectorAll('[data-link153]').forEach(el => {
    const e = edges[+el.dataset.link153]
    el.classList.toggle('linked153',e.u === v?.id || e.v === v?.id)
  })
  const frame = frame42()
  const member = v?.pid != null && frame.jobs.find(row => row[1] === v.pid)
  const parent = member && frame.jobs.find(row => row[1] === member[2])
  const owner = !heldFrames && frame.t === s.ts && member ? s.visibility?.[v.pid]?.[0] : null
  const path = member ? (parent ? parent[0] + ' #' + parent[1] : 'Parent #' + member[2]) +
    ' → ' + member[0] + ' #' + member[1] : v?.title || 'Select a node'
  const identity = member ? [owner == null ? 'Owner unavailable' : 'UID ' + owner,
    'Runtime ' + (member[9] || 'unknown'), 'Birth token ' + (frame.ids?.[v.pid] ?? 'unavailable')].join(' · ') : v?.sub
  const readouts = member && mode42 === 'process' ? '<dl class="readings153">' +
    [3,4,5,6].map(index => {
      const [label,format] = dimensions43[index]
      const value = member[index]
      return '<div><dt>'+esc(label)+'</dt><dd>'+esc(Number.isFinite(value) && value>=0 ? format(value) : 'Unknown')+'</dd></div>'
    }).join('')+'</dl>' : ''
  $('path109').innerHTML = '<div class="identity153"><small>' +
    (heldFrames ? 'Replay · read only' : current85() && !s.frozen && live13(frame.t, Date.now()/1000) ? 'Live sample' : 'Last sample') +
    ' · ' + esc(stamp(frame.t)) + '</small><strong>' + esc(path) + '</strong><span>' +
    esc(identity || 'No matching reading') + '</span></div>'+readouts
  $('mapFacts').innerHTML = v
    ? '<div class="spread"><h2>' +
      esc(v.title) +
      '</h2><b>' +
      esc(v.sub) +
      '</b></div><p>' +
      esc(v.why) +
      '</p><div class="row">' +
      (v.pid != null ? '<button id="centerPid">Center on process</button>' : '') +
      (v.metric ? '<button id="inspectNode">Explore readings</button>' : '') +
      (v.page ? '<button onclick="go(&quot;inference&quot;)">View inference</button>' : '') +
      '</div>'
    : 'No process selected.'
  if ($('centerPid'))
    $('centerPid').onclick = () => {
      mode42 = 'process'
      $('mapQuery').value = ''
      focusPid(v.pid)
    }
  if ($('inspectNode')) $('inspectNode').onclick = () => lens(v.metric)
  trace43(v)
}
const packs = {
  signals: ['net', 'level', 'swapOut', 'wait'],
  jobs: ['cpu', 'wired', 'read', 'write'],
  system: ['compressed', 'gpuMem', 'load', 'temp'],
  inference: ['liveRate', 'wait', 'gpu', 'gpuMem'],
  priorities: ['cpu', 'gpu', 'swapOut', 'write'],
  queue: ['read', 'write', 'ssd'],
  storage: ['ssd', 'read', 'write', 'rx'],
  network: ['rx', 'tx'],
  continuity: ['compressed', 'swapOut', 'ssd', 'level'],
}
const pinned = new Set()
let watchKey = '',
  inspectData = [],
  basePoint = null,
  miniPage = 0,
  chosenAdapter = '',
  selectedVol = 'Local storage'
const val42 = (k) => buffer.get(s.ts)?.[k]
function chips(list) {
  return [...list]
    .map(
      (k) =>
        '<button onclick="lens(&quot;' +
        k +
        '&quot;)">' +
        esc(metrics[k][0]) +
        '<strong style="color:' + signal115(k, val42(k)).tone + '">' +
        esc(metrics[k][1](val42(k))) +
        ' ↗</strong></button>',
    )
    .join('')
}
function watchRow() {
  $('watch').innerHTML = chips(pinned)
}
// Binary lookup over the points that were actually plotted. Only the painted
// endpoint itself is selectable across a break, within one screen pixel.
function probeIndex152(rows, time, broken, pixel, at = row => row[0]) {
  if (!rows.length || !Number.isFinite(time) || !Number.isFinite(pixel)) return -1
  let low = 0, high = rows.length
  while (low < high) {
    const mid = (low + high) >> 1
    if (at(rows[mid]) < time) low = mid + 1
    else high = mid
  }
  const i = low && (low === rows.length || time-at(rows[low-1]) < at(rows[low])-time) ? low-1 : low
  const delta = Math.abs(time-at(rows[i]))
  if (!delta) return i
  if (!low || low === rows.length) return delta <= pixel ? i : -1
  const left = rows[low-1], right = rows[low]
  if (broken(left,right,low) && delta > Math.min(pixel,(at(right)-at(left))/4)) return -1
  return i
}
function detailValue152(key,v) {
  if (!Number.isFinite(v)) return 'unavailable'
  const format = metrics[key][1]
  if (format === pc) return num(v,1,'%')
  if (format === gb) return num(v / 1073741824,3,' GiB')
  return format(v,true)
}
const lensBreak152 = (a,b) => b[2] !== a[2]+1 || traceGap85(a[0],b[0])
function lens(k) {
  watchKey = k
  basePoint = null
  inspectData = [...buffer]
    .sort((a, b) => a[0] - b[0])
    .map(([t, d], i) => [t, d[k], i])
    .filter(([t, value]) => Number.isFinite(t) && Number.isFinite(value))
  const [title, fmt] = metrics[k],
    a = inspectData,
    n = a.length,
    v = a.map((p) => p[1]),
    hi = Math.max(...v),
    lo = Math.min(...v)
  $('lensTitle').textContent = title
  $('lensDesc').textContent =
    'Snapshot at ' + stamp(s.ts) + ' · ' + n + ' samples · pinned tiles remain live on Overview'
  const position = t => 460 * (t - a[0][0]) / (a.at(-1)[0] - a[0][0] || 1)
  const ink = n > 1 ? paint115('lens115', k, a, position) : null
  $('lensPlot').innerHTML =
    n > 1
      ? '<svg class="chart" viewBox="0 0 460 130" preserveAspectRatio="none"><path d="M0 65h460" stroke="var(--edge)"/>' +
        ink.defs + '<path d="' +
        a
          .map(
            ([t, x], i) =>
              (!i || lensBreak152(a[i-1],a[i]) ? 'M' : 'L') +
              position(t) +
              ' ' +
              (hi === lo ? 65 : 120 - (110 * (x - lo)) / (hi - lo)) + 'h.01',
          )
          .join('') +
        '" fill="none" style="stroke:' + ink.stroke + '" stroke-width="1.5" vector-effect="non-scaling-stroke"/>' +
        '<line id="cursor42" y2="130" stroke="var(--name102)" stroke-dasharray="4 3"/></svg>'
      : ''
  $('metricSeek').max = Math.max(0, n - 1)
  $('metricSeek').value = n - 1
  $('metricSeek').hidden = n < 2
  $('lensBase').disabled = n < 2
  $('lensStats').innerHTML = n
    ? details([
        ['Low', fmt(lo)],
        ['Sample mean', fmt(v.reduce((a, b) => a + b, 0) / n)],
        ['High', fmt(hi)],
      ])
    : ''
  $('lensPin').textContent = pinned.has(k) ? 'Unpin from overview' : 'Pin to overview'
  position42()
  if (!$('inspect42').open) $('inspect42').showModal()
}
function position42() {
  const a = inspectData,
    i = +$('metricSeek').value,
    f = v => detailValue152(watchKey,v)
  const p = a[i]
  $('lensBase').textContent = basePoint ? 'Clear baseline' : 'Set baseline'
  $('lensPoint').textContent = p
    ? stamp(p[0]) +
      ' · ' +
      f(p[1]) +
      ' · ' + signal115(watchKey, p[1], p[0]).label +
      (basePoint ? '   Δ ' + f(p[1] - basePoint[1]) + ' from ' + stamp(basePoint[0]) : '')
    : 'No readings collected for this sensor.'
  $('metricSeek').setAttribute('aria-valuetext',$('lensPoint').textContent)
  $('lensBase').disabled = a.length < 2
  if ($('cursor42') && p) {
    $('cursor42').style.visibility = 'visible'
    let x = (460 * (p[0] - a[0][0])) / (a.at(-1)[0] - a[0][0] || 1)
    for (let k of ['x1', 'x2']) $('cursor42').setAttribute(k, x)
  }
}
function atPoint(el, e, rows, broken, domain = rows) {
  const r = el.getBoundingClientRect()
  if (!r.width || !domain.length) return -1
  const scale = (domain.at(-1)[0] - domain[0][0]) / r.width
  return probeIndex152(rows,domain[0][0]+(e.clientX-r.left)*scale,broken,scale)
}
function lensProbe152(e) {
  const chart = $('lensPlot').querySelector('svg')
  if (!chart) return
  const index = atPoint(chart,e,inspectData,lensBreak152)
  if (index < 0) {
    $('cursor42').style.visibility = 'hidden'
    $('lensPoint').textContent = 'No reading in this interval'
    $('lensBase').disabled = true
    return
  }
  $('metricSeek').value = index
  position42()
}
$('lensPlot').onpointermove = e => { if (e.pointerType !== 'touch') lensProbe152(e) }
$('lensPlot').onclick = lensProbe152
$('lensPlot').onpointerleave = $('lensPlot').onpointercancel = () => position42()
$('lensPin').onclick = () => {
  if (pinned.has(watchKey)) pinned.delete(watchKey)
  else pinned.add(watchKey)
  watchRow()
  $('inspect42').close()
}
$('lensBase').onclick = () => {
  basePoint = basePoint ? null : inspectData[+$('metricSeek').value]
  position42()
}
$('lensHistory').onclick = () => {
  $('inspect42').close()
  $('metric').value = watchKey
  go('history')
}
$('lensMap').onclick = () => {
  $('inspect42').close()
  heldFrames = null
  mode42 = 'corr'
  node42 = ''
  $('mapMetric').value = watchKey
  go('map')
}
function inject(id, markup) {
  const node = document.createElement('div')
  node.className = 'tools42'
  node.innerHTML = markup
  $(id).before(node)
}
for (let [page, keys] of Object.entries(packs)) {
  const el = document.createElement('div')
  el.className = 'metricRow'
  el.id = 'bar' + page
  $(page).firstElementChild.after(el)
}
inject(
  'signalsBody',
  '<select id="severity" aria-label="Severity" onchange="paint()"><option value="">All severities</option><option value="red">Critical</option><option value="amber">Watch</option><option value="blue">Busy</option><option value="violet">Related</option></select><small id="alertTotal"></small><button onclick="$(\'severity\').value=\'\';paint()">Clear filter</button>',
)
inject(
  'netBody',
  '<select id="adapter42" aria-label="Adapter" onchange="chosenAdapter=this.value;paint()"></select><small id="link42"></small>',
)

inject(
  'queueBody',
  '<select aria-label="Job status" id="state42" onchange="paint()"><option>All</option><option>Pending</option><option>Done</option><option>Error</option><option>Canceled</option></select><input id="qfind" aria-label="Filter queued jobs" type="search" placeholder="File or job type" oninput="paint()"><small id="counts42"></small>',
)
inject(
  'inferenceStats',
  '<label>Output tokens <input type="number" id="tokens42" min="1" value="2048" oninput="tokenPlan()"></label><select id="rate42" aria-label="Output rate" onchange="tokenPlan()"><option>Average</option><option>Live</option><option>Best sustained</option></select><small id="tokPlan"></small><button onclick="openClients126()">Client map ↗</button>',
)
inject(
  'decision',
  '<select id="candidate42" aria-label="Candidate filter" onchange="paint()"><option>All candidates</option><option>Lowered</option><option>Protected</option></select><small id="cTotals"></small><button onclick="go(\'continuity\');$(\'timeline\').scrollIntoView()">Decision log ↗</button>',
)
inject(
  'equipment',
  '<select id="hw42" aria-label="Hardware group" onchange="paint()"><option>All hardware</option><option>Compute</option><option>Memory</option><option>Power</option></select><small>Choose a reading above to compare samples or pin it to Overview.</small>',
)
inject(
  'list',
  '<select id="load42" aria-label="Process filter" onchange="paint()"><option>All processes</option><option>Using CPU</option><option>Growing memory</option><option>Writing to disk</option><option>Over 1 GiB</option></select><button onclick="descending42=!descending42;paint()" id="dir42">Highest first</button><small id="subset"></small>',
)
inject(
  'timeline',
  '<input id="timelineSearch" aria-label="Filter continuity timeline" type="search" placeholder="Find stage or reason" oninput="paint()"><small id="stageCount"></small>',
)
let descending42 = true

function tokenPlan() {
  const r = s.speed.records?.[s.speed.latest?.model],
    v = [r?.decode?.avg, inferenceDisplay(s).rate, r?.sustained?.peak?.[0]][$('rate42').selectedIndex],
    n = $('tokens42').valueAsNumber
  $('tokPlan').textContent =
    n > 0 && v > 0
      ? '≈ ' + durationText(n / v) + ' at ' + speed(v) + ' · decode only, excludes waiting and prompt'
      : 'Enter a token count and choose a measured rate.'
}
function select42(el, items, value) {
  const prev = String(value)
  if (document.activeElement !== el)
    el.innerHTML = items
      .map(
        (x) =>
          '<option value="' + esc(x) + '">' + (el.id === 'drive42' ? display95(x) : esc(x)) + '</option>',
      )
      .join('')
  if (items.includes(prev)) el.value = prev
}
function bind42(el, fn) {
  el.tabIndex = 0
  el.setAttribute('role', 'button')
  el.onclick = fn
  el.onkeydown = (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      fn()
    }
  }
}
function compareHistory(key, timeline) {
  const other = $('compareMetric').value
  if (!other || other === key || !timeline.length) return ''
  const [label, format] = metrics[other]
  const values = series(other).filter(([t]) => t >= timeline[0][0] && t <= timeline.at(-1)[0]).map(row => row[1])
  const scale = values.length ? ' · Observed ' + format(Math.min(...values)) + ' – ' + format(Math.max(...values)) : ''
  return '<div class="comparison"><h3>' + esc(label) + ' · Independent scale</h3><small>' +
    values.length + ' plotted points' + esc(scale) + '</small>' + graph(other, 'mint', true, timeline) + '</div>'
}
let inspectedTime = null
function pointHistory(inspection = true, rows = series($('metric').value), preview = undefined) {
  const key = $('metric').value, other = $('compareMetric').value
  const t = preview !== undefined ? preview : rows[+$('scrub').value]?.[0]
  if (inspection) inspectedTime = t ?? null
  for (const chart of $('historyTrace').querySelectorAll('.chart')) {
    let mark = chart.querySelector('.hist84')
    if (t == null || !rows.length) {
      mark?.remove()
      continue
    }
    if (!mark) {
      mark = document.createElementNS('http://www.w3.org/2000/svg', 'line')
      mark.setAttribute('class', 'hist84')
      mark.setAttribute('stroke', 'var(--name102)')
      mark.setAttribute('vector-effect', 'non-scaling-stroke')
      mark.setAttribute('y2', 175)
      chart.append(mark)
    }
    const x = (500 * (t - rows[0][0])) / (rows.at(-1)[0] - rows[0][0] || 1)
    mark.setAttribute('x1', x)
    mark.setAttribute('x2', x)
  }
  const row = t == null ? null : seriesRow116(t)
  let label = t == null ? (rows.length ? 'No reading in this interval' : 'No samples yet') :
    (preview !== undefined && !inspection ? 'Preview' : inspectedTime == null ? 'Latest' : 'Held') +
    ' · ' + new Date(t * 1000).toLocaleString()
  for (const k of other && other !== key ? [key,other] : [key]) {
    if (t == null) break
    const value = row?.[k]
    label += ' · ' + metrics[k][0] + ' ' + detailValue152(k,value)
    if (Number.isFinite(value)) label += ' · ' + signal115(k,value,t).label + recordedNote116(k,value,t)
  }
  if (preview === undefined || inspection) $('scrub').setAttribute('aria-valuetext', label)
  $('point42').textContent = label
  $('follow109').disabled = inspectedTime == null
}
function after42() {
  if (!s || compact) return
  watchRow()
  if (packs[tab]) $('bar' + tab).innerHTML = chips(packs[tab])
  if (tab === 'map') {
    const active = document.activeElement
    if (!heldFrames || !$('mapBoard').children.length) {
      const selector = active?.hasAttribute('data-vertex') ? '[data-vertex]' : '.vertex'
      let restore = active?.closest('#mapBoard [data-focus120]')?.dataset.focus120
      if (!active?.closest('#tracePanel select')) drawMap()
      if (restore)
        (
          [...$('mapBoard').querySelectorAll(selector)].find((el) => el.dataset.focus120 === restore) ||
          $('mapHold')
        ).focus({ preventScroll: true })
    }
  }
  if (tab === 'signals') {
    const k = $('severity').value
    const { count } = assessment()
    let n = 0
    for (let el of $('signalsBody').children) {
      el.hidden = !!count && !!k && !el.classList.contains(k)
      if (count && !el.hidden) n++
    }
    $('alertTotal').textContent = count == null
      ? 'Findings unavailable'
      : n + ' of ' + count + ' findings · filtering does not mute alerts'
    for (let el of $('log').children) el.hidden = !!k && !el.querySelector('.' + k)
  }
  if (tab === 'jobs') {
    $('dir42').textContent = descending42 ? 'Highest first' : 'Lowest first'
    $('subset').textContent =
      'Use ↑ and ↓ to move between rows. Enter inspects the row. Tab moves to Controls when available.'
    const g = $('group').value === 'groups',
      r = (frozen || s.jobs).find((r) => String(r[g ? 0 : 1]) === selected)
    if (r && !frozen) {
      const b = document.createElement('button')
      b.textContent = 'Map PID ' + r[1] + ' ↗'
      b.onclick = () => openMap(r[1])
      $('inspect').prepend(b)
    }
    if (selected && $('inspect').nextElementSibling !== $('list').parentElement)
      $('list').parentElement.before($('inspect'))
  }
  if (tab === 'network') {
    let names = Object.keys(s.radio.adapters || {})
    names = [...new Set([...names, ...Object.keys(s.links || {})])]
    select42($('adapter42'), ['All interfaces', ...names], chosenAdapter)
    let n = $('adapter42').value,
      v = s.links?.[n]
    $('link42').textContent =
      n === 'All interfaces'
        ? names.length + ' observed · choose an interface to isolate traffic'
        : '↓ ' + rate(v?.[0]) + '  ↑ ' + rate(v?.[1])
    for (let row of $('netBody').querySelectorAll('tr')) {
      let key = row.firstElementChild?.textContent.replace(' · route', '')
      if (!names.includes(key)) continue
      row.hidden = n !== 'All interfaces' && n !== key
      row.dataset.if = key
      bind42(row, () => {
        chosenAdapter = n === key ? 'All interfaces' : key
        paint()
      })
    }
  }
  if (tab === 'system') {
    let i = $('hw42').selectedIndex
    $('energy').hidden = !!i && i !== 3
    $('equipment').hidden = i > 1
    $('systems').hidden = i === 3
    Array.from($('systems').children).forEach((el, k) => (el.hidden = i === 1 ? k < 2 : i === 2 && k > 1))
  }
  if (tab === 'storage' || tab === 'overview' || tab === 'network') {
    let names = names95()
    if (tab === 'storage') {
      select42($('drive42'), names.includes(selectedVol) ? names : [...names, selectedVol], selectedVol)
      volumePlan()
    }
    Array.from(
      $(tab === 'network' ? 'networkVolumes101' : tab === 'storage' ? 'volumes' : 'space').children,
    ).forEach((el, i) =>
      bind42(el, () => {
        selectedVol = names[i]
        if (tab === 'storage') paint()
        else go('storage')
        $('copy42').focus({ preventScroll: true })
      }),
    )
  }
  if (tab === 'queue')
    $('counts42').textContent = filteredQueue().length + ' of ' + s.queue.length + ' jobs shown'
  if (tab === 'inference') tokenPlan()

  if (tab === 'priorities') {
    priorityAudit109()
    const group = ['ranked candidates', 'active leases', 'manual protections'][$('candidate42').selectedIndex]
    const unavailable = !live13(s.ts, Date.now()/1000) || s.processScanValid !== true ||
      ($('candidate42').selectedIndex < 2 && s.control.errors.includes('offline')) ||
      ($('candidate42').selectedIndex === 1 && confirmedWorkers(s.control) == null)
    const inactive = !$('candidate42').selectedIndex && !s.control.enabled
    $('cTotals').textContent = (unavailable ? 'Assessment unavailable' : inactive ? 'Observation only · ranking inactive'
      : ranked42(s.control).length + ' ' + group) + ' · ' + stamp(s.ts)
  }
  if (tab === 'history') {
    let a = series($('metric').value)
    $('scrub').max = Math.max(0, a.length - 1)
    $('scrub').disabled = !a.length
    if (window.lastHistory !== s.range) {
      inspectedTime = null
      window.lastHistory = s.range
    }
    const other = $('compareMetric').value
    const secondary = a.length && other && other !== $('metric').value ?
      series(other).filter(([t]) => t >= a[0][0] && t <= a.at(-1)[0]) : []
    const saved = inspectedTime == null ? -1 : a.findIndex(row => row[0] === inspectedTime)
    const expired = inspectedTime != null && saved < 0 && !secondary.some(row => row[0] === inspectedTime)
    if (expired) inspectedTime = null
    function restore() {
      const index = inspectedTime == null ? a.length-1 : a.findIndex(row => row[0] >= inspectedTime)
      $('scrub').value = Math.max(0,index)
      if (inspectedTime != null && a[index]?.[0] !== inspectedTime) pointHistory(true,a,inspectedTime)
      else pointHistory(false,a)
    }
    restore()
    if (expired) $('point42').prepend('Selected sample no longer available. ')
    $('scrub').onkeydown = e => {
      if (e.key === 'Escape') $('follow109').click()
    }
    for (const chart of $('historyTrace').querySelectorAll('.chart')) {
      const points = chart.closest('.comparison') ? secondary : a
      const locate = (e,hold) => {
        const index = atPoint(chart,e,points,(_,__,i)=>break130(points,i),a)
        if (index < 0) {
          if (inspectedTime == null) pointHistory(false,a,null)
          return
        }
        const t = points[index][0]
        if (hold) {
          inspectedTime = t
          restore()
          $('scrub').focus({preventScroll:true})
        } else pointHistory(false,a,t)
      }
      chart.onpointermove = e => {
        if (inspectedTime == null && e.pointerType !== 'touch') locate(e,false)
      }
      chart.onclick = e => locate(e,true)
      chart.onpointerleave = chart.onpointercancel = restore
    }
    for (const row of $('archive').querySelectorAll('tr[data-k]'))
      if (metrics[row.dataset.k])
        bind42(row, () => {
          $('metric').value = row.dataset.k
          paint()
          window.scrollTo(0, 0)
        })
  }
  if (tab === 'continuity') {
    continuityBalance109()
    const q = $('timelineSearch').value.toLowerCase()
    let n = 0
    for (const el of $('timeline').children) {
      el.hidden = !el.firstElementChild.textContent.toLowerCase().includes(q)
      if (!el.hidden) n++
    }
    $('stageCount').textContent = n + ' recorded transitions'
  }
  const dict = {
    Compressed: 'compressed',
    Wired: 'wired',
    'Battery flow': 'net',
    Temperature: 'temp',
    'Swap used': 'swap',
    'Swap out': 'swapOut',
    'Measured input': 'input',
    'System demand': 'load',
    Read: 'read',
    Write: 'write',
    Level: 'level',
    'Estimated RAM headroom': null,
  }
  for (const el of $(tab).querySelectorAll('.detail')) {
    let k = dict[el.firstElementChild?.textContent]
    if (typeof k === 'string') {
      el.dataset.k = k
      bind42(el, () => lens(k))
    }
  }
}


// Keep the complete branch reachable even when the SVG displays one representative per name.
function family109(frame, parent, groups, count) {
  if (!count) return
  const panel = $('family109'), list = $('familyList109')
  panel.hidden = false
  $('familySummary109').textContent = count + ' children · ' + groups.size + ' names · inspect all'
  if (document.activeElement === list && list.options.length) return
  const prior = list.value
  const html = [...groups].map(([name, rows]) =>
    '<optgroup label="' + esc(name + ' × ' + rows.length) + '">' +
    rows.map(r => '<option value="' + esc(JSON.stringify([parent[1], frame.ids?.[parent[1]], r[1], frame.ids?.[r[1]]])) +
      '">' + esc(r[0] + ' #' + r[1] + ' · ' + show43(r)) + '</option>').join('') + '</optgroup>').join('')
  if (list.dataset.snapshot !== html) {
    list.innerHTML = html
    list.dataset.snapshot = html
    if (prior && [...list.options].some(option => option.value === prior)) list.value = prior
  }
  $('focusChild109').disabled = !list.value
  list.onchange = () => { $('focusChild109').disabled = !list.value }
  $('focusChild109').onclick = () => {
    if (!list.value) return
    const [source, born, pid, token] = JSON.parse(list.value)
    const current = frame42()
    if (source !== focus42 || born !== (current.ids?.[source] ?? null) || token !== (current.ids?.[pid] ?? null) ||
        !current.jobs.some(r => r[1] === pid && r[2] === source)) {
      $('actionStatus').textContent = 'Process identity changed. Choose another child.'
      return
    }
    $('mapQuery').value = ''
    focusPid(pid)
    $('mapPick').focus({preventScroll:true})
  }
}
