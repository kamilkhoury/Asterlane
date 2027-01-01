const paths = {
  assistance:
    'M4 5h7M5 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0M3 7v9q0 3 3 3h3l3 3 3-3h3q3 0 3-3v-2M16 2q0 6 6 6-6 0-6 6 0-6-6-6 6 0 6-6ZM7 11v3m3-1v2',
  sun101:
    'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2',
  moon101: 'M20 15A9 9 0 0 1 9 3a9.5 9.5 0 1 0 11 12Z',
  radio:
    'M5.2 4.7a10 10 0 0 0 0 14.6M8 7.8a5.8 5.8 0 0 0 0 8.4M16 7.8a5.8 5.8 0 0 1 0 8.4M18.8 4.7a10 10 0 0 1 0 14.6M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0M12 14v7',
  thermo96: 'M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0M12 9v9m-1 0h2M18 5h3M18 9h2',
  bulb96: 'M9 17h6m-5 4h4M9 14c0-3-4-3-4-7a7 6 0 0 1 14 0c0 4-4 4-4 7M12 14v-4l-2-2m2 2 2-2',
  lock96: 'M5 10h14v11H5zM8 10V6a4 4 0 0 1 8 0v4M12 14v3',
  iot: 'M4 8V4h4m8 0h4v4m0 8v4h-4M8 20H4v-4M2 12h5l2-4 4 9 2-5h7',
  downloads: 'M12 3v12m-5-5 5 5 5-5M3 15v3q0 3 3 3h12q3 0 3-3v-3',
  map: 'M7 12a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM7 12h2q3 0 3-3V8q0-3 3-3h2M9 12q3 0 3 3v1q0 3 3 3h2M22 5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM22 19a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z',
  overview: 'M3 4h7v9H3zM14 4h7v5h-7zM14 13h7v7h-7zM3 17h7v3H3z',
  continuity: 'M12 2 3 6v6q1 6 9 10 8-4 9-10V6zM8 12l3 3 5-6',
  signals: 'M2 13h5l3-9 4 16 3-9 2 2h3',
  network: 'M9 3h6v6H9zM3 16h6v5H3zM15 16h6v5h-6zM12 9v4M6 16v-1q0-2 2-2h8q2 0 2 2v1',
  jobs: 'M3 5h3m3 0h12M3 12h3m3 0h7m-13 7h3m3 0h10M3 4v2m0 5v2m0 5v2',
  priorities:
    'M3 7h9m5 0h4M3 17h4m5 0h9M17 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM12 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z',
  system:
    'M7 5h10q2 0 2 2v10q0 2-2 2H7q-2 0-2-2V7q0-2 2-2ZM9 9h6v6H9ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  inference: 'M3 7l9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5',
  storage: 'M2 14l3.1-9Q5.5 4 7 4h10q1.5 0 1.9 1L22 14v4q0 2-2 2H4q-2 0-2-2ZM2 14h20M6 17h2m9 0h1M8 8h8',
  queue: 'M3 5h18M3 12h9M3 19h8M16 10l6 5-6 5Z',
  history: 'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6',
  gpu: 'M2 5h20v13H2zM6 18v3h9v-3M17 11a3 3 0 1 1-6 0 3 3 0 1 1 6 0M5 9v4',
  level: 'M2 6h17v12H2zM22 10v4M6 10v4m4-4v4',
  ram: 'M2 6h20v11H2zM6 10v3m4-3v3m4-3v3m4-3v3M6 17v2m4-2v2m4-2v2m4-2v2',
}
const icon = (k) =>
  '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round"><path d="' +
  paths[k] +
  '"/></svg>'
function theme101(light, persist = false) {
  const root = document.documentElement
  root.classList.add('switch101')
  root.classList.toggle('sage', light)
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove('switch101')))
  const b = $('appearance101'),
    next = light ? 'Dark' : 'Light'
  b.title = 'Switch to ' + next.toLowerCase() + ' appearance'
  b.setAttribute('aria-label', b.title)
  b.innerHTML = icon(light ? 'moon101' : 'sun101') + '<span>' + next + '</span>'
  if (persist) {
    send('appearance101', light ? 'light' : 'dark')
    try {
      localStorage.setItem('appearance101', light ? 'light' : 'dark')
    } catch {}
  }
  if (persist && s && !compact && tab === 'overview') scope()
}
let initial101 = true
try {
  initial101 = localStorage.getItem('appearance101') !== 'dark'
} catch {}
theme101(initial101)
const sections = {
  Monitor: ['overview', 'map', 'signals', 'assistance', 'history'],
  Workloads: ['jobs', 'inference', 'downloads', 'queue', 'priorities'],
  Machine: ['system', 'ram', 'storage', 'network', 'iot', 'radio', 'continuity'],
}
const titles = { ...pages, jobs: 'Processes', signals: 'Alerts', inference: 'Inference', system: 'Hardware' }
$('nav').innerHTML =
  '<button id="returnView" disabled aria-label="Back" onclick="viewTrail.back()">' +
  '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="M10 5l-7 7 7 7M4 12h16"/></svg><span>Back</span></button>' +
  '<button id="jump" onclick="launch()" title="Find view (⌘K)">' +
  icon('search') +
  '<span>Find view</span><kbd>⌘K</kbd></button>' +
  Object.entries(sections)
    .map(
      ([label, items]) =>
        '<label>' +
        label +
        '</label>' +
        items
          .map(
            (k) =>
              '<button id="nav' +
              k +
              '" aria-label="' +
              titles[k] +
              '" title="' +
              titles[k] +
              '" onclick="openSection(&quot;' +
              k +
              '&quot;,event.detail===0)">' +
              icon(k) +
              '<span>' +
              titles[k] +
              '</span></button>',
          )
          .join(''),
    )
    .join('') +
  '<div id="modeTag"></div>'
function focusView() {
  const target = compact ? $('miniTabs').querySelector('[aria-pressed="true"]') :
    $(tab).querySelector('h1') || $(tab)
  if (!target) return
  if (!compact) {
    target.tabIndex = -1
    window.scrollTo(0, 0)
  }
  target.focus({ preventScroll: true })
}
for (const key of Object.keys(pages)) {
  const section = $(key)
  section.setAttribute('aria-label', titles[key])
  const heading = section.querySelector('h1')
  if (heading && heading.textContent !== titles[key]) {
    heading.setAttribute('aria-label', titles[key] + ' · ' + heading.textContent)
  }
}
function openSection(name, keyboard = false) {
  go(name)
  const issue = $('issues85-' + name)?.querySelector('button[data-key]')
  if (issue) issue.focus({ preventScroll: true })
  else if (keyboard) focusView()
}
let choice = 0
function selectViewOption(offset) {
  const list = $('results').children
  if (!list.length) {
    $('find').removeAttribute('aria-activedescendant')
    return
  }
  choice = (choice + offset + list.length) % list.length
  for (const item of list) item.setAttribute('aria-selected', item === list[choice])
  $('find').setAttribute('aria-activedescendant', list[choice].id)
  list[choice].scrollIntoView({ block: 'nearest' })
}
function filterViews() {
  const query = $('find').value.trim().toLowerCase()
  const list = Object.keys(pages).filter(
    (k) =>
      !(s?.portable && ['priorities', 'queue'].includes(k)) &&
      [k, titles[k], pages[k], $(k).querySelector('h1')?.textContent].join(' ').toLowerCase().includes(query),
  )
  $('results').innerHTML = list.map((k) =>
    '<button id="viewOption-' + k + '" role="option" tabindex="-1" data-view="' + k + '">' +
    icon(k) + titles[k] + '</button>',
  ).join('')
  $('noViews').textContent = list.length ? '' : 'No matching views'
  selectViewOption(0)
}
$('results').onclick = (e) => {
  const item = e.target.closest('[data-view]')
  if (!item) return
  $('palette').close()
  go(item.dataset.view)
  focusView()
}
function launch() {
  choice = 0
  $('find').value = ''
  $('palette').showModal()
  filterViews()
  $('find').focus()
}
document.addEventListener('keydown', (e) => {
  if (e.isComposing) return
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k' && !compact) {
    e.preventDefault()
    if ($('palette').open) $('palette').close()
    else if (!document.querySelector('dialog[open]')) launch()
    return
  }
  if (!$('palette').open || e.target !== $('find')) return
  if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
    e.preventDefault()
    selectViewOption(e.key === 'ArrowDown' ? 1 : -1)
  }
  if (e.key === 'Enter') {
    e.preventDefault()
    $('results').children[choice]?.click()
  }
})
$('palette').onclick = (e) => {
  if (e.target === $('palette')) $('palette').close()
}
const probes = [
  ['cpu', 'CPU', 'system', 'var(--plotline101)', 'Processor load'],
  ['gpu', 'GPU', 'gpu', '#aa96ff', 'Graphics load'],
  ['ssd', 'Disk free', 'storage', '#78c9ff', 'Available storage'],
  ['level', 'Battery', 'level', '#f3ce84', 'Battery charge'],
  ['physicalRx', 'Network', 'network', '#59dcda', 'Network'],
]
let compare = false,
  buffer = new Map()
function remember() {
  restoreRecent116()
  for (let [t, v] of s.history) if (t >= s.ts - 3600 && !buffer.has(t)) buffer.set(t, v)
  witness130.observe(s)
  track95()
  collect96()
  buffer.set(s.ts, {
    thermal142:s.thermal142,
    // Retain source state in the existing bounded, in-memory history only.
    ac: s.power.ac, rated: s.power.rated, powerStamp:s.power.stamp,
    powerState: power143.read().status || (s.power.intelligence?.state === 'held' ? 'Held' : ''),
    ...Object.fromEntries(
      ['physicalRx', 'physicalTx', 'lanRx', 'lanTx', 'wifiRx', 'wifiTx', 'btRx', 'btTx'].map((k) => [
        k,
        s[k] ?? null,
      ]),
    ),
    ...Object.fromEntries(Object.keys(metrics).map((k) => [k, s[k] ?? s.power[k] ?? null])),
    cpu: s.cpu,
    gpu: s.gpu,
    ram: s.ram,
    ramUsed: s.continuity?.used,
    ramGuard: s.continuity?.guard,
    pressure: s.pressure,
    ssd: s.local[1],
    level: powerStatus() ? null : s.power.level,
  })
  for (let t of buffer.keys()) if (t < s.ts - 3600 || t > s.ts) buffer.delete(t)
  if (buffer.size > 3601) buffer = new Map([...buffer].sort((a,b) => a[0] - b[0]).slice(-3601))
  $('modeTag').classList.toggle('auto', s.control.enabled && !s.portable)
}
let band52 = 'physical'
const rate52 = rate
function status52() {
  const r = s.radio || {},
    g = r.groups || {},
    wifi = r.wifi || {},
    stale = !fresh95(r.stamp, 120),
    unavailable = clockAhead(r.stamp, s.ts) ? 'Clock mismatch' : r.stamp ? 'Stale' : 'Waiting',
    bt = r.bt
  function link(k) {
    const names = g[k] || [],
      a = r.adapters || {},
      live = names.filter((n) => ['active', 'up'].includes(a[n]?.[1])),
      n = live[0] || names[0],
      speed = a[n]?.[2]
    let detail =
      k === 'wifi'
        ? wifi.signal < 0
          ? wifi.signal + ' dBm'
          : wifi.quality != null
            ? pc(wifi.quality)
            : ''
        : speed
          ? num(speed, 0, ' Mb/s')
          : ''
    const label = stale
      ? unavailable
      : !n
        ? 'Unavailable'
        : !live.length
          ? 'No link'
          : live.length > 1
            ? live.length + ' active'
            : n
    return {
      label: label + (!stale && live.length && detail ? ' · ' + detail : ''),
      on: !!live.length && !stale,
    }
  }
  return {
    lan: link('lan'),
    wifi: link('wifi'),
    bt: {
      label: stale
        ? unavailable
        : bt?.state === 'off'
          ? 'Off'
          : Array.isArray(bt?.devices)
            ? bt.devices.length + ' connected'
            : bt?.state || 'Unknown',
      on: !stale && !!bt?.devices?.length,
    },
    route: stale
      ? unavailable
      : !r.route
        ? 'Unknown'
        : ((g.wifi || []).includes(r.route) ? 'Wi-Fi · ' : (g.lan || []).includes(r.route) ? 'LAN · ' : '') +
          r.route,
  }
}
function bands70(network) {
  const box = $('bands70')
  box.hidden = !network
  if (!network) return
  const rows = [
    ['lan', 'Ethernet', '#55dfca'],
    ['wifi', 'Wi-Fi', '#a699ff'],
    ['bt', 'Bluetooth PAN', '#ffb55e'],
  ]
  const data = Array.from(buffer)
    .filter(([t]) => t >= s.ts - windowSpan && t <= s.ts)
    .sort((a, b) => a[0] - b[0])
  box.innerHTML =
    rows
      .map(([k, title, color]) => {
        const a = k + 'Rx',
          b = k + 'Tx',
          latest = s[a] != null && s[b] != null,
          bt = k === 'bt'
        const peak = Math.max(1, ...data.flatMap(([, v]) => [v[a] ?? 0, v[b] ?? 0]))
        function trace(key, dash) {
          let d = '',
            last = -Infinity
          for (let [t, v] of data) {
            if (!Number.isFinite(v[key])) {
              last = -Infinity
              continue
            }
            d +=
              (!Number.isFinite(last) || traceGap85(last, t) ? 'M' : 'L') +
              (600 * (1 - (s.ts - t) / windowSpan)).toFixed(1) +
              ' ' +
              (42 - (39 * v[key]) / peak).toFixed(2)
            last = t
          }
          return (
            '<path stroke="' +
            color +
            '" stroke-width="2" ' +
            (dash ? 'stroke-dasharray="6 4"' : '') +
            ' d="' +
            d +
            '" fill="none" vector-effect="non-scaling-stroke"/>'
          )
        }
        const graph = latest || data.some(([, v]) => v[a] != null)
        return (
          '<button style="--band:' +
          color +
          '" onclick="view52(&quot;' +
          k +
          '&quot;)"><b>' +
          title +
          '</b> ' +
          (latest
            ? '↓ ' + rate52(s[a]) + '　↑ ' + rate52(s[b])
            : bt
              ? 'No PAN byte counters · ' + esc(status52().bt.label)
              : esc(status52()[k].label)) +
          (graph
            ? '<svg viewBox="0 0 600 46" preserveAspectRatio="none">' +
              trace(a, false) +
              trace(b, true) +
              '</svg><small>Peak ' +
              rate52(peak) +
              '</small>'
            : '') +
          '</button>'
        )
      })
      .join('') +
    '<small>Separate scales · solid ↓ received · dashed ↑ sent. Bluetooth PAN measures network traffic only. Audio and accessory activity appear in the device list.</small>'
}
function panel52() {
  const info = status52()
  for (const k of ['lan', 'wifi', 'bt', 'route']) {
    const b = $(k + '52'),
      v = k === 'route' ? info.route : info[k].label
    b.querySelector('b').textContent = v
    b.classList.toggle('up', !!info[k]?.on)
    b.title =
      ago(s.radio?.stamp) +
      ' · ' +
      (k === 'route'
        ? 'Default IPv4 route · ' + v + ' · inspect all interfaces'
        : k === 'bt'
          ? 'Bluetooth · ' + v + ' · open inventory'
          : v + ' · plot download and upload')
    if (k === 'lan' || k === 'wifi') b.setAttribute('aria-pressed', probe === 4 && band52 === k)
  }
}
function view52(k) {
  if (k === 'bt' || k === 'route') {
    chosenAdapter = 'All interfaces'
    $('source51').selectedIndex = k === 'bt' ? 2 : 0
    $('search51').value = ''
    page51 = 0
    go('network')
    $(k === 'bt' ? 'devices51' : 'adapter42').scrollIntoView({ block: 'center' })
    return
  }
  band52 = k
  probe = 4
  hoverAt = null
  scope()
}
let probe = 0,
  windowSpan = 3600,
  hoverAt = null,
  visibleSamples = []
$('sensors').innerHTML = probes
  .map(
    ([k, name, key, color], i) =>
      '<button id="row115-' + keys124[i] + '" class="sensor" data-resource="' + keys124[i] + '" style="--ink:' +
      color +
      '" onclick="band52=&quot;physical&quot;;probe=' +
      i +
      ';hoverAt=null;scope();open61(' +
      i +
      ')"><span>' +
      icon(key) +
      name +
      '</span><strong></strong><small></small></button>',
  )
  .join('')
// Stable action slots are independent of visual and keyboard order.
const sensors115 = [...$('sensors').children]
const ramRow115 = document.createElement('button')
ramRow115.id = 'ramRow115'
ramRow115.className = 'sensor'
ramRow115.dataset.resource = 'memory'
ramRow115.innerHTML = '<span>' + icon('ram') + 'Memory</span><strong></strong><small></small>'
ramRow115.onclick = () => open61(5)
sensors115[1].after(ramRow115)
sensors115.push(ramRow115)
function compositor62() {
  const c = s.composition,
    flag = $('compositor62'),
    panel = $('evidence62')
  flag.hidden = !c || !c.sustained
  panel.hidden = resource61 !== 1 || !c
  if (!c) return
  const hz = c.screens.map((d) => (d.hz ? d.hz + ' Hz' : 'variable')).join(' · ')
  const leader = s.jobs.find((r) => r[1] === c.runner)
  const title =
    'WindowServer leads · ' + num(c.mean, 0, ' ms/s') + ' recent mean · ' + c.screens.length + ' displays'
  if (!flag.hidden) flag.textContent = title + '  /  ' + c.mode + '  ↗'
  if (panel.hidden) return
  const byId = new Map(s.jobs.map((r) => [r[1], r]))
  const rows = c.screens.map((d) => {
    const windows = c.windows.filter((w) => w.screens.includes(d.id))
    const names = Array.from(new Set(windows.map((w) => byId.get(w.pid)?.[0] || 'Unknown')))
    return [
      (d.builtIn ? 'Built-in' : 'Display ' + d.id) + ' · ' + d.w + ' × ' + d.h + ' pt',
      d.hz ? d.hz + ' Hz' : 'Variable',
      c.ok ? names.join(', ') || 'No regular windows' : 'Unavailable',
      c.ok ? windows.filter((w) => w.moved).length : '—',
    ]
  })
  panel.innerHTML =
    '<div class="spread"><b>' +
    esc(
      c.ms == null
        ? 'WindowServer counter unavailable'
        : c.sustained
          ? title
          : 'WindowServer · ' + num(c.ms, 1, ' ms/s'),
    ) +
    '</b><small>' +
    esc(c.mode) +
    '</small></div>' +
    note53(
      'macOS combines windows for display. ' +
        (leader ? 'Largest other GPU client · ' + leader[10] + ' (' + num(c.other, 1, ' ms/s') + '). ' : '') +
        'Window size, movement and configured refresh rates are clues. They do not identify each window’s rendering cost.',
    ) +
    table53(['Display · logical size', 'Mode', 'On-screen apps', 'Moved / resized'], rows) +
    note53(
      'Layout sampled ' +
        c.age +
        ' s ago · up to 64 regular windows · ' +
        c.skipped +
        ' dashboard updates skipped this session. Alerts and job checks continue.',
    )
}
