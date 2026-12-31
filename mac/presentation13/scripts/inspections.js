const details = (rows) => rows.map((r) => detail(...r)).join(''),
  yes = (x) => (x == null ? '—' : x ? 'Yes' : 'No'),
  tps = (x) => num(x, 1, ' t/s')
let scope46 = null,
  mode46 = 'tasks',
  max46 = 16
// Battery reserve, controller flags and measured flow answer different questions.
function batteryFlow109(b) {
  if (!Number.isFinite(b?.net))
    return { label: 'Flow unknown', conflict: false, signed: '—', out: false }
  const conflict = Number.isFinite(b.current) && b.current * b.net < 0
  const signed = (b.net > 0 ? '+' : '') + w(b.net)
  const label = conflict ? 'Conflicting flow' : b.net === 0 ? 'Balanced'
    : (b.net < 0 ? 'Supplying ' : 'Gaining ') + (Math.abs(b.net) < 0.05 ? '<0.1 W' : w(Math.abs(b.net)))
  return { label, signed, conflict, out: !conflict && b.net < 0 }
}
function power46() {
  const b = s.power,
    p = s.chargePlan,
    reading = power143.read(),
    unavailable = reading.status,
    {when,summary} = reading
  const source = b.ac ? 'AC' : b.ac === false ? 'Battery' : 'Source unknown'
  const lines = [
    pc(b.level) + ' ' + (b.arrow || '') + ' ' + (b.trend || '') + ' · ' + source + ' · ' + reading.label,
    'In ' + w(b.input),
    'Use ' + w(b.load),
    'Flow ' + reading.signed +
      (b.change5 != null ? ' · ' + (b.change5 > 0 ? '+' : '') + b.change5 + ' pts / 5m' : ''),
    (b.condition || 'Health unknown') + ' ' + (b.maximum || ''),
    p?.stage ? p.why + ' · ' + p.target + '% goal' : 'Power ↗',
  ]
  $('watts46').classList.toggle('deficit', !unavailable && (b.trend === 'Falling' || (reading.direction === 'out' && b.ac) || distress124('battery')))
  $('watts46').innerHTML =
    unavailable ? '<b>' + esc(when || 'Power') + ' · ' + esc(unavailable) + '</b><span>' +
      esc(when ? reading.values : summary) + '</span>' : lines
      .map((x, i) => (i === 0 || i === 3 ? '<b>' + esc(x) + '</b>' : '<span>' + esc(x) + '</span>'))
      .join('')
  const n = Object.values(s.inventory?.rows || {}).filter((x) => x.flags.length).length
  $('manage46').textContent = 'Processes' + (n ? ' · ' + n : '')
  $('manage46').title = n + ' review flags · show live controls'
  if ($('panel46').open) list46()
}
function panel46(pids = null) {
  mode46 = 'tasks'
  max46 = 16
  scope46 = pids ? new Map(pids.map((id) => [id, s.control.ids[id]])) : null
  $('caption46').textContent = scope46 ? 'Process controls' : 'Live processes'
  $('result46').textContent = ''
  $('lookup46').value = ''
  $('sort46').selectedIndex = 0
  $('filter46').hidden = false
  list46()
  if (!$('panel46').open) $('panel46').showModal()
  $('panel46').scrollTop = 0
}
let batteryTab70 = 'Last 24 hours',
  curve70 = 1
function powerView70() {
  const b = s.power || {},
    h = s.battery70 || {},
    life = b.life || {},
    cells = b.cells || []
  const dt = (t) => new Date(t * 1000).toLocaleString(),
    unit = (v, u) => (Number.isFinite(v) ? v + ' ' + u : '—')
  const tabs = ['Last 24 hours', 'Hardware', 'Lifetime', 'Sessions', 'Daily']
  let out =
    '<div class="row">' +
    tabs
      .map(
        (name, i) =>
          '<button aria-pressed="' +
          (batteryTab70 === name) +
          '" onclick="batteryTab70=this.textContent;refreshPower71()">' +
          name +
          '</button>',
      )
      .join('') +
    '</div>'
  if (batteryTab70 === 'Hardware') {
    if (powerStatus()) return out + note53('Power · ' + powerStatus() + ' · ' + powerLast())
    return (
      out +
      details([
        ['Charge', pc(b.level)],
        ['External supply', b.ac == null ? 'Unknown' : b.ac ? 'Connected' : 'Unplugged'],
        ['Controller charging flag', b.charging == null ? '—' : b.charging ? 'Yes' : 'No'],
        ['Full charge flag', b.fullCharge == null ? '—' : b.fullCharge ? 'Yes' : 'No'],
        ['Current raw charge', unit(b.actual, 'mAh')],
        ['Full raw capacity', unit(b.full, 'mAh')],
        ['Nominal capacity', unit(b.NominalChargeCapacity, 'mAh')],
        ['Design capacity', unit(b.design, 'mAh')],
        ['Raw full / design', b.design && b.full ? num((100 * b.full) / b.design, 1, '%') : '—'],
        ['Pack voltage', unit(b.voltage, 'mV')],
        ['Cell voltages', cells.length ? cells.join(' · ') + ' mV' : '—'],
        ['Cell spread', cells.length > 1 ? unit(Math.max(...cells) - Math.min(...cells), 'mV') : '—'],
        ['Time to empty', unit(b.AvgTimeToEmpty, 'min')],
        ['Time to full', unit(b.AvgTimeToFull, 'min')],
        ['OS time remaining', unit(b.TimeRemaining, 'min')],
      ]) +
      note53('OS health and raw capacity use different measurements. Unknown time estimates are omitted.')
    )
  }
  if (batteryTab70 === 'Lifetime')
    return (
      out +
      details([
        ['OS condition', b.condition],
        ['OS maximum', b.maximum],
        ['Cycles recorded', b.cycles],
        ['Design cycle count', b.DesignCycleCount9C],
        [
          'Lowest / highest temperature',
          unit(life.MinimumTemperature, '°C') + ' / ' + unit(life.MaximumTemperature, '°C'),
        ],
        ['Temperature observations', life.TemperatureSamples],
        ['Minimum pack voltage', unit(life.MinimumPackVoltage, 'mV')],
        ['Maximum pack voltage', unit(life.MaximumPackVoltage, 'mV')],
        ['Peak charge current', unit(life.MaximumChargeCurrent, 'mA')],
        ['Peak discharge current', unit(life.MaximumDischargeCurrent, 'mA')],
        ['Controller operating counter (raw)', life.TotalOperatingTime],
        ['Average temperature counter (raw)', life.AverageTemperature],
        ['First recorded day', h.days?.at(-1)?.[0]],
        ['Local days recorded', h.days?.length],
      ]) +
      note53(
        'Controller counters describe this battery. Local observations cover only periods Asterlane has recorded. Design cycles are not a failure date.',
      )
    )
  if (batteryTab70 === 'Daily')
    return (
      out +
      note53('Daily local observations · latest first · values may cover partial days.') +
      table53(
        ['Date', 'Low–high', 'Peak °C', 'Mean W', 'Minutes sampled', 'Cycles', 'Health', 'Full mAh'],
        (h.days || []).map(([day, lo, hi, ...r]) => [day, lo + '–' + hi + '%', ...r]),
      )
    )
  if (batteryTab70 === 'Sessions')
    return (
      out +
      note53('Most recent 20 intervals in 24 hours. A missing minute starts a new interval.') +
      table53(
        ['Start', 'End', 'Source', 'Charge'],
        (h.sessions || []).map(([a, b, ac, x, y]) => [
          dt(a),
          dt(b),
          ac ? 'External' : 'Battery',
          x + ' → ' + y + '%',
        ]),
      )
    )
  const names = ['', 'Charge %', 'Temperature °C', 'Battery W', 'Demand W', 'Input W']
  out +=
    '<div class="row">' +
    names
      .slice(1)
      .map(
        (n, i) =>
          '<button aria-pressed="' +
          (curve70 === i + 1) +
          '" onclick="curve70=' +
          (i + 1) +
          ';refreshPower71()">' +
          n +
          '</button>',
      )
      .join('') +
    '</div>'
  const pts = (h.points || []).filter((p) => Number.isFinite(p[curve70])),
    values = pts.map((p) => p[curve70])
  if (pts.length > 1) {
    const start = pts[0][0], end = pts.at(-1)[0],
      minimum = Math.min(...values), maximum = Math.max(...values),
      range = Math.max(1, Math.abs(minimum), Math.abs(maximum)),
      low = curve70 === 1 ? 0 : curve70 === 3 ? -range * 1.1 : Math.min(0, minimum),
      high = curve70 === 1 ? 100 : range * 1.1,
      y = value => (140 - 126 * (value - low) / (high - low)).toFixed(2)
    const xAt = t => 5 + ((t - start) * 590) / Math.max(1, end - start)
    const key = ['', 'level', 'temperature', 'net', 'load', 'input'][curve70]
    const ink = paint115('packTrend', key, pts.map(p => [p[0], p[curve70]]), xAt)
    let line = '', last = -Infinity
    for (const p of pts) {
      const x = xAt(p[0])
      line += (p[0] - last > 60 ? 'M' : 'L') + x.toFixed(2) + ' ' + y(p[curve70]) + 'h.01'
      last = p[0]
    }
    const caption = names[curve70] + ' · ' + minimum + ' to ' + maximum +
      ' · ' + pts.length + ' readings · ' + dt(start) + ' – ' + dt(end)
    out +=
      '<svg role="img" aria-label="' + esc(caption) + '" viewBox="0 0 600 154" preserveAspectRatio="none" class="powerTrace109">' +
      '<path d="M0 ' + y(0) + 'h600" stroke="var(--secondary)" stroke-dasharray="4 4"/>' +
      ink.defs + '<path style="stroke:' + ink.stroke + '" vector-effect="non-scaling-stroke" stroke-width="2" d="' + line +
      '" fill="none"/></svg>' + note53(caption + (curve70 === 3 ? ' · Below zero supplies the system' : ''))
  } else out += note53('Awaiting enough observations for this metric.')
  return (
    out +
    details([
      ['Sampled battery inflow', unit(h.inWh, 'Wh')],
      ['Sampled battery outflow', unit(h.outWh, 'Wh')],
      ['Observed minutes with known source', h.minutes],
      ['Source identified', (h.known ?? 0) + ' / ' + (h.points || []).length + ' samples'],
      ['Invalid demand excluded', h.invalid ?? 0],
    ]) +
    note53('Estimated from minute samples over 24 hours. Gaps and unknown power sources are excluded.')
  )
}
let view80 = 0,
  card80 = null
function choose80(n) {
  view80 = n
  draw80()
}
function cardPick80(n) {
  const card = s.fabric?.cards?.[n]
  if (!card) return
  card80 = gpuIdentity(card)
  draw80()
}
const deg81 = (x) => (Number.isFinite(x) ? x.toFixed(1) + ' °C' : '—')
function temperatures81() {
  if (s.thermal142) return thermal142.summary()
  const q = s.fabric?.sensors || {},
    rows = q.rows || []
  const peak = (k) => {
    const a = rows.filter((r) => r[0].toUpperCase().includes(k)).map((r) => r[1])
    return a.length ? Math.max(...a) : null
  }
  return ['CPU', 'GPU', 'BATTERY'].map((k) => k + ' ' + deg81(peak(k))).join('　·　')
}
function network81() {
  const q = s.fabric?.sensors || {}
  let h = '<h2>Network hardware</h2>'

  for (const x of q.devices || []) {
    const live = x.feed && !x.failed && fresh95(x.ts, 60)
    const when = x.ts ? new Date(x.ts * 1000).toLocaleString() : 'Unavailable'
    const label = live ? 'LIVE FEED' : x.failed ? 'FEED UNAVAILABLE' : x.feed ? 'STALE' : 'SNAPSHOT'
    h +=
      '<h2>' +
      esc(x.name) +
      ' · ' +
      label +
      '</h2>' +
      note53(when + ' · ' + (x.source || 'Local device record'))
    h += table53(
      ['Hardware', 'Reported value'],
      [
        ['Model', x.model],
        ['Mainboard', x.board || 'Not exposed'],
        ['Processor', x.cpu],
        ['RAM', x.ram || (x.ramGiB ? x.ramGiB + ' GiB' : '—')],
        ['OS usable RAM', x.ramGiB != null ? x.ramGiB + ' GiB' : '—'],
        ['RAM available', x.availableGiB != null ? x.availableGiB + ' GiB' : '—'],
        ['CPU utilization', x.cpuPct != null ? x.cpuPct + '%' : '—'],
        ['Network', x.link],
        ['Health', x.health || 'No current SMART report'],
        ...(tab === 'storage' ? [] : Object.entries(x.sensors || {}).map(([k, v]) => [k, deg81(v)])),
      ],
    )
  }
  return (
    h +
    note53(
      q.state ||
        'SMB reports volume capacity. Hardware requires a device report. Only feeds up to 60 seconds old count as live. Snapshots never control scheduling.',
    )
  )
}
let chosen82 = '',
  filter82 = 'all'
function set82(id) {
  chosen82 = id
  drawLinks82()
}
function rates82(value) {
  return Number.isFinite(value) ? rate(value) : '—'
}
function sessionEvidence82(v) {
  // Older snapshots do not establish that an empty list came from a readable report.
  return fresh95(v?.ts, 35) && Array.isArray(v.sessions) &&
    (v.sessionsObserved === true || (v.sessionsObserved == null && v.sessions.length > 0))
}
function drawLinks82() {
  const v = s.fabric?.network82 || {},
    r = s.radio || {},
    a = r.adapters || {},
    n = v.interface || r.route,
    port = a[n] || [],
    live = fresh95(v.ts, 35),
    adapterFresh = fresh95(r.stamp, 90)
  const observed = sessionEvidence82(v)
  const flows = observed ? v.sessions : []
  const count = flows.reduce((sum, row) => sum + row[4], 0)
  coverage111(v, observed, count)
  const devices = v.ports || [],
    fresh = (x) => s.ts - x.ts <= 120 && s.ts - x.ts >= -10
  const ports = devices.flatMap((d, i) =>
    d.ports.map((p, k) => ({
      ...p,
      device: d.name,
      role: d.role,
      source: d.source,
      ts: d.ts,
      state: fresh(d) ? p.oper : 'stale',
      id82: Array.from(d.name + '\0' + p.id)
        .map((c) => c.codePointAt(0).toString(16))
        .join('-'),
    })),
  )
  const good = ports.filter((p) => p.state === 'up').length
  const badge = live && v.gateway ? 'Gateway · ' + v.gateway : 'Gateway unavailable'
  $('route82').innerHTML =
    '<small>NETWORK　↗</small><b>' +
    esc(n || '—') +
    '　' +
    esc(observed ? count + (count === 1 ? ' LAN session' : ' LAN sessions') : live ? 'LAN sessions unavailable' : 'Waiting for LAN data') +
    '</b><small>' +
    esc(ports.length ? good + ' / ' + ports.length + ' ports up' : badge) +
    '</small>'
  if (tab !== 'network') return
  const p = s.review?.network?.probe || {}
  const tile = (t, v, h) =>
    '<div class="node82"><small>' +
    esc(t) +
    '</small><b>' +
    esc(v) +
    '</b><small>' +
    esc(h) +
    '</small></div>'
  const path =
    tile(
      'HOST',
      n || 'Unknown',
      adapterFresh ? (port[0] || 'Interface') + ' · ' + (port[1] || '—') : 'Waiting for link',
    ) +
    '<em>→</em>' +
    tile(
      'DEFAULT ROUTE',
      live ? v.gateway || 'No gateway' : 'Unknown',
      live && p.sent && p.replies != null
        ? p.replies + ' replies'
        : live
          ? 'Route configured'
          : 'Waiting for route',
    ) +
    '<em>·</em>' +
    tile(
      'MANAGED PORTS',
      ports.length
        ? good + ' up · ' + ports.filter((x) => x.state === 'down').length + ' down'
        : 'No port export',
      ports.length ? ports.filter((x) => x.state === 'stale').length + ' stale' : 'Physical path unknown',
    )
  const box = $('path82')
  if (box.innerHTML !== path) box.innerHTML = path
  $('lan82').innerHTML = flows.length
    ? table53(['Peer address', 'Port side', 'TCP port', 'Likely service', 'Sessions'], flows)
    : note53(observed ? 'No established private TCP sessions reported.' : live ? 'LAN session evidence unavailable. Connection count unknown.' : 'No current LAN session sample.')
  const rows = Object.entries(a)
    .filter(([name]) => !name.startsWith('lo'))
    .map(([name, [type, state, speed]]) => [
      name,
      type,
      adapterFresh ? state : 'Stale',
      adapterFresh && speed ? speed + ' Mb/s' : '—',
      rates82(s.links?.[name]?.[0]),
      rates82(s.links?.[name]?.[1]),
    ])
  $('adapters82').innerHTML = table53(['Local interface', 'Type', 'Link', 'Speed', 'In', 'Out'], rows)
  $('issues82').textContent = (v.issues || []).join(' · ')
  const query = $('search82').value.trim().toLowerCase()
  const matches = ports.filter(
    (x) =>
      (filter82 === 'all' || filter82 === x.state) &&
      [x.device, x.id, x.description, x.peer, x.vlan, ...x.clients].join(' ').toLowerCase().includes(query),
  )
  const color = (x) =>
    x.state === 'up'
      ? '#68e1c0'
      : x.state === 'down' && x.admin === 'up'
        ? '#ffa66d'
        : x.state === 'stale'
          ? '#f4c66d'
          : '#a5b7cd'
  const html = matches
    .map(
      (x) =>
        '<button class="link82" style="--port:' +
        color(x) +
        '" aria-pressed="' +
        (chosen82 === x.id82) +
        '" onclick="set82(&quot;' +
        x.id82 +
        '&quot;)"><i></i><b>' +
        esc(x.id) +
        ' · ' +
        esc(x.state) +
        '</b><small>' +
        esc(x.device) +
        '</small>' +
        esc(x.peer || x.description || x.learned + ' learned') +
        '</button>',
    )
    .join('')
  if (!$('ports82').matches(':active') && $('ports82').dataset.last !== html) {
    $('ports82').innerHTML = html
    $('ports82').dataset.last = html
  }
  const pick = matches.find((x) => x.id82 === chosen82) || matches[0]
  $('port82').innerHTML = pick
    ? table53(
        ['Port detail', 'Reported evidence'],
        [
          ['Device', pick.device + ' · ' + pick.role],
          ['Port', pick.id + ' · ' + pick.description],
          ['Admin / link', pick.admin + ' / ' + pick.state],
          ['Negotiated', pick.speed != null ? pick.speed + ' Mb/s' : '—'],
          ['VLAN', pick.vlan || '—'],
          ['LLDP neighbor', pick.peer || '—'],
          ['Learned addresses', pick.learned + ' · ' + pick.clients.join(', ')],
          ['In / out', rates82(pick.rx) + ' / ' + rates82(pick.tx)],
          ['Errors', pick.errors],
          ['PoE', pick.poe == null ? '—' : pick.poe + ' W'],
          ['Source', pick.source + ' · ' + time53(pick.ts)],
          [
            'Observed TCP port hints',
            !observed ? 'LAN sessions unavailable'
              : pick.state === 'up' ? flows
                  .filter((row) => pick.clients.includes(row[0]))
                  .map((row) => row[0] + ' · ' + row[3] + ' ' + row[2])
                  .join(', ') || 'No exact match'
              : 'No current mapping',
          ],
        ],
      )
    : note53(
        ports.length
          ? 'No matching ports.'
          : 'A managed switch or router must provide a read-only port export. Unmanaged switches do not expose a forwarding table to this monitor.',
      )
}
function glance82() {
  if (!s || compact) return
  drawLinks82()
  if (tab !== 'overview') return

  const cores = s.coresLive || []
  const grid = $('cores82')
  const cells = cores
    .map((v, i) => {
      const signal = signal115('core' + (i + 1), v)
      const label = esc('Logical CPU ' + (i + 1) + ' · ' + pc(v) + ' · ' + signal.label)
      return '<button title="' + label + '" aria-label="' + label +
        '" onclick="open61(0)" style="--cell:' +
        signal.tone +
        ';--load:' +
        Math.min(100, Math.max(0, v || 0)) +
        '%"><span>' +
        pc(v) +
        '</span></button>'
    })
    .join('')
  if (!grid.matches(':active') && grid.dataset.render !== cells) updateLiveRegion(grid, cells)
  $('coreBox82').hidden = !cores.length
  render83()
  thermal142.refresh()
  const r = thermal142.fresh(s.fabric?.sensors?.ts,20) ? s.fabric?.sensors?.rows || [] : [],
    temp = r.filter((x) => /CPU|GPU/i.test(x[0]) && Number.isFinite(x[1])).slice(0, 48)
  const bars = temp
    .map(
      ([k, v]) =>
        '<i title="' +
        esc(k + ' · ' + deg81(v)) +
        '" style="height:' +
        Math.min(100, Math.max(10, v)) +
        '%;background:' +
        signal115('temperature', v).tone +
        '"></i>',
    )
    .join('')
  $('heat81').innerHTML =
    '<small>THERMAL　·　' +
    esc(s.thermal) +
    '</small><b>' +
    esc(temperatures81()) +
    '</b><div id="matrix82">' +
    bars +
    '</div>'
  const x = s.fabric?.sensors?.devices?.[0],
    ok = x?.feed && s.ts - x.ts <= 90 && s.ts - x.ts >= -10
  $('nas81').innerHTML =
    '<small>STORAGE NODE　↗</small><b>' +
    esc($('nas81').textContent) +
    '</b><small>' +
    esc(
      ok
        ? 'CPU ' + pc(x.cpuPct) + ' · ' + Object.keys(x.sensors || {}).length + ' sensors'
        : mountedCount95() + ' network shares',
    ) +
    '</small>'
}

function draw81() {
  $('heat81').textContent = temperatures81()
  const dev = s.fabric?.sensors?.devices?.[0]
  const live = dev?.feed && s.ts - dev.ts <= 90 && s.ts - dev.ts >= -10
  const top = Object.entries(dev?.sensors || {})
    .filter(([k]) => k.includes('Package') || k === 'CPU')
    .map((x) => x[1])
  $('nas81').textContent = dev
    ? dev.name +
      ' · ' +
      (live ? 'CPU ' + deg81(top[0]) : dev.feed ? 'Stale' : dev.failed ? 'Unavailable' : 'Snapshot') +
      ' ↗'
    : 'NAS & devices ↗'
  if (tab === 'network' && $('remoteBox82').open) $('remote81').innerHTML = network81()
  if (tab === 'storage') $('shares81').innerHTML = network81()
}

function coverage111(v, observed, count) {
  const now = Date.now()/1000
  const live = live13(s.ts, now)
  const fresh = (t,n) => live && Number.isFinite(t) && t <= s.ts && now-t >= 0 && now-t <= n
  const metric = (key, value, note, state, time) => {
    const cell = $(key + 'Source111')
    cell.dataset.state = state
    cell.querySelector('strong').textContent = value
    cell.querySelector('small').textContent = note + (time ? ' · ' + stamp(time) : '')
  }
  const tcp = observed && fresh(v.ts,35) && Number.isSafeInteger(count) && count >= 0
  metric('tcp', tcp ? count : 'Unavailable', tcp ? 'Private IPv4 sessions' :
    fresh(v.ts,35) ? 'No host inventory' : 'No fresh sample', tcp ? 'ok' : 'gap',v.ts)
  const a = v.arpEvidence
  const valid = fresh(a?.ts,35)
  const partial = valid && a.state === 'Partial'
  const arp = valid && a.state === 'Observed' && Number.isSafeInteger(a.count) && a.count >= 0
  metric('arp', arp ? a.count : partial ? 'Partial' : valid && a.state === 'Unsupported' ? 'Unsupported' : 'Unavailable',
    arp ? 'Resolved ARP entries' : partial ? (a.count ?? 'No') + ' resolved · incomplete'
      : valid ? a.reason : 'No fresh sample', arp ? 'ok' : 'gap',a?.ts)
  const o = s.origin, p = o?.sessionProcesses, known = live && s.processScanValid === true && Number.isSafeInteger(p) && p >= 0
  metric('ssh',known ? p : 'Unavailable', known ? (o.processCoverageLimited ? 'Partial · verified only' : 'Verified executable')
    : 'No process sample',known && !o.processCoverageLimited ? 'ok' : 'gap',s.ts)
  const user = s.sockets125
  const active = user && fresh(user.ts,15) && !user.error && Array.isArray(user.rows)
  metric('user', active ? user.rows.filter(x=>x.proto==='TCP' && x.state==='ESTABLISHED').length :
    user ? 'Unavailable' : 'On demand',active ? (user.partial ? 'Partial · established rows' : 'Established rows') :
      user ? 'No fresh sample' : 'Open Ports & services',active ? user.partial ? 'gap' : 'ok' : 'off',user?.ts)
  $('scope111').textContent = (tcp && arp ? 'Source details' : 'Why coverage is limited') + ' · This Mac'
  const authorized = s.sensors14?.state === 'Live' && s.sensors14.topologyAuthorized === true
  $('signing111').textContent = (authorized ? 'The signed companion reports the topology capability. Each table still requires fresh observations.' :
    'No active companion with Network Topology Observation confirmed. macOS 27 can withhold records without an error. The capability requires an Apple provisioning profile.') +
    ' Missing evidence cannot confirm a disconnection or an idle model.'
}
