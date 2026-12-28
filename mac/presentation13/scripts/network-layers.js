function switchReading90(v) {
  if (!v || !Number.isSafeInteger(v.ports) || v.ports < 0 || (!v.ports && !v.portObserved))
    return 'No port telemetry'
  return v.ports + (v.ports === 1 ? ' port' : ' ports') +
    (target90 ? ' · replay' : !fresh95(v.ts, 30) ? ' · stale' : '')
}
function layer91(i) {
  hub92 = -1
  edge92 = -1
  exact120 = null
  $('find90').value = ''
  $('lens90').selectedIndex = i
  selected90 = ''
  page90 = 0
  draw90(true)
}
function view91(v) {
  const r = v?.router,
    a = v?.audit91 || {},
    f = (x) => (x == null ? '—' : (x / 1e6).toFixed(2) + ' Mbps')
  const btn = (k, action, title, body) =>
    '<button onclick="' +
    action +
    '">' +
    icon91(k) +
    '<div><strong>' +
    esc(title) +
    '</strong>' +
    body +
    '</div></button>'
  const count = (i) => r?.counts?.[i] ?? '—'
  const u = v?.access91 || {},
    profile = u.profile,
    provider = r
      ? 'Starlink · satellite'
      : profile
        ? profile.provider + ' · ' + profile.medium
        : 'Provider unknown'
  const tunnel = (x) => /^(utun|tun|tap|ppp|ipsec|wg)\d+$/.test(x)
  const flags = [
    v?.route ? (tunnel(v.route) ? 'Tunnel route ' : 'Default ') + v.route : 'Route unknown',
    u.vpn == null ? 'VPN unknown' : u.vpn + ' connected VPN services',
    u.proxy == null
      ? 'Proxy unknown'
      : u.proxy.length
        ? 'Proxy · ' + u.proxy.join(', ')
        : 'No system proxy enabled',
    u.tor == null ? 'Tor unknown' : u.tor ? 'Tor process seen' : 'No named Tor process',
    u.tunnels == null ? 'Tunnel inventory unavailable' : u.tunnels + ' tunnel interfaces',
  ]
  const old = $('access91').querySelector('details')?.open
  $('access91').innerHTML =
    '<details ' +
    (old ? 'open' : '') +
    '><summary onclick="event.stopPropagation()"><b>' +
    esc(provider) +
    '</b>　·　' +
    esc(r ? 'Router telemetry' : profile ? 'Configured profile' : 'No provider feed') +
    '　·　Mac path evidence</summary><p>' +
    esc(u.ts ? new Date(u.ts * 1000).toLocaleTimeString() : 'Waiting') +
    ' · ' +
    esc(profile && !r ? profile.model : '') +
    ' VPN counts cover connected macOS network services only. Proxy settings indicate configuration. Tunnel interfaces may be idle. Process names cannot confirm Tor routing. Application-specific routes and other devices require their own telemetry.</p></details><div class="pathTokens">' +
    flags.map((x) => '<span>' + esc(x) + '</span>').join('') +
    '</div>'
  $('route91').innerHTML =
    btn(
      'wan',
      "$('outside91').open=true;$('outside91').scrollIntoView({block:'center'})",
      provider,
      '<span>Service provider</span><span>External flows ↗</span>',
    ) +
    btn(
      'router',
      'layer91(8)',
      r ? 'Router · ' + r.model : 'Gateway',
      '<span>' +
        esc(v?.gateway || 'No route') +
        '</span><span>' +
        esc(r?.firmware || 'Firmware unknown') +
        '</span><span>' +
        esc(r?.uptime != null ? Math.floor(r.uptime / 3600) + ' h online · ' : '') +
        esc(r?.latency != null ? r.latency + ' ms · PoP' : 'Latency unavailable') +
        '</span>',
    ) +
    btn(
      'ports',
      "$('links82').scrollIntoView({block:'center'})",
      'Switches',
      '<span>' +
        esc(switchReading90(v)) +
        '</span><span>Inspect paths ↗</span>',
    )
  const audits = ['files', 'smb'].filter((k) => a[k]).length
  const filter = $('lens90').selectedIndex
  const oldFocus = Array.from($('media91').children).indexOf(document.activeElement)
  const media = mapMedia.map((name, i) => {
    const mapped = (v?.rows || []).filter((row) => row.radio91?.medium === name).length
    const reported = Number.isSafeInteger(count(i)) ? count(i) : '—'
    const detail =
      '<span>' +
      reported +
      ' reported · ' +
      (r ? mapped : '—') +
      ' mapped</span>' +
      (target90 ? '<span>Replay</span>' : r && s.ts - r.ts > 30 ? '<span>Last known</span>' : '')
    return btn(i ? 'wifi' : 'wire', 'layer91(' + (5 + i) + ')', name, detail)
  })
  const wireless = (v?.rows || []).filter(wireless13)
  const unplaced = wireless.filter(operatorWifi13).length
  const wirelessInfo = v?.ts
    ? '<span>' + wireless.length + ' addresses · ' + unplaced + ' without band</span>'
    : '<span>Waiting for data</span>'
  $('media91').innerHTML =
    media.join('') +
    btn('log', 'layer91(3)', 'NAS audit', '<span>' + audits + ' / 2 feeds</span>') +
    btn('wifi', 'layer91(10)', 'Wireless devices', wirelessInfo) +
    btn(
      'printer',
      'layer91(11)',
      'Printers',
      '<span>' +
        (v?.printerAt
          ? (v.rows || []).filter((n) => n.printer).length + ' service addresses'
          : 'Awaiting discovery') +
        '</span>',
    )
  Array.from($('media91').children).forEach((button, index) => {
    button.setAttribute('aria-pressed', String(filter === [5, 6, 7, 3, 10, 11][index]))
    if (index === oldFocus) button.focus({ preventScroll: true })
  })
  showBandEvidence(v, mapMedia[filter - 5])
  const stats = Object.entries(a).map(
    ([k, q]) =>
      (k === 'files' ? 'Uploads' : 'SMB events') +
      ' ' +
      q.count +
      ' at ' +
      new Date(q.ts * 1000).toLocaleTimeString() +
      (q.limited ? ' · bounded log window' : ''),
  )
  $('explain91').textContent = [
    r
      ? 'Terminal ↓ received / ↑ sent · ' +
        new Date(r.ts * 1000).toLocaleTimeString() +
        ' · ' +
        (r.match
          ? 'Association totals agree'
          : 'Counts differ · ' + (r.detail || []).join(' / ') + ' listed') +
        (r.conflicts ? ' · ambiguous IPs ' + r.conflicts : '') +
        (r.missing ? ' · no IP ' + r.missing : '')
      : 'Router feed unavailable',
    ...stats,
    stats.length ? 'Audit window ≤5 min per source' : '',
  ]
    .filter(Boolean)
    .join('   /   ')
  mount84('external91', flowTable91(v?.apps91, 'External', '', !!target90))
}
