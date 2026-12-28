// One observation per socket group, even when several mounts share its counters.
// Never infer a connection from the default route, preference or interface rates.
function smbView138(frame, now) {
  const data = frame?.smb138
  const unavailable = {summary: 'Unavailable', note: 'Waiting for local SMB observations.'}
  if (frame?.portable || data?.status !== 'ready' ||
      !Array.isArray(data.rows) || data.rows.length > 32 ||
      !Array.isArray(data.flows) || data.flows.length > 32 ||
      !Number.isSafeInteger(data.omitted) || data.omitted < 0 ||
      !Number.isFinite(data.ts) || !Number.isFinite(data.expires) ||
      data.ts <= 0 || data.expires <= data.ts || data.expires > data.ts + 9) return unavailable
  if (data.ts > now || !live13(frame.ts, now) || now >= data.expires)
    return {summary: 'Stale', note: 'No current socket evidence. Last sample at ' + stamp(data.ts) + '.'}

  const physical = value => typeof value === 'string' && /^en[0-9]{1,4}$/.test(value) ? value : null
  const route = typeof data.default === 'string' && /^(?:en|utun|bridge|ppp|ipsec)[0-9]{1,4}$/.test(data.default)
    ? data.default : null
  const interval = Number.isFinite(data.interval) && data.interval > 0 && data.interval <= 18 ? data.interval : null
  const groups = new Map(), paths = new Set()
  let unknown = 0
  for (const row of data.rows) {
    if (typeof row?.name !== 'string' || !row.name || row.name.length > 192) return unavailable
    if (row.state === 'unknown' || row.state === 'multiple') {
      const reason = typeof row.reason === 'string' && row.reason.length <= 80 ? row.reason : ''
      const path = row.state === 'multiple' ? 'Multiple SMB paths' : 'Path unconfirmed'
      groups.set('unknown' + unknown++, {names: [row.name], path, reason: reason.startsWith(path) ? '' : reason})
      continue
    }
    const flow = Number.isInteger(row.flow) && data.flows[row.flow]
    if (!physical(row.via) || !['Wi-Fi', 'Ethernet'].includes(row.kind) ||
        !Number.isSafeInteger(flow?.count) || flow.count < 1 ||
        !Number.isSafeInteger(flow.sockets) || flow.sockets < 1 ||
        row.state !== (flow.count > 1 ? 'shared' : 'observed')) return unavailable
    const path = row.kind + ' · ' + row.via
    const speed = Number.isFinite(row.speed) && row.speed > 0 && row.speed <= 1e6 ? row.speed : null
    paths.add(path)
    const group = groups.get(row.flow)
    if (group) {
      if (path !== group.path || speed !== group.speed || group.names.length >= flow.count) return unavailable
      group.names.push(row.name)
    } else {
      const paired = interval && [flow.rx, flow.tx].every(n => Number.isFinite(n) && n >= 0)
      groups.set(row.flow, {names: [row.name], path, speed, kind: row.kind, count: flow.count, sockets: flow.sockets,
        rx: paired ? flow.rx : null, tx: paired ? flow.tx : null})
    }
  }
  const rows = [...groups.values()]
  const summary = [
    paths.size > 1 ? paths.size + ' adapters' : [...paths][0],
    rows.length === 1 && rows[0].count > 1 ? (rows[0].sockets === 1 ? 'Shared socket' : 'Shared traffic') : '',
    unknown ? unknown + ' unconfirmed' : '',
    data.omitted ? data.omitted + ' omitted' : '',
  ].filter(Boolean).join(' · ') || 'No SMB mounts'
  return {summary, rows, interval, at: data.ts, preferred: physical(data.preferred), route}
}

function smbDetails138(view) {
  if (view.note) return '<p>' + esc(view.note) + '</p>'
  const field = (label, value) => '<div><dt>' + label + '</dt><dd>' + esc(value) + '</dd></div>'
  const info = '<dl>' + field('IPv4 default route', view.route || 'Unknown') +
    field('Ethernet available', view.preferred || 'Unconfirmed') +
    field('Local sample', stamp(view.at)) +
    field('Rate interval', view.interval ? num(view.interval, 2, ' s') : 'Unknown') + '</dl>'
  const rows = view.rows.map(row => {
    const names = row.names.map(name => '<bdi>' + esc(name) + '</bdi>').join(' · ')
    const sockets = row.sockets === 1 ? '1 socket' : row.sockets + ' sockets'
    const shared = !row.kind ? '' : '<span>' + sockets +
      (row.count > 1 ? ' shared by ' + row.count + ' mounts' : '') + '</span>'
    const rates = row.kind
      ? '<dl>' + field('Observed adapter', row.path) +
        field(row.kind === 'Wi-Fi' ? 'Wi-Fi transmit link' : 'Ethernet link', row.speed ? row.speed + ' Mbps' : 'Unknown') +
        field('Mac received', rate(row.rx, true)) + field('Mac sent', rate(row.tx, true)) + '</dl>'
      : '<p>' + esc([row.path, row.reason].filter(Boolean).join(' · ')) + '</p>'
    return '<li><div class="spread"><strong>' + names + '</strong>' + shared + '</div>' + rates + '</li>'
  }).join('')
  const wifi = view.preferred && view.rows.some(row => row.kind === 'Wi-Fi')
  return (rows ? '<ul>' + rows + '</ul>' : '') + info +
    '<p>' + (wifi ? 'Asterlane leaves this Wi-Fi session in place. ' : 'Asterlane leaves existing sessions in place. ') +
    'On the next eligible reconnect, it waits briefly for Ethernet to become the default. macOS chooses the path.</p>' +
    '<small>Rates cover SMB socket traffic. Shared rates count once. These readings cannot confirm file progress or an idle drive. A dash means the rate is unavailable.</small>'
}

const smbPanel138 = (() => {
  let inspect = false
  for (const [page, anchor] of [['storage', 'planner95'], ['network', 'sourceCoverage111']]) {
    const panel = document.createElement('details')
    panel.className = 'card smb138'
    panel.innerHTML = '<summary id="' + page + 'SMB138">SMB connections <span></span></summary><div></div>'
    panel.firstChild.onclick = event => event.stopPropagation()
    panel.ontoggle = () => { if (panel.open) refresh() }
    $(anchor).after(panel)
  }
  const current = () => smbView138(s, Date.now() / 1000)
  function compactText() {
    const view = current()
    return view.summary + (view.route ? '\nIPv4 default · ' + view.route : '') + '\u00a0↗'
  }
  function refresh() {
    if (!s) return
    if (compact) {
      if (miniPage !== 2) return
      const label = $('miniBody').querySelector('[data-key="smb138"] b')
      if (label) {
        const value = compactText()
        if (label.textContent !== value) label.textContent = value
      }
      return
    }
    if (tab !== 'storage') inspect = false
    if (tab !== 'storage' && tab !== 'network') return
    const summary = $(tab + 'SMB138'), panel = summary.parentElement, body = summary.nextElementSibling
    panel.hidden = !!s.portable
    if (panel.hidden) {
      inspect = false
      return
    }
    const view = current()
    if (summary.lastChild.textContent !== view.summary) summary.lastChild.textContent = view.summary
    const observed = view.rows?.some(row => row.kind) ? 'yes' : 'no'
    if (summary.dataset.observed !== observed) summary.dataset.observed = observed
    if (inspect) {
      inspect = false
      inspectSection(summary.id)
    }
    if (panel.open) {
      const html = smbDetails138(view)
      if (body.dataset.render !== html) updateLiveRegion(body, html)
    }
  }
  return {
    refresh,
    open() {
      inspect = true
      go('storage')
    },
    peek() {
      return s.portable ? '' :
        '<button class="peek" data-key="smb138" onclick="smbPanel138.open()">SMB path<b>' +
        esc(compactText()) + '</b></button>'
    }
  }
})()
