let hub92 = -1
let selected94 = '',
  mode94 = 'paths',
  detail94 = '',
  view94 = null
function draw94(v) {
  view94 = v
  const box = $('fabric94'),
    g = v?.fabric94,
    ns = g?.nets || [],
    out = $('body94')
  if (!ns.length) {
    box.hidden = !g
    $('head94').textContent = g?.issues?.join(' · ') || 'No interfaces observed'
    out.textContent = ''
    return
  }
  box.hidden = false
  const n = ns.find((x) => x.id === selected94) || ns.find((x) => x.id === g.primary) || ns[0]
  const active = n.id === g.primary,
    local = n.interfaces.length > 0,
    portlist = n.panels.flatMap((x) => x.ports)
  const cost = n.interfaces.some((x) => x.expensive || x.constrained),
    tether = n.interfaces.some((x) => x.tether)
  const state = target90
    ? 'REPLAY'
    : s.ts - g.ts > 35
      ? 'STALE'
      : active
        ? 'DEFAULT ROUTE'
        : local
          ? 'LOCAL LINK'
          : n.fresh
            ? 'REPORTED'
            : 'DECLARED'
  const at = (t) => new Date(t * 1000).toLocaleString()
  const pair = (label, value) =>
    '<div><small>' + esc(label) + '</small><strong>' + esc(String(value ?? 'Unknown')) + '</strong></div>'
  const pill = (label, tone = '') => '<span class="pill94 ' + tone + '">' + esc(label) + '</span>'
  const tab = (id, label) =>
    '<button data-mode94="' + id + '" aria-pressed="' + (id === mode94) + '">' + esc(label) + '</button>'
  const pick = (x, word) =>
    '<button class="net94" data-net94="' +
    esc(x.id) +
    '" aria-pressed="' +
    (x === n) +
    '">' +
    esc(word) +
    '</button>'
  const address = (ip) =>
    n.legacy && v.rows.some((r) => r.ip === ip)
      ? '<button data-host94="' + esc(ip) + '">' + esc(ip) + ' ↗</button>'
      : esc(ip)
  const old = out.scrollTop,
    position = $('rail94')?.scrollLeft || 0
  const focus = document.activeElement?.closest('#fabric94 button')
  const key = focus ? JSON.stringify(focus.dataset) : ''
  $('scopeNote94').hidden = !!n.legacy
  $('head94').textContent =
    ns.length +
    ' network' +
    (ns.length === 1 ? '' : 's') +
    '   /   ' +
    n.name +
    '   ·   ' +
    (tether
      ? 'Hotspot'
      : cost
        ? 'Check data cost'
        : n.interfaces.map((x) => x.kind).join(' + ') || n.site || n.kind) +
    '   ·   ' +
    state
  let html =
    '<div id="rail94"><button data-net94="" aria-pressed="' +
    !selected94 +
    '">Follow route</button>' +
    ns.map((x) => pick(x, (x.id === g.primary ? '● ' : '') + x.name + ' · ' + x.id.slice(-6))).join('') +
    '</div>'
  html +=
    '<div class="band94">' +
    pair('Site / network', n.site + ' · ' + n.name) +
    pair('Gateway', n.gateway || 'Unknown') +
    pair('Provider', n.provider || 'Unverified') +
    pair('VLAN', n.vlan || 'Unknown') +
    pair('Addresses', n.devices.length) +
    '</div>'
  html +=
    '<div class="tools94">' +
    tab('paths', 'Paths') +
    tab('ports', 'Ports · ' + portlist.length) +
    tab('devices', 'Clients · ' + n.devices.length) +
    tab('changes', 'History') +
    '</div>'
  if (mode94 === 'paths') {
    html +=
      '<div class="track94"><div class="origin94">' +
      pill(state, active ? 'cyan' : '') +
      '<b>' +
      esc(n.kind || n.name) +
      '</b><small>' +
      esc(n.cidrs.join(' / ')) +
      '</small></div><div class="lanes94">'
    for (const a of n.interfaces) {
      const bytes = (x) =>
        x >= 1e9
          ? (x / 1e9).toFixed(2) + ' GB'
          : x >= 1e6
            ? (x / 1e6).toFixed(2) + ' MB'
            : x >= 1e3
              ? (x / 1e3).toFixed(1) + ' KB'
              : x + ' B'
      const usage = a.used
        ? 'Interface ↓ ' +
          bytes(a.used[0]) +
          ' ↑ ' +
          bytes(a.used[1]) +
          ' since ' +
          new Date(a.since * 1000).toLocaleTimeString() +
          ' · includes LAN'
        : ''
      const tariff = a.constrained
        ? 'Low Data Mode'
        : a.expensive
          ? 'Metered indication'
          : a.expensive === false
            ? 'No cost flag'
            : 'Cost unknown'
      html +=
        '<div class="hop94">' +
        pill(a.tether ? 'Hotspot / tether' : a.kind, a.tether || a.expensive ? 'gold' : 'cyan') +
        '<b>' +
        esc(a.iface) +
        ' · ' +
        esc(a.address) +
        '</b>' +
        pill(!a.active ? 'Inactive' : a.primary ? 'Default' : 'Alternate') +
        '<small>' +
        esc(
          [a.speed ? a.speed + ' Mbps' : '', a.duplex, tariff, a.capture, usage].filter(Boolean).join(' · '),
        ) +
        '</small></div>'
    }
    for (const edge of g.links.filter((x) => [x.a, x.b].includes(n.id))) {
      const other = ns.find((x) => x.id === (edge.a === n.id ? edge.b : edge.a))
      if (!other) continue
      html +=
        '<div class="hop94">' +
        pill(edge.kind) +
        ' ' +
        pick(other, (edge.direction === 'both' ? '↔ ' : edge.a === n.id ? '→ ' : '← ') + other.name) +
        pill(edge.state, edge.state === 'up' ? 'cyan' : 'gold') +
        '<small>' +
        esc(
          [
            edge.speed ? edge.speed + ' Mbps' : '',
            edge.latency != null ? edge.latency + ' ms' : '',
            edge.source,
          ]
            .filter(Boolean)
            .join(' · '),
        ) +
        '</small></div>'
    }
    if (!local && !g.links.some((x) => x.a === n.id || x.b === n.id))
      html += '<small>Inter-network path unknown</small>'
    html += '</div></div>'
    if (n.panels.length)
      html +=
        '<p>' +
        n.panels.map((sw) => pill(sw.name + ' · ' + sw.ports.length + ' ports · ' + sw.kind)).join(' ') +
        '</p>'
    for (const x of n.evidence) html += '<p>' + esc(x.join(' · ')) + '</p>'
    if (n.gap)
      html +=
        '<div class="hint94">Ethernet link detected · Physical switch and port unverified. No current neighbor advertisement or switch export.</div>'
    if (cost || tether)
      html +=
        '<div class="hint94">Check your data plan. A metered indication alone does not identify a phone. Asterlane will not pause active transfers.</div>'
    html +=
      '<small>' +
      esc(n.source) +
      ' · Scope ' +
      esc(n.id) +
      ' · ' +
      esc(n.ts ? at(n.ts) : 'No sample time') +
      '</small>'
  } else if (mode94 === 'ports') {
    if (!n.panels.length)
      html +=
        '<p>No fresh port table. Connect a controller export or a read-only SNMPv3 profile on the trusted Ethernet network.</p>'
    let idx = 0,
      detail = ''
    for (const sw of n.panels) {
      html +=
        '<div class="switch94"><b>' +
        esc(sw.name) +
        '</b> ' +
        pill(sw.kind) +
        ' <small>' +
        esc(sw.source + ' · ' + at(sw.ts)) +
        '</small><div class="bank94">'
      for (const p of sw.ports) {
        const id = JSON.stringify([n.id, sw.name, p.port])
        const status = p.issues.length ? 'review' : p.state === 'up' ? 'up' : 'off'
        html +=
          '<button data-jack94="' +
          idx++ +
          '" class="' +
          status +
          '" aria-pressed="' +
          (id === detail94) +
          '"><svg viewBox="0 0 40 28" aria-hidden="true"><path d="M2 2h36v18h-9v6H11v-6H2Z M9 5v6m5-6v6m6-6v6m6-6v6m5-6v6"/></svg><b>' +
          esc(p.port) +
          '</b><small>' +
          esc(p.state + (p.issues.length ? ' !' : '')) +
          '</small></button>'
        if (id === detail94) {
          detail =
            '<h3>' +
            esc(sw.name + ' / ' + p.port) +
            ' ' +
            pill(p.role, p.role === 'Conflict' ? 'gold' : 'cyan') +
            '</h3><div class="band94">' +
            pair('Speed', p.speed ? p.speed + ' Mbps' : 'Unknown') +
            pair('VLAN', p.vlan || 'Unknown') +
            pair('Cable test', p.cable || 'Unavailable') +
            pair('Errors', p.errors) +
            pair('PoE', p.poe == null ? null : p.poe + ' W') +
            pair('Receive', p.rx == null ? null : p.rx + ' B/s') +
            pair('Transmit', p.tx == null ? null : p.tx + ' B/s') +
            pair('Learned', p.learned) +
            pair('Neighbor', p.peer || 'Unknown') +
            '</div><div>' +
            p.clients.map(address).join(' · ') +
            '</div>' +
            p.issues.map((x) => pill(x, 'gold')).join('')
        }
      }
      html += '</div></div>'
    }
    html +=
      detail ||
      (n.panels.length
        ? '<small>Select a port. A learned address can sit behind another switch or access point.</small>'
        : '')
  } else if (mode94 === 'devices') {
    for (const [ip, name, medium] of n.devices) {
      const hits = portlist.filter((p) => p.clients.includes(ip))
      html +=
        '<div class="hop94">' +
        address(ip) +
        ' <b>' +
        esc(name || 'Unnamed') +
        '</b>' +
        pill(medium || 'Unknown') +
        '<small>' +
        esc(hits.map((p) => p.switch + ' / ' + p.port + ' · ' + p.role).join(' · ') || 'No verified port') +
        '</small></div>'
    }
    if (!n.devices.length) html += '<p>No scoped client evidence.</p>'
  } else {
    const events = (s.network90?.changed94 || []).filter((x) => x[0] <= v.ts)
    html += '<small>All networks · last 160 changes through this sample</small>'
    for (const [t, label, from, to] of events)
      html +=
        '<div class="hop94"><small>' +
        esc(at(t)) +
        '</small><b>' +
        esc(label) +
        '</b>' +
        esc(from + ' → ' + to) +
        '</div>'
    if (!events.length) html += '<p>No recorded transitions.</p>'
  }
  for (const issue of g.issues) html += '<p>' + esc(issue) + '</p>'
  out.innerHTML = html
  out.querySelectorAll('[data-net94]').forEach(
    (b) =>
      (b.onclick = () => {
        selected94 = b.dataset.net94
        detail94 = ''
        mode94 = 'paths'
        out.scrollTop = 0
        draw94(view94)
      }),
  )
  out.querySelectorAll('[data-mode94]').forEach(
    (b) =>
      (b.onclick = () => {
        mode94 = b.dataset.mode94
        out.scrollTop = 0
        draw94(view94)
      }),
  )
  out.querySelectorAll('[data-jack94]').forEach(
    (b) =>
      (b.onclick = () => {
        const p = portlist[+b.dataset.jack94]
        detail94 = JSON.stringify([n.id, p.switch, p.port])
        draw94(view94)
        out.querySelector('h3')?.scrollIntoView({ block: 'nearest' })
      }),
  )
  out.querySelectorAll('[data-host94]').forEach((b) => (b.onclick = () => select93(b.dataset.host94)))
  if (key)
    Array.from(out.querySelectorAll('button'))
      .find((b) => JSON.stringify(b.dataset) === key)
      ?.focus({ preventScroll: true })
  out.scrollTop = old
  $('rail94').scrollLeft = position
}
