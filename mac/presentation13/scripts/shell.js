const $ = (i) => document.getElementById(i),
  pages = {
    map: 'System map',
    overview: 'Overview',
    continuity: 'Continuity',
    signals: 'Signals',
    network: 'Network',
    jobs: 'Jobs',
    priorities: 'Priorities',
    system: 'System',
    ram: 'Memory',
    inference: 'Models',
    storage: 'Storage',
    iot: 'Sensors & IoT',
    radio: 'Radio',
    queue: 'Queue',
    downloads: 'Downloads',
    history: 'History',
    assistance: 'Local assistance',
  }
let s = null,
  tab = 'overview',
  selected = '',
  frozen = null,
  sort = 4,
  compact = false
const send = (op, value = '', fields = {}) =>
    window.webkit?.messageHandlers?.pulse?.postMessage({ ...fields, op, value: String(value) }),
  num = (v, n = 1, u = '') => (v == null || !Number.isFinite(+v) ? '—' : Number(v).toFixed(n) + u),
  pc = (v) => num(v, 0, '%'),
  gb = (v) => (v == null ? '—' : num(v / 1073741824, 1, ' GiB')),
  bytes = (x) =>
    x == null
      ? '—'
      : Math.abs(x) >= 1e12
        ? num(x / 1e12, 2, ' TB')
        : Math.abs(x) >= 1e9
          ? num(x / 1e9, 2, ' GB')
          : Math.abs(x) >= 1e6
            ? num(x / 1e6, 1, ' MB')
            : num(x / 1e3, 0, ' KB'),
  rate = (x, precise = false) => {
    if (!Number.isFinite(x)) return '—'
    if (x < 0) return '-' + rate(-x, precise)
    if (x > 0 && x < 1) return '<1 B/s'
    if (x < 1000) return Math.round(x) + ' B/s'
    if (x < 1e6) return num(x / 1e3, x >= 1e5 && precise !== true ? 0 : 1, ' KB/s')
    if (x < 1e9) return num(x / 1e6, precise === true ? 2 : x >= 1e8 ? 0 : 1, ' MB/s')
    return num(x / 1e9, precise === true ? 2 : 1, ' GB/s')
  },
  w = (x) => num(x, 1, ' W'),
  clockAhead = (t, reference) => Number.isFinite(t) && t > reference + 5,
  ago = (t) => {
    const now = Date.now() / 1000
    if (!Number.isFinite(t) || t <= 0) return 'unknown age'
    return clockAhead(t, now) ? 'Clock mismatch' : Math.max(0, Math.round(now - t)) + 's ago'
  },
  stamp = (t) => new Date(t * 1000).toLocaleTimeString(),
  detail = (a, b, key) => '<div class="spread detail"><span>' + esc(a) + '</span>' +
    (['input','load','net'].includes(key) ? power143.metric(power143.read(),key,b) : '<b>' + esc(b) + '</b>') + '</div>',
  card = (h, c) => '<div class="card"><h2>' + h + '</h2>' + c + '</div>',
  meter = (v, c = 'good') =>
    '<div class="meter ' + c + '"><i style="width:' + Math.max(0, Math.min(100, v)) + '%"></i></div>'
const spaceGB = (x, d = 2) => (Number.isFinite(x) ? num(x / 1e9, d, ' GB') : '—')
const metrics = {
  liveRate: ['Output · 3 sec', (v) => num(v, 2, ' t/s')],
  wait: ['Client silence', (v) => num(v, 0, ' s')],
  gpuMem: ['GPU memory', gb],
  load: ['System demand', w],
  input: ['Adapter input', w],
  level: ['Charge', pc],
  temp: ['Battery temperature', (v) => num(v, 1, ' °C')],
  cpu: ['CPU', pc],
  gpu: ['GPU', pc],
  ramUsed: ['Estimated RAM use', gb],
  compressed: ['Compressed RAM', gb],
  wired: ['Wired RAM', gb],
  swap: ['Swap used', gb],
  swapOut: ['Swap out', rate],
  net: ['Battery flow', w],
  ssd: ['Local free', (x) => spaceGB(x, 2)],
  read: ['Host reads', rate],
  write: ['Host writes', rate],
  rx: ['Received', rate],
  tx: ['Sent', rate],
  gen: ['Generation', (v) => num(v, 1, ' t/s')],
}
$('metric').innerHTML = Object.entries(metrics)
  .map(([id, [n]]) => '<option value="' + id + '">' + n + '</option>')
  .join('')
$('metric').value = 'cpu'
$('compareMetric').innerHTML = '<option value="">Compare with…</option>' + $('metric').innerHTML
// Views can be revisited without storing data rows, process IDs or action arguments.
const viewTrail = (() => {
  const entries = []
  let restoring = false
  function update() {
    const button = $('returnView')
    const last = entries.at(-1)
    button.disabled = !last
    if (!last) {
      button.title = 'No previous view'
      button.setAttribute('aria-label', 'Back')
      return
    }
    const label = 'Back to ' + titles[last.name]
    button.title = label
    button.setAttribute('aria-label', label)
  }
  function leave() {
    if (restoring) return
    const root = $(tab)
    const edge = $('head').getBoundingClientRect().bottom
    const anchor = [...root.children].find(el => {
      if (!el.id) return false
      const rect = el.getBoundingClientRect()
      return rect.height > 0 && rect.bottom > edge && rect.top < innerHeight
    })
    entries.push({
      name: tab, scroll: scrollY, id: anchor?.id, top: anchor?.getBoundingClientRect().top,
      integrity: tab === 'downloads' && !$('integrity123').hidden
    })
    if (entries.length > 32) entries.shift()
    update()
  }
  function back() {
    const prior = entries.pop()
    if (!prior) return
    restoring = true
    try {
      go(prior.name, prior.integrity ? 'integrity' : undefined)
      const root = $(tab)
      const node = prior.id && $(prior.id)
      const visible = node && root.contains(node) && node.getClientRects().length
      const target = visible ? node : root.querySelector('h1') || root
      const delta = visible ? target.getBoundingClientRect().top - prior.top : prior.scroll
      if (!target.hasAttribute('tabindex') && target.tabIndex < 0) target.tabIndex = -1
      target.focus({preventScroll: true})
      scrollTo(0, Math.max(0, delta))
    } finally {
      restoring = false
      update()
    }
  }
  return {leave, back}
})()

function go(name, workspace) {
  if (s?.portable && name === 'priorities') name = 'jobs'
  if (name !== tab && !compact) viewTrail.leave()
  if (name === 'downloads') showWorkspace123(workspace === 'integrity')
  if (name !== tab && !routing119) closeTrace119()
  if (compact && s?.portable) {
    compact = false
    document.body.classList.remove('mini')
    $('compact').innerText = 'Compact'
  } else if (compact) send('toggle')
  if (name !== tab) window.closeSockets125?.()
  tab = name
  for (let k in pages) {
    $(k).classList.toggle('show', k === name)
    $('nav' + k).classList.toggle('active', k === name)
    if (k === name) $('nav' + k).setAttribute('aria-current', 'page')
    else $('nav' + k).removeAttribute('aria-current')
  }
  $('nav' + name).scrollIntoView({ block: 'nearest' })
  window.scrollTo(0, 0)
  if (s) paint()
}
// One cursor per WebKit document. Invalid or dropped patches restore only the
// graph. A missing history frame must never suppress current incident state.
let cursor130 = null, retry130 = 0
function restoreHistory130(frame) {
  const patch = frame.historyWire
  if (!patch) {
    cursor130 = null
    return
  }
  delete frame.historyWire
  const fail = () => {
    frame.history = []
    frame.history130 = { status: 'recovering' }
    cursor130 = null
    if (performance.now() >= retry130) {
      retry130 = performance.now() + 2000
      send('history130', 'reset')
    }
  }
  const last = cursor130
  const validTime = t => Number.isSafeInteger(t) && t >= 0 && t <= frame.ts
  const same = last && last.epoch === patch.epoch && frame.range === last.range
  if (!/^[0-9a-f]{16}$/.test(patch.epoch) ||
      !Number.isSafeInteger(patch.seq) || patch.seq < 1 ||
      !Number.isInteger(patch.size) || patch.size < 1 || patch.size > 180) return fail()
  if (same && patch.seq === last.seq && patch.size === last.data.length) {
    frame.history = last.data
    frame.history130 = last.meta
    return
  }
  if (patch.full !== true && (!same || patch.base !== last.seq || patch.seq !== last.seq + 1)) return fail()
  if ((same && patch.seq < last.seq) || !Array.isArray(patch.rows) || patch.rows.length > 180 ||
      !Array.isArray(patch.remove) || patch.remove.length > 180 ||
      !validTime(frame.history130?.asOf) || frame.history130.status !== 'ready') return fail()
  const rows = patch.full ? new Map() : new Map(last.rows)
  for (const t of patch.remove) if (!rows.delete(t)) return fail()
  for (const row of patch.rows) {
    if (!Array.isArray(row) || row.length !== 3 || !validTime(row[0]) ||
        !row[1] || typeof row[1] !== 'object' || !Array.isArray(row[2]) ||
        !row[2].every(p => Array.isArray(p) && validTime(p[0]) && p[0] <= row[0] && p[1] &&
          typeof p[1] === 'object' && (p[1].cuts == null || Array.isArray(p[1].cuts)))) return fail()
    rows.set(row[0], row)
  }
  if (rows.size !== patch.size) return fail()
  const ordered = [...rows.values()].sort((a,b) => a[0] - b[0])
  const meta = frame.history130
  if (!Array.isArray(meta.columns) || meta.columns.join(',') !== 'min,minAt,max,maxAt,count,mean,gaps,seconds,first,last' ||
      !meta.metrics || typeof meta.metrics !== 'object') return fail()
  for (const [k, values] of Object.entries(meta.metrics)) {
    if (!Array.isArray(values) || values.length !== meta.columns.length || !values.every(Number.isFinite)) return fail()
    meta.metrics[k] = Object.fromEntries(meta.columns.map((name, i) => [name, values[i]]))
  }
  delete meta.columns
  meta.points = Object.fromEntries(ordered.map(([t,,p]) => [t,p]))
  frame.history = ordered.map(([t,p]) => [t,p])
  cursor130 = {epoch:patch.epoch,seq:patch.seq,range:frame.range,meta,rows,data:frame.history}
  retry130 = 0
}

function ingest83(data, pin, mini) {
  s = JSON.parse(new TextDecoder().decode(decode85(data)))
  restoreHistory130(s)
  compact = mini
  historyConnections131.observe(s)
  powerWork143.observe(s)
  $('outboundList').hidden = !outboundAvailable()
  if (mini) window.closeSockets125?.()
  document.body.classList.toggle('mini', mini)
  $('pin').innerText = pin ? 'Unpin' : 'Pin'
  $('compact').innerText = mini ? 'Expand' : 'Compact'
  $('stamp').innerText = stamp(s.ts) + ' · ' + s.jobs.length + ' processes'
  remember()
  remember88()
  changes111.observe(s)
  capture42()
  fresh(true)
  rememberSignals115()
  paint()
  if (!window.ack) {
    send('ready', s.jobs.length)
    window.ack = true
  }
}
let previousInference
function fresh(ingesting = false) {
  if (!s) return
  refreshQueue126()
  if (tab === 'signals') permissions121(s)
  const stale = !live13(s.ts, Date.now() / 1000)
  const changed121 = stale !== document.body.classList.contains('stale')
  document.body.classList.toggle('stale', stale)
  const reductions = confirmedReductions(s.control)
  const mode = !s.control.enabled ? 'Observe' :
    reductions == null ? 'Auto · readback unavailable' : 'Auto · ' + reductions + ' lowered'
  if ($('modeTag').textContent !== mode) $('modeTag').textContent = mode
  // Expire output during a collector interruption using the existing clock.
  if (route119) refreshTrace119()
  const output = inferenceDisplay(s)
  const expired = previousInference &&
    (previousInference.rate !== output.rate || previousInference.status !== output.status)
  previousInference = output
  $('changeBrand111').title = 'What changed in Asterlane {{APP_VERSION}} · Build {{BUILD}} · ' +
    (stale ? 'Readings stale' : 'Receiving readings')
  $('live').textContent = stale ? 'STALE' : 'LIVE'
  // Ingestion already schedules one paint, including the board, downloads and header.
  if (ingesting) return
  const sensorView = compact ? miniPage === 3 : tab === 'overview' || tab === 'system'
  if (expired || changed121 || (sensorView && thermal142.expired())) paint()
  else {
    smbPanel138.refresh()
    if (!compact && tab === 'downloads' && Date.now() / 1000 >= integrityExpiry123) watch86()
    headerStatus()
    workloadTrail.refresh()
  }
}
function headerStatus() {
  const el = $('notice'), stale = document.body.classList.contains('stale')
  const criticalMemory = s.pressure === 'Critical'
  const critical = notices84.filter((issue) => issue.level === 'red')
  const issues = []
  if (stale) {
    issues.push('<span>Last sample · ' + esc(ago(s.ts)) + ' · Waiting for live data</span>')
    if (compact) {
      $('miniNote').textContent = 'Stale · ' + (notices84.length ? notices84.length + ' last reported alerts' : 'No current assessment')
      $('miniNote').removeAttribute('data-urgent')
    }
  } else {
    if (criticalMemory)
      issues.push('<button onclick="go(&quot;jobs&quot;)">Critical memory pressure · Inspect processes ↗</button>')
    if (critical.length)
      issues.push('<button onclick="open84()">' + critical.length + ' critical · ' + notices84.length + ' total alerts ↗</button>')
    if (s.errors.length)
      issues.push('<span title="' + esc(s.errors.join(', ')) + '">Unavailable · ' + esc(s.errors[0]) +
        (s.errors.length > 1 ? ' +' + (s.errors.length - 1) : '') + '</span>')
    if (s.held)
      issues.push('<button onclick="go(&quot;inference&quot;)">Model paused · Inference ↗</button>')
  }
  el.dataset.state = stale ? 'stale' : criticalMemory || critical.length ? 'critical' : 'info'
  const html = issues.join(' ')
  if (el.dataset.render !== html) updateLiveRegion(el, html)
}
setInterval(fresh, 3000)
