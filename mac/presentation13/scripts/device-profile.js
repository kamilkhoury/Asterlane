function identity92(v, n) {
  if (n.ip === 'Unattributed') return 'Source missing'
  if (v.profiles92?.interfaces?.[n.ip])
    return (
      'This Mac · ' +
      ({ Wired: 'Ethernet', '5 GHz': 'Wi-Fi', '2.4 GHz': 'Wi-Fi' }[n.radio91?.medium] ||
        v.profiles92.interfaces[n.ip])
    )
  if (n.ip === v.gateway) return v.router ? 'Starlink · router' : 'Default gateway'
  if (n.via.includes('NAS endpoint'))
    return (v.profiles92?.storage?.[0]?.name || n.name || 'Storage endpoint') + ' · NAS'
  if (n.printer?.title) return printerName13(n.printer)
  if (n.identity93?.title) return n.identity93.title
  return n.name === 'Mac' ? 'Mac · reported name' : n.name || n.ip
}
function profile92(v, n, j) {
  const p = v.profiles92 || {},
    r = v.router || {},
    h = p.host || {},
    a = p.interfaces || {},
    rad = n?.radio91 || {},
    out = []
  const put = (k, x) => {
    if (x != null && x !== '') out.push('<div><dt>' + esc(k) + '</dt><dd>' + esc(String(x)) + '</dd></div>')
  }
  if (j === 3 || n?.ip === 'Unattributed') {
    put('Category', j === 3 ? 'Evidence index' : 'NAS events without a source address')
    put(
      'Meaning',
      j === 3
        ? 'Cache and log records without a measured link. This group is not hardware.'
        : 'The service omitted the source address. Multiple devices can appear here. A nearby connection cannot identify the sender.',
    )
    if (n) put('Events', n.events.length)
  } else {
    if (n) {
      put('Address', n.ip)
      put('Reported name', n.name)
      put('Link', rad.medium)
      put('NIC prefix', rad.vendor)
    }
    if (n?.printer) {
      const service = n.printer
      put('Printer service', service.title)
      put('Service host', service.host)
      put('Printing protocols', service.services?.join(' · '))
      put('Service port', service.port)
      put('Matching queue', service.queue)
      put('Observed', service.ts && new Date(service.ts * 1000).toLocaleString())
      put('Neighbor vendor', service.neighborVendor)
      if (service.wireless)
        put(
          'Operator note',
          rad.medium === 'Wired' ? 'Wi-Fi · conflicts with wired router record' : 'Wi-Fi · user confirmed',
        )
      if (service.wireless && !knownLink13(n)) put('Radio band', 'No matching router address')
      else if (!rad.medium)
        put(
          'Connection',
          'Unconfirmed. A network adapter vendor or printer queue cannot establish the radio band.',
        )
    }
    const i = n?.identity93
    if (i) {
      put('Confidence', levels93[i.rank] + ' · ' + i.rank + '/3')
      put('Basis', i.evidence.join(' · '))
      put('Model ID', i.model)
      put('Bonjour', i.services.join(' · '))
      put('Activity', i.jobs.join(' · '))
      if (i.first) put('First seen', new Date(i.first * 1000).toLocaleString())
      put('Last address', i.previous)
      if (n.portConflict) put('Warning', 'Conflicting switch evidence')
      for (const p of n.ports93 || [])
        put(
          n.portConflict ? 'Conflict' : p.role,
          [p.switch, p.port, p.state, p.speed ? p.speed + ' Mbps' : '', p.peer].filter(Boolean).join(' · '),
        )
    }
    if (j === 0 || a[n?.ip]) {
      put('Role', 'Computer running Asterlane')
      put('Hardware', h.model?.join(' · ') || 'Unavailable')
      put('CPU threads', h.cores)
      put('GPU cores', h.gpu)
      if (h.ram) put('Memory', (h.ram / 1073741824).toFixed(1) + ' GiB')
      for (const row of v.rows.filter((x) => a[x.ip]))
        put(a[row.ip], [row.ip, row.name, row.radio91?.medium].filter(Boolean).join(' · '))
      put('Source', 'Local interfaces and system inventory')
    } else if (j === 1 || n?.via.includes('NAS endpoint')) {
      put('Role', 'Network storage')
      const m = p.storage?.[0]
      if (m) {
        for (const [k, label] of Object.entries({
          name: 'Host',
          model: 'Model',
          board: 'Board',
          cpu: 'Processor',
          ram: 'Memory',
          ramGiB: 'Visible GiB',
          link: 'Interface',
          health: 'Health',
        }))
          put(label, m[k])
        for (const [k, val] of Object.entries(m.sensors || {})) put(k, val + ' °C')
        put('Storage feed', Number.isFinite(m.ts) && m.ts > 0 ? new Date(m.ts * 1000).toLocaleString() : 'Time unavailable')
      } else put('Hardware', 'No recent matching storage profile')
    } else if (j === 2 || n?.ip === v.gateway) {
      put('Gateway', v.gateway)
      put('Router', v.router ? 'Starlink ' + (r.model || '') : 'Model unavailable')
      put('Firmware', r.firmware)
      put('Local route', v.route)
      put('Clients', r.detail && r.detail.join(' / ') + ' · wired / 2.4 / 5 GHz')
      put('Downstream', mb92(r.down))
      put('Upstream', mb92(r.up))
    } else {
      if (!n?.identity93?.title) put('Identity', 'Model and owner unverified')
      put(
        'Evidence',
        rad.medium
          ? 'Router client record. A nickname or adapter registration cannot establish device identity.'
          : 'Only the listed observations are available.',
      )
    }
  }
  return '<dl class="facts92">' + out.join('') + '</dl>'
}
