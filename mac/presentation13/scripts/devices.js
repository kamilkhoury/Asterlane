let selected10 = '',
  picked10 = '',
  layout10 = 'connections',
  return10 = null,
  selectedUID10 = ''
const fieldDevices = () => s.field10?.devices || []
function observedAddress10(d) {
  const frame = s.network90?.live
  return d.ip && fresh95(frame?.ts, 35) && frame.rows?.some((n) => n.ip === d.ip)
}
function showDevice10(id) {
  if (id && !return10) return10 = { zone96, filter96, page96, term: $('filter95').value }
  selectedUID10 = fieldDevices().find((x) => x.id === id)?.uid || ''
  selected10 = id
  picked10 = ''
  zone96 = id ? 'Node · ' + id : ''
  filter96 = 0
  page96 = 0
  $('filter95').value = ''
  if (!id && return10) {
    ;({ zone96, filter96, page96 } = return10)
    $('filter95').value = return10.term
    return10 = null
  }
  if (tab !== 'iot') go('iot')
  else sensors95()
}
function inspect10(id, k) {
  showDevice10(id)
  picked10 = k
  $('filter95').value = k
  const d = fieldDevices().find((x) => x.id === id)
  if (d && !s.portable && d.uid === selectedUID10) send('field10', d.id + '|' + d.uid + '|history:' + k)
  sensors95()
}
function state10(d, r) {
  if (d.blocked) return 'Quarantined'
  const seen = d.online === false ? d.failedAt ?? d.observed : d.observed
  if (!Number.isFinite(seen) || typeof d.online !== 'boolean') return 'Unknown'
  if (!fresh95(seen, 25)) return 'Expired'
  if (!d.online) return 'Offline'
  if (!r) return 'Connected'
  return Number.isFinite(r.ttl) && fresh95(r.ts, r.ttl) ? r.state || 'Observed' : 'Stale'
}
function canSwitch10(d) {
  const now = Date.now() / 1000
  return !s.portable && !target90 && state10(d) === 'Connected' && d.kind === 'node' &&
    (!selected10 || (d.id === selected10 && d.uid === selectedUID10)) &&
    [d.observed, d.ts].every((t) => Number.isFinite(t) && now - t >= -2 && now - t <= 20) &&
    [0,1].includes(d.indicator) && /^[a-f0-9]{20}$/.test(d.uid)
}
function toggleIndicator10(button) {
  const d = fieldDevices().find((item) => item.uid === button.dataset.uid)
  if (!d || !canSwitch10(d) || String(d.indicator) !== button.dataset.before || button.disabled) return
  button.disabled = true
  button.textContent = 'Awaiting device read-back…'
  setTimeout(() => {
    if (button.isConnected && button.disabled) button.textContent = 'Unconfirmed · inspect device activity'
  }, 15000)
  send('field10', d.id + '|' + d.uid + '|' + d.indicator)
}
function map10(host) {
  const network = host === 'network10',
    f = s.field10 || {},
    list = fieldDevices(),
    hub = s.devices96 || {},
    active = list.find((x) => x.id === selected10)
  if (network && target90) {
    set96(
      host,
      '<div class="sub10">Device connections are live only. Return to live to inspect controllers.</div>',
    )
    return
  }
  let html =
    '<div class="cap10"><b>Device connections</b><div class="lane10"><button aria-pressed="' +
    (layout10 === 'connections') +
    '" onclick="layout10=\'connections\';paint()">Connections</button><button aria-pressed="' +
    (layout10 === 'health') +
    '" onclick="layout10=\'health\';paint()">Health</button><button aria-pressed="' +
    (layout10 === 'sites') +
    '" onclick="layout10=\'sites\';paint()">Locations</button></div></div>'
  if (list.length || return10)
    html +=
      '<div class="lane10"><button onclick="showDevice10(\'\')" aria-pressed="' +
      !active +
      '">All controllers · ' +
      list.length +
      '</button>' +
      list
        .map(
          (d) =>
            '<button onclick="showDevice10(\'' +
            d.id +
            '\')" aria-pressed="' +
            (active === d) +
            '">' +
            esc(d.id) +
            '</button>',
        )
        .join('') +
      '</div>'
  if (list.length) {
    html += '<p class="sub10">' + (active ? 1 : Math.min(4,list.length)) + ' of ' + list.length +
      ' controllers shown · ' + list.filter((x) => state10(x) === 'Connected').length + ' current</p>'
    if (selected10 && (!active || active.uid !== selectedUID10))
      html += '<p>Controller identity changed. Reselect to inspect.</p>'
  }
  for (const d of active ? [active] : list.slice(0, 4)) {
    const matched = observedAddress10(d),
      status = state10(d),
      rows = d.rows || []
    const summary =
      layout10 === 'health'
        ? rows.filter((r) => !['Observed', 'In range'].includes(state10(d, r))).length + ' exceptions'
        : layout10 === 'sites'
          ? d.zone || 'Location not set'
          : d.ip || { file: 'Local export', mqtt: 'Local MQTT', serial: 'USB serial' }[d.kind] || d.kind
    html +=
      '<div class="tree10"><button onclick="network96For(\'' +
      d.id +
      '\')">' +
      esc(summary) +
      '<span>' +
      esc(
        matched
          ? 'Address seen ' + Math.max(0, s.ts - s.network90.live.ts) + 's ago · identity unconfirmed ↗'
          : d.ip
            ? 'Configured IP · inspect ↗'
            : 'Local source · inspect ↗',
      ) +
      '</span></button><i class="wire10 ' +
      (!d.ip && d.online && !d.blocked && fresh95(d.observed, 25) ? '' : 'report10') +
      '"></i><button onclick="showDevice10(\'' +
      d.id +
      '\')">' +
      esc(d.id) +
      '<span>' +
      esc(d.kind) +
      ' · ' +
      status +
      (Number.isFinite(d.observed) ? ' · last seen ' + stamp(d.observed) : '') +
      (d.indicator === 0 || d.indicator === 1 ? ' · indicator ' + (d.indicator ? 'on' : 'off') : '') +
      '</span></button><i class="wire10 report10"></i><div class="branch10">' +
      (rows
        .map(
          (r) =>
            '<button class="measure10" data-focus96="' +
            d.uid +
            r.id +
            '" onclick="inspect10(\'' +
            d.id +
            "','" +
            r.id +
            '\')">' +
            esc(r.id) +
            '<b>' +
            esc(r.value) +
            ' ' +
            esc(r.unit) +
            '</b><span>' +
            esc(r.bus) +
            ' · ' +
            esc(state10(d, r)) +
            '</span></button>',
        )
        .join('') || '<div class="sub10">Waiting for sensor reports</div>') +
      '</div></div>'
    if (!network && !s.portable && !target90 && (!selected10 || selectedUID10 === d.uid))
      html +=
        '<div class="lane10">' +
        (canSwitch10(d)
          ? '<button data-uid="' + d.uid + '" data-before="' + d.indicator +
            '" onclick="toggleIndicator10(this)">Turn ' + esc(d.id) + ' indicator ' +
            (d.indicator ? 'off' : 'on') + '</button>'
          : d.kind === 'node' ? '<small>Read only · current verified control required</small>' : '') +
        "<button onclick=\"send('field10','" +
        d.id +
        '|' +
        d.uid +
        '|forget\')">Disconnect ' +
        esc(d.id) +
        '</button></div>'
  }
  if (list.length)
    html +=
      '<p class="sub10">Solid · current local source　 /　 Dashed · reported or configured. An address match alone does not identify a device. Choose a controller to isolate its sensors.</p>'
  if (hub.host)
    html +=
      '<div class="tree10"><button onclick="network96()">' +
      esc(hub.ip) +
      '<span>Hub address</span></button><i class="wire10 report10"></i><button onclick="go(\'iot\')">' +
      esc(hub.host) +
      '<span>Home Assistant</span></button><i class="wire10 report10"></i><div class="branch10">' +
      (hub.entities || [])
        .map(
          ([key, v, u]) =>
            '<button data-entity="' +
            esc(key) +
            "\" onclick=\"showDevice10('');$('filter95').value=this.dataset.entity;sensors95()\">" +
            esc(key) +
            '<span>' +
            esc(v) +
            ' ' +
            esc(u) +
            '</span></button>',
        )
        .join('') +
      '</div></div>'
  if (!list.length && !hub.host)
    html +=
      '<div class="empty10">No external controller enrolled.<span class="sub10">Pair a controller to trace its sensors and connections here. Computer temperatures are in Hardware.</span></div>'
  if (!network) {
    const count =
      (f.ports || []).length + (s.devices96?.ads?.services || []).length + (s.radio10?.items || []).length
    html +=
      '<div class="lane10"><button onclick="showCandidates10()">Discovery · ' +
      count +
      ' candidates</button><span class="sub10">' +
      esc(f.note || 'No automatic trust or control') +
      '</span></div>'
  } else html += '<button onclick="go(\'iot\')">Open Sensors &amp; IoT ↗</button>'
  set96(host, html)
}
function network96For(id) {
  const d = fieldDevices().find((v) => v.id === id)
  if (d && observedAddress10(d)) {
    go('network')
    jump90(0)
    select93(d.ip)
  } else showDevice10(id)
}
function showCandidates10() {
  $('discovery10').open = true
  $('discovery10').scrollIntoView({ block: 'nearest' })
}
function fieldView10() {
  const f = s.field10 || {},
    radio = s.radio10 || {}
  $('enroll10').disabled = !!s.portable || !s.field10
  $('ble10').disabled = !!s.portable || !s.radio10
  map10('fieldMap10')
  set96(
    'ports10',
    table53(
      ['Source', 'Name', 'Evidence'],
      [
        ...(f.ports || []).map((a) => [
          'Serial',
          f.products?.[a]?.product || 'Unidentified USB',
          a + (f.products?.[a]?.reserved ? ' · Protected · pairing blocked' : ' · Unopened'),
        ]),
        ...(radio.items || []).map((a) => [
          'Bluetooth LE',
          a.name,
          (a.level === 127 ? 'RSSI unavailable' : a.level + ' dBm') +
            ' · ' +
            (a.services.join(', ') || 'No service advertised'),
        ]),
        ...(s.devices96?.ads?.services || []).map((a) => [a[0], a[1], 'Bonjour · interface ' + a[2]]),
      ],
    ) +
      '<p>Bluetooth · ' +
      esc(radio.state || 'Native app required') +
      '. A port or service alone cannot establish device identity.</p>',
  )
  set96(
    'events10',
    table53(
      ['Time', 'Source', 'Change'],
      (f.events || []).map(([t, d, msg]) => [new Date(t * 1000).toLocaleString(), d, msg]),
    ),
  )
  const alarms = f.alarms || []
  $('alarmLabel10').textContent =
    'Sensor alarms · ' + alarms.filter((a) => !a[7]).length + ' active in last ' + alarms.length + ' records'
  set96(
    'alarms10',
    '<p>Acknowledging records your review. A reading must recover to clear an active condition. Removing a profile closes monitoring.</p><div class="scroll">' +
      alarms
        .map(
          ([id, uid, k, tag, reason, start, ack, end]) =>
            '<div class="spread"><span>' +
            esc(k + ' / ' + tag + ' · ' + reason) +
            '<small> · ' +
            esc(new Date(start * 1000).toLocaleString()) +
            ' · ' +
            (end ? 'Closed ' + esc(new Date(end * 1000).toLocaleString()) : 'Active') +
            '</small></span>' +
            (ack
              ? '<small>Acknowledged ' + esc(new Date(ack * 1000).toLocaleString()) + '</small>'
              : s.portable || !fieldDevices().some((d) => d.uid === uid)
                ? 'Unacknowledged'
                : '<button data-ack="' +
                  esc(k + '|' + uid + '|ack:' + id) +
                  '" onclick="send(&quot;field10&quot;,this.dataset.ack)">Acknowledge</button>') +
            '</div>',
        )
        .join('') +
      '</div>',
  )
  const h = f.history
  set96(
    'compare10',
    picked10 && fieldDevices().some(d => d.uid === selectedUID10) && h?.key === picked10 && h.device === selected10
      ? '<h2>What changed on this controller?</h2><p>Median of the latest 5 minutes compared with the preceding 20. A dash indicates zero baseline variation. Association does not prove cause.</p>' +
          (h.changes?.length
            ? table53(
                ['Sensor', 'Baseline', 'Recent', 'Samples', 'Shift / MAD'],
                h.changes.map(([k, u, a, b, n, m, z]) => [
                  k,
                  a + ' ' + u,
                  b + ' ' + u,
                  n + ' → ' + m,
                  z ?? '—',
                ]),
              )
            : '<p>Waiting for enough samples across both windows.</p>')
      : '',
  )
  const device = fieldDevices().find((d) => d.id === selected10 && d.uid === selectedUID10),
    sensor = device?.rows?.find((r) => r.id === picked10)
  set96(
    'history10',
    sensor
      ? '<div class="spread"><h2>' +
          esc(selected10) +
          ' / ' +
          esc(picked10) +
          '</h2><button onclick="showDevice10(\'\')">Clear selection</button></div><p>' +
          esc(sensor.bus) +
          ' · ' +
          esc(state10(device, sensor)) +
          ' · ' +
          (sensor.limits
            ? 'Range ' + esc(sensor.limits.join(' – ')) + ' ' + esc(sensor.unit)
            : 'No limits configured') +
          ' · Last report ' +
          stamp(sensor.ts) +
          '</p>' +
          (h?.key === picked10 && h.device === selected10
            ? table53(
                ['Recorded', 'Measurement', 'Assessment'],
                h.points
                  .slice()
                  .reverse()
                  .map(([t, v, u, a]) => [new Date(t * 1000).toLocaleString(), v + ' ' + u, a]),
              )
            : 'Waiting for local history…')
      : '',
  )
}

let zone96 = '',
  filter96 = 0,
  page96 = 0,
  rows96 = [],
  sources96 = []
const traces96 = new Map()
function scope96(i) {
  page96 = 0
  filter96 = i
  sensors95()
}
function network96() {
  const ip = s.devices96?.ip
  go('network')
  jump90(0)
  if (ip && s.network90?.live?.rows?.some((x) => x.ip === ip)) select93(ip)
  else {
    $('find90').value = ''
    $('lens90').selectedIndex = 0
    selected90 = ''
    draw90(true)
  }
}
function set96(id, html) {
  const e = $(id)
  if (e._content96 === html || e.matches(':active')) return
  const marker = e.contains(document.activeElement) ? document.activeElement.dataset.focus96 : null
  e.innerHTML = html
  e._content96 = html
  if (marker)
    Array.from(e.querySelectorAll('button'))
      .find((x) => x.dataset.focus96 === marker)
      ?.focus({ preventScroll: true })
}
function trace96(r) {
  const data = traces96.get(r.id) || []
  if (!r.live || data.length < 2 || data.at(-1)[0] - data[0][0] < 12)
    return '<small>' + (r.live && r.unit && Number.isFinite(Number(r.v)) ? 'Collecting…' : '—') + '</small>'
  const lo = Math.min(...data.map((a) => a[1])),
    hi = Math.max(...data.map((a) => a[1]))
  // Preserve the controller's hysteresis decision at each sample. Raw units alone imply no limit.
  const paths = new Map()
  let prev, tip
  for (const [t, n, state] of data) {
    const tone = state === 'In range' ? 'var(--ok101)' :
      state === 'High' || state === 'Low' ? 'var(--warm101)' :
      state === 'Observed' ? 'var(--info102)' : 'var(--note102)'
    const x = 100 - (s.ts - t) / 3, y = hi === lo ? 16 : 29 - (26 * (n - lo)) / (hi - lo)
    const point = x + ' ' + y
    if (prev && t > prev.t && t - prev.t <= r.ttl)
      paths.set(tone, (paths.get(tone) || '') + 'M' + prev.point + 'L' + point)
    prev = {t, point}
    tip = '<circle cx="' + x + '" cy="' + y + '" r="2" fill="' + tone + '"/>'
  }
  return (
    '<svg class="trend96" viewBox="0 0 100 32" preserveAspectRatio="none" role="img" aria-label="Five-minute range ' +
    esc(lo) +
    ' to ' +
    esc(hi) +
    '"><title>' +
    esc(lo) +
    ' – ' +
    esc(hi) +
    ' ' +
    esc(r.unit) +
    '</title>' +
    [...paths].map(([tone, d]) => '<path d="' + d + '" style="stroke:' + tone +
      '" fill="none" stroke-width="1.5" vector-effect="non-scaling-stroke"/>').join('') + tip + '</svg>'
  )
}
function collect96() {
  const q = s.fabric?.sensors || {},
    dev = s.devices96 || {},
    rows = []
  function add(kind, zone, k, v, unit, t, ttl, control = false, state = 'Observed', uid = '') {
    const id = JSON.stringify([kind, zone, k, unit, uid]),
      live = fresh95(t, ttl) && !['unknown', 'unavailable'].includes(v)
    const r = { id, kind, zone, k, v, unit, t, ttl, live, control }
    rows.push(r)
    if (live && unit && v != null && typeof v !== 'boolean' && Number.isFinite(Number(v)) && String(v).trim() !== '') {
      let a = traces96.get(id) || []
      if (a.at(-1)?.[0] > t) a = []
      if (!a.length || a.at(-1)[0] < t) a.push([t, Number(v), state])
      traces96.set(id, a.filter((x) => x[0] >= s.ts - 300).slice(-151))
    }
  }
  for (const d of fieldDevices())
    for (const r of d.rows || []) {
      add(
        'iot',
        'Node · ' + d.id,
        r.id,
        r.value,
        r.unit,
        r.ts,
        state10(d) === 'Connected' && Number.isFinite(r.ttl) ? r.ttl : -1,
        false, state10(d, r), d.uid,
      )
      const a = rows.at(-1)
      a.state = state10(d, r)
      a.live = a.live && state10(d) === 'Connected' && Number.isFinite(r.ttl)
      a.issue = !['In range', 'Observed'].includes(a.state)
    }
  for (const [k, v, u, t, ttl, z] of s.iot95?.rows || [])
    add('iot', 'Import · ' + (z || 'Local'), k, v, u, t, ttl)
  for (const [k, v, u, group] of dev.entities || [])
    add(
      'network',
      'Hub · ' + dev.host,
      k,
      v,
      u,
      dev.ts,
      dev.online ? 45 : -1,
      !group && !u && k.startsWith('light.') && k !== 'light.all' && ['on', 'off'].includes(v),
    )
  const present = new Set(rows.map((r) => r.id))
  for (const k of traces96.keys()) if (!present.has(k)) traces96.delete(k)
  rows96 = rows
}
function choose96(i) {
  zone96 = sources96[i][0]
  page96 = 0
  sensors95()
}
function sensors95() {
  fieldView10()
  const dev = s.devices96 || {},
    ads = dev.ads || {},
    groups = new Map([['', ['iot', rows96.length]]])
  for (const r of rows96) {
    if (!groups.has(r.zone)) groups.set(r.zone, [r.kind, 0])
    groups.get(r.zone)[1]++
  }
  sources96 = [...groups]
  set96(
    'zones96',
    sources96
      .map(
        ([name, [kind, count]], i) =>
          '<button data-focus96="' +
          esc(name || 'all') +
          '" aria-pressed="' +
          (zone96 === name) +
          '" onclick="choose96(' +
          i +
          ')">' +
          icon(kind) +
          '<span>' +
          esc(name || 'All sources') +
          '</span><small>' +
          count +
          '</small></button>',
      )
      .join(''),
  )
  const services = ads.services || []
  const known = fieldDevices()
  $('external150').textContent = [
    s.field10?.devices ? known.length + ' controllers' : 'Controller inventory unavailable',
    s.field10?.devices ? known.filter(d => state10(d) === 'Connected').length + ' confirmed connected' : '',
    ads.error ? 'Discovery unavailable' : ads.at ? services.length + ' service announcements' : 'Discovery pending'
  ].filter(Boolean).join(' · ')
  set96(
    'ads96',
    '<small>' +
      (ads.error
        ? 'Discovery unavailable'
        : ads.at
          ? 'Bonjour · ' + stamp(ads.at)
          : s.portable
            ? 'Desktop required'
            : 'Listening…') +
      '</small>' +
      (services.length
        ? services
            .map(
              ([type, name, idx]) =>
                '<p><b>' +
                esc(type) +
                '</b><small>' +
                esc(name) +
                ' · Interface ' +
                esc(idx) +
                '</small></p>',
            )
            .join('')
        : '<p>No supported services reported</p>') +
      '<small>Advertisements only · unverified</small>',
  )
  $('zone96').textContent = zone96 || 'All sources'
  $('map96').textContent =
    dev.ip && s.network90?.live?.rows?.some((x) => x.ip === dev.ip) ? 'Locate hub ↗' : 'Network map ↗'
  $('pair96').textContent = dev.busy ? 'Working…' : dev.host ? 'Hub connected' : 'Connect hub'
  $('pair96').disabled = !!(s.portable || dev.busy || dev.host || !s.devices96)
  const hubControls = $('hubSession150')
  if (hubControls.dataset.host !== String(dev.host || '')) {
    hubControls.open = false
    hubControls.dataset.host = String(dev.host || '')
  }
  hubControls.hidden = !dev.host || !!s.portable
  $('disconnect150').disabled = !!(dev.busy || hubControls.hidden)
  $('status96').textContent =
    (s.iot95?.error ? 'Invalid local export. ' : '') + (dev.note || 'Home Assistant optional')
  $('when96').textContent = dev.host ? 'Hub checked ' + stamp(dev.ts) : 'Local observations'
  const term = $('filter95').value.toLowerCase().trim()
  const list = rows96.filter(
    (r) =>
      (!zone96 || r.zone === zone96) &&
      (!filter96 || (filter96 === 1 ? !r.live || r.issue : r.control)) &&
      (r.zone + ' ' + r.k + ' ' + r.unit + ' ' + r.v).toLowerCase().includes(term),
  )
  const count = list.length,
    pages = Math.max(1, Math.ceil(count / 40))
  page96 = Math.max(0, Math.min(page96, pages - 1))
  $('count96').textContent =
    count + ' readings  /  ' + list.filter((r) => !r.live || r.issue).length + ' need attention'
  ;[...$('tabs96').children].forEach((b, i) => b.setAttribute('aria-pressed', String(filter96 === i)))
  $('pages96').hidden = pages === 1
  $('pages96').firstElementChild.disabled = !page96
  $('pages96').lastElementChild.disabled = page96 === pages - 1
  $('position96').textContent = page96 + 1 + ' / ' + pages
  const html = list
    .slice(page96 * 40, page96 * 40 + 40)
    .map((r) => {
      const parts = r.k.split(' · '),
        label = parts.at(-1),
        context = parts.slice(0, -1).join(' · ')
      const glyph = r.control
        ? 'bulb96'
        : r.unit === '°C'
          ? 'thermo96'
          : r.k.startsWith('lock.')
            ? 'lock96'
            : r.kind
      const action =
        r.control &&
        r.live &&
        !s.portable &&
        !target90 &&
        !dev.busy &&
        /^[a-f0-9]{32}$/.test(dev.session) &&
        /^light\.[a-z0-9_]+$/.test(r.k)
          ? '<button data-focus96="' +
            esc(r.k) +
            "\" onclick=\"send('light96','" +
            dev.session +
            '|' +
            r.k +
            '|' +
            r.v +
            '|' +
            (r.v === 'on' ? 'off' : 'on') +
            '\')">Turn ' +
            (r.v === 'on' ? 'off' : 'on') +
            '</button>'
          : ''
      return (
        '<div class="line96 item96"><div class="identity96">' +
        icon(glyph) +
        '<div>' +
        esc(label) +
        '<small>' +
        esc([r.zone, context].filter(Boolean).join(' / ')) +
        '</small></div></div><div>' +
        trace96(r) +
        '</div><strong>' +
        esc(r.v) +
        ' ' +
        esc(r.unit) +
        '</strong><div class="' +
        (r.live && !r.issue ? 'current96' : 'late96') +
        '">' +
        (action ||
          esc(r.state || '') ||
          (r.live ? 'Live' : ['unknown', 'unavailable'].includes(r.v) ? 'Unavailable' : 'Stale')) +
        '<small>' +
        stamp(r.t) +
        '</small></div></div>'
      )
    })
    .join('')
  set96(
    'iot95',
    html
      ? '<div class="line96 columns96"><span>Device / sensor</span><span>5 min trend</span><span>Reported</span><span>State</span></div>' +
          html
      : '<div class="empty96">' +
          (filter96 === 2
            ? 'No eligible lights in this selection. Connect a hub and choose All sources.'
            : 'No matching readings. Check the source and filters.') +
          '</div>',
  )
}
