function flowTable91(a, cat, word, replay = false) {
  if (!a?.ts) return '<p>No current process counters.</p>'
  const pretty = (n) => n.toLocaleString() + ' B/s'
  const rows = a.rows.filter(
    (x) => (!cat || x[3] === cat || x[8] === cat) && x.join(' ').toLowerCase().includes(word),
  )
  return (
    '<p>' +
    esc(new Date(a.ts * 1000).toLocaleTimeString()) +
    '　·　' +
    esc(a.seconds) +
    ' s sample　·　' +
    rows.length +
    ' flows' +
    (a.rows.length === 256 ? '　·　top 256' : '') +
    '</p>' +
    (rows.length
      ? '<table><thead><tr><th>Process</th><th>Remote</th><th>↓ Received</th><th>↑ Sent</th><th>Local</th></tr></thead><tbody>' +
        rows
          .map(
            ([pid, app, exe, kind, peer, rx, tx, proto, scope, local, iface]) => {
              const d = s.downloads85 || {}
              const birth = !replay && d.inbound?.ts === a.ts ? d.inbound.births?.[pid] : null
              return flowRow119({pid, app, birth, ts:a.ts, ip:local, via:iface, remote:peer,
                rx, tx, proto, kind, replay}) + '<td><b>' +
              flowLink119('process', app) +
              '</b><small>' +
              esc((exe !== app ? exe + ' · ' : '') + kind + ' · PID ' + Number(pid)) +
              '</small></td><td>' +
              flowLink119('remote', peer) +
              '<small>' +
              esc(scope + ' · ' + proto) +
              '</small></td><td class="down91">' +
              pretty(rx) +
              '</td><td class="up91">' +
              pretty(tx) +
              '</td><td>' +
              flowLink119('ip', local) +
              '<small>' +
              esc(iface || 'Interface unknown') +
              '</small></td></tr>'
            },
          )
          .join('') +
        '</tbody></table>'
      : '<p>No matching active flows in this sample.</p>')
  )
}
function app91() {
  if (tab !== 'downloads') return
  const a = s.network90?.current91
  const box = $('flows91'),
    k = [a?.ts, $('kind91').value, $('find85').value].join('|')
  if (box.dataset.last === k) return
  box.dataset.last = k
  const top = box.scrollTop,
    left = box.scrollLeft
  mount84('flows91', flowTable91(a, $('kind91').value, $('find85').value.toLowerCase().trim()))
  box.scrollTop = top
  box.scrollLeft = left
}

// Carry only the displayed observation. A PID or an address alone is not a stable identity.
let route119 = null, routing119 = false
function key119(x) {
  return JSON.stringify([x.pid, x.birth, x.app, x.ip, x.remote, x.via, x.proto, x.sockets, !!x.replay])
}
function flowRow119(x) {
  return '<tr data-key="' + esc(key119(x)) + '" data-scope="' + esc(scopeMap120(s.network90?.live)) +
    '" data-observation="' + esc(JSON.stringify(x)) + '">'
}
function flowLink119(action, value, slot = value) {
  if (value == null || value === '') return '—'
  const label = action === 'process' ? 'Process and system map' :
    action === 'remote' ? 'Inspect remote address' : action === 'inspect' ? 'Inspect traffic' : 'Network map'
  return '<button class="flow119" type="button" data-label="' + esc(slot) + '" data-action="' + action +
    '" aria-label="' + esc(value + ' · ' + label) + '"' + (action === 'remote' ? ' aria-haspopup="dialog"' : '') + '>' + esc(value) + '</button>'
}
// Direction refers to attributed bytes. A request and a response can
// contribute to both filters without creating a second connection.
let direction131 = 'all'
const directions131 = [...$('direction131').querySelectorAll('button')]
function choose131(button) {
  direction131 = button.value
  for (const b of directions131) b.setAttribute('aria-pressed', b === button)
  downloads85()
  const box = $('flows85').querySelector('.scroll')
  if (box) box.scrollTop = 0
}
for (const button of directions131) button.onclick = () => choose131(button)
$('receivers131').onclick = () => {
  const receiving = directions131[1]
  choose131(receiving)
  receiving.focus({preventScroll:true})
  $('live131').scrollIntoView({block:'start'})
}
function liveConnections131(report) {
  return ['observing','partial'].includes(report?.state) && recent119(report) && Array.isArray(report.rows)
}
function receiving119(report, filter) {
  const box = $('flows85')
  const previous = box.querySelector('.scroll')
  const left = previous?.scrollLeft || 0, top = previous?.scrollTop || 0
  const fresh = liveConnections131(report)
  const count = n => Number.isSafeInteger(n) && n >= 0 ? n.toLocaleString() : '?'
  for (const b of directions131) {
    const counter = b.querySelector('b')
    const value = fresh ? count(report[b.value === 'all' ? 'active' : b.value]) : '?'
    if (counter.textContent !== value) counter.textContent = value
  }
  const status = $('liveCoverage131')
  if (!fresh) {
    status.textContent = report?.state === 'waiting' ? 'Waiting for paired socket readings' :
      report?.state === 'unavailable' || !report ? 'Socket counters unavailable' : 'Sample expired'
    mount84('flows85','')
    return
  }
  const speed = n => !Number.isFinite(n) || n < 0 ? 'Unknown' :
    n > 0 && n < 1 ? '<1 B/s' : rate(n,true)
  const cells = x => [x.pid === 0 && x.smb124 ? 'Kernel · SMB endpoint' : x.app, x.pid, x.network, x.via, x.ip, x.remote, speed(x.rx), speed(x.tx)]
  const actions = ['process','process','network','via','ip','remote','inspect','inspect']
  const matches = x => {
    const rx = Number.isSafeInteger(x.deltaRx) && x.deltaRx > 0
    const tx = Number.isSafeInteger(x.deltaTx) && x.deltaTx > 0
    return direction131 === 'both' ? rx && tx : direction131 === 'sending' ? tx :
      direction131 === 'receiving' ? rx : rx || tx
  }
  const rows = orderedTransfers(report.rows.filter(x => x?.ts === report.ts && matches(x) &&
    filter([...cells(x),x.source,x.tool,...(x.sockets || []).flatMap(p=>[p.protocol,p.localPort,p.remotePort])])),key119)
  status.textContent = [report.state === 'partial' && 'Partial coverage',
    new Date(report.ts*1000).toLocaleTimeString(), report.seconds > 0 && num(report.seconds,2,' s sample'),
    rows.length + ' shown · counts before search', report.hidden && count(report.hidden) + ' beyond display limit',
    report.missing && count(report.missing) + ' unidentified', report.resets && count(report.resets) + ' resets',
    report.coarse && count(report.coarse) + ' approximate start times',
    report.baselines && count(report.baselines) + ' first readings', report.omitted && count(report.omitted) + ' omitted'
  ].filter(Boolean).join(' · ')
  const cell = (x,v,i) => {
    const socket = x.sockets?.[0]
    const note = i === 0 ? x.source : i === 4 ? socket?.localPort : i === 5 ? socket?.remotePort :
      i > 5 ? count(i === 6 ? x.deltaRx : x.deltaTx) + ' B' : ''
    return '<td>' + flowLink119(actions[i], v, i) + (note ?
      '<small>' + esc((i === 4 || i === 5 ? socket.protocol + ' · ' : '') + note) + '</small>' : '') + '</td>'
  }
  const empty = report.active == null ? 'Waiting for comparable samples.' :
    report.active === 0 ? 'No measured byte changes in this sample.' : 'No matching activity among displayed connections.'
  mount84('flows85', rows.length ? '<div class="scroll"><table aria-label="Sampled socket activity"><thead><tr>' +
    ['Application','PID','Network','Interface','Local IP','Remote IP','↓ Receive','↑ Send']
      .map(label => '<th scope="col">' + label + '</th>').join('') + '</tr></thead><tbody>' +
    rows.map(x => flowRow119(x) + cells(x).map((v,i) => cell(x,v,i)).join('') + '</tr>').join('') +
    '</tbody></table></div>' : '<p>' + empty + '</p>')
  const scroller = box.querySelector('.scroll')
  if (scroller) { scroller.scrollLeft = left; scroller.scrollTop = top }
}
function recent119(x) {
  const delta = Date.now() / 1000 - x.ts
  return !x.replay && current85() && Number.isFinite(x.ts) && s.ts >= x.ts &&
    s.ts - x.ts < 18 && delta >= -2 && delta < 18
}
function process119(x) {
  const f = tape.at(-1)
  return recent119(x) && Number.isSafeInteger(x.pid) && x.pid > 0 && !!x.birth &&
    x.birth === s.control?.ids?.[x.pid] && f?.t === s.ts && f.ids?.[x.pid] === x.birth &&
    f.jobs.some(j => j[1] === x.pid)
}
function removeTrace120() {
  const box = $('trace119')
  if (box?.open) box.close()
  box?.remove()
}
function closeTrace119() {
  const previous = route119?.previousMap
  removeTrace120()
  route119 = null
  // Restore only filters that the viewer has not subsequently changed.
  if (previous && exact120 === previous.applied && $('find90').value === previous.applied.ip &&
      !$('lens90').selectedIndex && previous.target === target90) {
    exact120 = previous.exact
    selected90 = previous.selection
    $('find90').value = previous.query
    $('lens90').selectedIndex = previous.layer
    page90 = previous.page
    edge92 = previous.edge
    edgeIP92 = previous.peer
    hub92 = previous.hub
    key90 = ''
    if (tab === 'network') draw90(true)
  }
}
function showEndpoint120(r, address, hit, live) {
  if (target90 || drag90) return
  r.previousMap ||= {selection:selected90, exact:exact120, query:$('find90').value, layer:$('lens90').selectedIndex,
    page:page90, edge:edge92, peer:edgeIP92, hub:hub92, target:target90}
  // An unmatched external IP must never inherit the last selected local machine.
  exact120 = {ip:address, scope:hit ? scopeMap120(live) : null}
  r.previousMap.applied = exact120
  selected90 = hit ? address : ''
  edgeIP92 = ''
  edge92 = hub92 = -1
  page90 = 0
  $('find90').value = address
  $('lens90').selectedIndex = 0
  draw90(true)
}
function back119() {
  const {origin, top, owner, focus} = route119
  closeTrace119()
  if (origin !== tab) go(origin)
  const box = $(owner)
  const matches = [...box.querySelectorAll('.flow119')].filter(b => controlIdentity(b) === focus)
  const socket = owner === 'service125' && $('inspectSocket119')
  const target = matches.length === 1 ? matches[0] : socket && socket.dataset.token === focus ? socket : box
  if (target === box) box.tabIndex = -1
  target.focus({ preventScroll:true })
  window.scrollTo(0, top)
}
// The native chooser independently checks the selected peer before offering a rule.
function outboundAvailable() {
  return !!s && !s.portable && !!window.webkit?.messageHandlers?.pulse
}
function outboundPeer(x) {
  return process119(x) && !lookupReason119(x) ? x.remote : ''
}
function reviewOutbound(x) {
  if (!outboundAvailable() || document.hidden) return
  send('outboundList', x ? outboundPeer(x) : '')
}
$('outboundList').onclick = () => reviewOutbound()

function refreshTrace119() {
  const view = $('trace119')
  if (!route119 || !view) return
  const x = route119.flow
  const canOpen = process119(x)
  const msg = x.replay ? 'Network replay · recorded observation' :
    !recent119(x) ? 'Historical sample · live identity unavailable' :
    canOpen ? 'Process identity matched at inspection' : 'Process exited or identity unconfirmed'
  if ($('status119').textContent !== msg) $('status119').textContent = msg
  $('job119').disabled = !canOpen
  $('controls119').disabled = !canOpen || !!s.portable
  refreshLookup119(x)
  const button = $('reviewOutbound')
  const label = outboundPeer(x) ? 'Review LuLu block…' : 'LuLu rules…'
  if (button.textContent !== label) button.textContent = label
  $('inference119').hidden = !(canOpen && s.clients?.some(c => c.pid === x.pid))
}
function routeFlow119(action) {
  const r = route119, x = r.flow
  const toMap = action === 'process' && process119(x)
  const address = action === 'remote' ? x.remote : x.ip
  const direct = action === 'address'
  const toNet = !direct && action !== 'process' && action !== 'inspect' && !x.replay
  const live = s.network90?.live
  const hit = toNet && address && recent119(x) && !target90 && !drag90 &&
    r.scope === scopeMap120(live) && recent119(live || {}) &&
    live?.rows?.filter(n => n.ip === address).length === 1
  removeTrace120()
  routing119 = true
  try {
    if (toMap) {
      r.page = 'map'
      sticky43 = null
      openMap(x.pid)
    } else if (toNet) {
      r.page = 'network'
      if (tab !== 'network') go('network')
      if (address) showEndpoint120(r,address,hit,live)
    } else {
      r.page = r.origin
      if (tab !== r.origin) go(r.origin)
    }
  } finally { routing119 = false }
  const anchor = toMap ? $('mapInputs').closest('.mapFrame') :
    toNet ? $('find90').closest('.tools90') : $(r.owner)
  const box = document.createElement(direct ? 'dialog' : 'div')
  box.id = 'trace119'
  box.className = 'card'
  if (direct) {
    box.setAttribute('aria-labelledby','addressTitle120 remote120')
    box.oncancel = e => { e.preventDefault(); back119() }
  } else {
    box.tabIndex = -1
    box.setAttribute('role','region')
    box.setAttribute('aria-label','Traffic observation')
  }
  const lines = (title,value,info) => '<div><small>' + esc(title) + '</small><strong>' +
    esc(value) + '</strong><small>' + esc(info) + '</small></div>'
  const mounts = x.pid === 0 && !x.replay && x.sockets?.length === 1 &&
    x.sockets[0]?.protocol === 'TCP' && x.sockets[0].remotePort === 445 &&
    Array.isArray(x.smb124?.names) && x.smb124.names.length ? x.smb124 : null
  const smb = mounts ? lines('Mounted at sample', mounts.names.join(' · ') +
    (mounts.count > mounts.names.length ? ' +' + (mounts.count - mounts.names.length) : ''),
    'macOS SMB · endpoint match · ' + mounts.age + 's before sample. ' +
    (mounts.count > 1 ? 'Shared endpoint. ' : '') + 'Volume traffic and requesting app unknown.') : ''
  const hints = {22:'SSH',53:'DNS',80:'HTTP',443:'HTTPS',445:'SMB',993:'IMAPS'}
  const ports = (x.sockets || []).slice(0,6).map(p =>
    p.protocol + ' · ' + p.localPort + ' ↔ ' + p.remotePort +
      (mounts ? ' · SMB endpoint' : hints[p.remotePort] ? ' · possible ' + hints[p.remotePort] : '')).join(' / ')
  const rateText = n => Number.isFinite(n) && n >= 0 ? n.toLocaleString() + ' B/s' : 'Unknown'
  const matched = toNet ? (hit ? 'Map matched at selection · ' + address :
    target90 ? 'Replay preserved. Live device matching is unavailable.' :
    'No unique current device confirmed for this endpoint.') : ''
  const lookup = '<div class="lookup119"><button id="lookup119" aria-describedby="answer119">WHOIS / reverse DNS</button>' +
    '<span id="answer119" role="status"></span></div><div id="records120" aria-live="polite" hidden></div>'
  box.innerHTML = '<div class="spread"><h2 id="addressTitle120" tabindex="-1">' +
    (direct ? 'Remote address' : 'Connection sample') + '</h2><button id="back119">← Back to ' +
    (r.origin === 'downloads' ? 'downloads' : 'connections') + '</button></div>' +
    (direct ? '<div class="peer120"><strong id="remote120">' + esc(x.remote) + '</strong><small>' +
      esc(scope119(x.remote)) + '</small></div>' + lookup : '') +
    '<small>' + esc(Number.isFinite(x.ts) ? new Date(x.ts*1000).toISOString() : 'Sample time unavailable') +
    ' · <span id="status119" role="status"></span></small><div class="path119">' +
    lines('Process',x.app,'PID ' + x.pid + (x.kind ? ' · ' + x.kind : '')) +
    lines('This Mac',x.ip || 'Address unknown',[x.via,x.network].filter(Boolean).join(' · ') || 'Interface unknown') +
    (direct ? lines('Transport', ports || x.proto || 'Ports unconfirmed', ports ? 'Local ↔ remote port' : 'No observed port pair') :
      lines('Remote',x.remote || 'Address unknown',scope119(x.remote) + ' · ' + (ports || x.proto || 'Ports unconfirmed'))) +
    smb + lines('Received ↓',rateText(x.rx),'Sent ↑ ' + rateText(x.tx)) +
    '</div><p>' + esc(matched) + ' Rates describe this sample. They do not identify a file, URL or initiating user.</p>' +
    '<div class="row"><button id="job119">System map ↗</button><button id="local119">Local address ↗</button>' +
    '<button id="peer119">Network map ↗</button><button id="inference119" hidden>Local inference ↗</button>' +
    '<button id="controls119">Process controls…</button><button id="sample120">Connection sample ↗</button></div>' +
    (direct ? '' : lookup) +
    '<div class="outboundReview"><button id="reviewOutbound" aria-haspopup="dialog" aria-describedby="outboundScope"></button>' +
    '<small id="outboundScope">LuLu rules cover new outbound connections to an IP across all apps and ports. Existing sessions may continue.</small></div>' +
    '<small>Port hints and registration records cannot establish a remote device, operating system, user or physical location. Process controls affect the app, not individual ports.</small>'
  anchor.before(box)
  $('back119').onclick = back119
  $('sample120').hidden = !direct
  $('sample120').onclick = () => routeFlow119('inspect')
  $('controls119').hidden = direct
  $('lookup119').onclick = lookup119
  $('reviewOutbound').parentElement.hidden = !outboundAvailable()
  $('reviewOutbound').onclick = () => {
    if (route119 === r && box.isConnected) reviewOutbound(x === r.flow ? x : null)
  }
  $('controls119').onclick = () => { if (process119(x) && !s.portable) panel46([x.pid]) }
  $('job119').onclick = () => routeFlow119('process')
  $('job119').hidden = toMap
  for (const [id,field] of [['local119','ip'],['peer119','remote']]) {
    $(id).hidden = !x[field] || x.replay
    $(id).onclick = () => routeFlow119(field)
  }
  $('inference119').onclick = () => {
    if (process119(x) && s.clients?.some(c => c.pid === x.pid)) go('inference')
  }
  refreshTrace119()
  if (direct) {
    box.showModal()
    $('addressTitle120').focus({preventScroll:true})
    box.scrollTop = 0
    return
  }
  box.focus({preventScroll:true})
  box.style.scrollMarginTop = Math.max(112, $('rail46').getBoundingClientRect().bottom + 12) + 'px'
  box.scrollIntoView({block:'start'})
}
for (const owner of ['flows85','inboundRows','flows91','external91']) {
  $(owner).addEventListener('click', event => {
    const b = event.target.closest('button.flow119')
    if (!b) return
    const row = b.closest('tr').dataset, flow = JSON.parse(row.observation)
    if (route119) closeTrace119()
    route119 = {flow, origin:tab, owner, focus:controlIdentity(b), top:scrollY, scope:row.scope}
    routeFlow119(b.dataset.action === 'remote' ? 'address' : b.dataset.action)
  })
}

// Passive scope hints only. The native bridge independently authorizes each address.
function scope119(address) {
  const unknown = 'Address unconfirmed'
  if (typeof address !== 'string' || !address || address.length > 60) return unknown
  if (address.includes(':')) {
    if (!/^[0-9a-f:]+$/i.test(address)) return unknown
    try {
      const literal = new URL('http://[' + address + ']/').hostname.slice(1,-1)
      if (literal === '::1') return 'This computer'
      if (/^fe[89ab]/i.test(literal)) return 'Link-local IPv6'
      if (/^f[cd]/i.test(literal)) return 'Private IPv6'
      const [a,b] = literal.split(':').map(n => parseInt(n || '0',16))
      return a >= 0x2000 && a < 0x4000 && !(a === 0x2001 && (b < 512 || b === 0xdb8)) &&
        a !== 0x2002 && !(a === 0x3fff && b < 4096) ? 'Public IPv6' : 'Special-use IPv6'
    } catch { return unknown }
  }
  const parts = address.split('.')
  if (parts.length !== 4 || parts.some(n => !/^([1-9]\d{0,2}|0)$/.test(n) || +n > 255)) return unknown
  const [a,b,c] = parts.map(Number)
  if (a === 127) return 'This computer'
  if (a === 169 && b === 254) return 'Link-local IPv4'
  if (a === 10 || (a === 172 && b >= 16 && b < 32) || (a === 192 && b === 168)) return 'Private IPv4'
  if (a === 100 && b >= 64 && b < 128) return 'Shared IPv4'
  if (!a || a >= 224 || (a === 192 && ((b === 0 && [0,2].includes(c)) || (b === 88 && c === 99))) ||
    (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) ||
    (a === 203 && b === 0 && c === 113)) return 'Special-use IPv4'
  return 'Public IPv4'
}
function socket119(row, ts, focus) {
  const x = {pid:row.pid, birth:row.birth, app:row.name, ip:row.local, remote:row.peer,
    fd:row.fd, ts, kind:row.state, sockets:[{protocol:row.proto,localPort:row.port,remotePort:row.remote}]}
  if (route119) closeTrace119()
  route119 = {flow:x, owner:'service125', focus, origin:tab, top:scrollY, scope:scopeMap120(s.network90?.live)}
  routeFlow119('address')
}
function lookupReason119(x) {
  if (!scope119(x.remote).startsWith('Public')) return 'Only public addresses can be looked up. No query sent.'
  if (s.portable || compact || !window.webkit?.messageHandlers?.pulse) return 'Mac app required for lookups.'
  if (x.replay || !Number.isFinite(x.ts) || !current85() || document.hidden ||
      (target90 && tab === 'network')) return 'A live observation is required.'
  if (route119.scope !== scopeMap120(s.network90?.live)) return 'Network changed. Select a current peer.'
  const v = s.sockets125
  if (route119.owner === 'service125') {
    const p = x.sockets[0]
    if (!recent119(v || {}) || v.error || Date.now()/1000-v.ts > 15 || !v.rows?.some(r =>
      r.pid === x.pid && r.birth === x.birth && r.fd === x.fd && r.local === x.ip && r.peer === x.remote &&
      r.proto === p.protocol && r.port === p.localPort && r.remote === p.remotePort)) return 'Socket no longer current.'
  } else if (route119.owner === 'flows85') {
    const report = s.downloads85?.live131
    if (!liveConnections131(report) || !report.rows.some(r => recent119(r) && key119(r) === key119(x)))
      return 'Peer no longer visible. Select a current connection.'
  } else {
    const peer = s.network90?.current91
    if (!recent119(peer || {}) || !peer.rows?.some(r => r[0] === x.pid && r[1] === x.app &&
        r[4] === x.remote && r[9] === x.ip && r[10] === x.via)) return 'Peer no longer visible.'
  }
  return ''
}
let lookupSerial119 = Date.now() * 100
function lookup119() {
  const r = route119
  if (!r || r.lookup?.pending || lookupReason119(r.flow)) return
  const requestId = String(++lookupSerial119)
  r.lookup = {requestId, pending:true, start:Date.now()}
  refreshTrace119()
  send('lookup119',requestId + '/' + r.flow.remote)
}
function refreshLookup119(x) {
  const q = route119.lookup, answer = s.lookup119
  const reason = lookupReason119(x)
  if (q && !q.pending && Date.now() - q.start >= 60000) {
    q.text = 'Lookup result expired.'
    q.records = null
  }
  if (q?.pending) {
    if (answer?.requestId === q.requestId && answer.ip === x.remote) {
      const fields = [['Reverse DNS (PTR)','ptr'],['Allocation','owner'],['Registry','registry'],['Network','network'],
        ['Handle','handle'],['Registration country','country']]
      const clean = v => String(v || '').replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g,'').slice(0,300)
      q.records = fields.filter(([,key]) => clean(answer[key]) &&
        (key !== 'handle' || clean(answer.handle) !== clean(answer.network))).map(([name,key]) => [name, clean(answer[key])])
      q.text = [clean(answer.error),clean(answer.detail)].filter(Boolean).join(' ') ||
        (q.records.length ? 'Returned records for ' + x.remote : 'No records returned.')
      q.pending = false
    } else if (Date.now() - q.start > 30000 || Date.now() < q.start) {
      q.text = 'Lookup timed out. Select a fresh sample to retry.'
      q.pending = false
    }
  }
  const text = q?.pending ? 'Waiting for approval or registry response…' :
    [q?.text,reason].filter(Boolean).join(' ') || (recent119(x) ? 'Current peer. ' : 'Peer observed again. ') +
      'Sends this IP to the system resolver and regional registry (RDAP) after confirmation.'
  const output = $('records120')
  if (output.records !== q?.records) {
    output.records = q?.records
    output.replaceChildren()
    output.hidden = !q?.records?.length
    for (const [name,value] of q?.records || []) {
      const item = document.createElement('div'), label = document.createElement('small')
      label.textContent = name
      item.append(label,document.createTextNode(value))
      output.append(item)
    }
  }
  $('lookup119').disabled = !!reason || !!q?.pending
  $('lookup119').title = text
  if ($('answer119').textContent !== text) $('answer119').textContent = text
}
