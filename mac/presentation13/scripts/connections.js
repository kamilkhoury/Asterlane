// Keep the selected page still while live samples arrive. Discard late pages and
// release private endpoints when the inspector closes.
const historyConnections131 = (() => {
  const dialog = $('connections131'), search = $('search131'), filter = $('kind131')
  const body = $('rows131'), status = $('status131'), older = $('older131'), newer = $('newer131')
  const amount = n => !Number.isSafeInteger(n) || n < 0 ? 'Unknown' : n < 10000 ? n + ' B' : bytes(n)
  const exact = n => !Number.isSafeInteger(n) || n < 0 ? 'Unknown' : n.toLocaleString() + ' B'
  const time = t => Number.isFinite(t) && t > 0 ? new Date(t * 1000).toLocaleString() : 'Unknown'
  const count = n => Number.isSafeInteger(n) && n >= 0 ? n.toLocaleString() : 'Unknown'
  const quantity = (n, label) => count(n) + ' ' + label + (n === 1 ? '' : 's')
  let origin, pending, next = 0, stack = [], seq = Date.now(), rows = []

  const projected = n => !Number.isFinite(n) || n < 0 ? 'unknown' :
    n < 60 ? 'under 1 min' : n < 3600 ? Math.floor(n/60) + ' min' :
    n < 86400 ? (n/3600).toFixed(1) + ' h' : (n/86400).toFixed(1) + ' d'
  const isCase = id => typeof id === 'string' && /^[0-9a-f]{32}$/.test(id)
  const traceBox = $('trace131'), back = $('back131'), browse = $('allReviews131')
  let trace = '', traceKind = 'trace', previous = [], expiry, deadline, sampleExpiry
  const phases = new Map([['operation', 'Command start'], ['attempt', 'Connection attempt'],
    ['connect', 'Direct connection'], ['failed', 'Connection failed'], ['close', 'Socket closed']])
  const flowOf = r => r.kind === 'receipt' && r.tool && r.parent ? r.receipt : phases.has(r.kind) ? r.flow_id : null

  function active(r) {
    const token = s.control?.ids?.[r.pid]
    return !s.portable && s.processScanValid === true && Math.abs(Date.now()/1000 - s.ts) < 12 &&
      typeof r.birth === 'string' && /^[1-9]\d*$/.test(r.birth) &&
      (typeof token === 'string' || Number.isSafeInteger(token)) && String(token) === r.birth &&
      Number.isSafeInteger(r.pid) && r.pid > 0 && s.jobs.some(row => row[1] === r.pid)
  }

  function review(index) {
    const r = rows[index], box = $('review131-' + index)
    if (!box || !r) return
    if (phases.has(r.kind) || r.kind === 'receipt') {
      if (!trace && isCase(flowOf(r)) && !box.firstElementChild) box.append(flowButton(r))
      return
    }
    if (r.kind === 'review') {
      if (!box.firstElementChild) box.append(traceButton(r))
      return
    }
    if (!active(r)) {
      box.textContent = 'Historical only · no matching live process identity'
      return
    }
    if (box.firstElementChild) return
    const button = document.createElement('button')
    button.textContent = 'Review live process · PID ' + r.pid
    button.onclick = () => {
      if (!dialog.open || rows[index] !== r || !active(r)) return review(index)
      panel46([r.pid])
    }
    box.replaceChildren(button)
  }

  // Names never enter durable history. Require the original, still present
  // receipt. A timestamp or address match alone cannot identify a resource.
  function resource(r) {
    const records = s.downloads85?.ledger14?.history
    if (!Array.isArray(records) || !/^[a-f0-9]{32}$/.test(r.receipt)) return null
    const matches = records.filter(v => v.id === r.receipt && r.source === v.source &&
      r.reason === v.state && Math.floor(v.ts) === Math.floor(r.ts))
    if (matches.length !== 1) return null
    const {name,app,source} = matches[0]
    return typeof name === 'string' && name !== app && name !== source &&
      /^[\p{L}\p{N}][\p{L}\p{N} ._()\-]{0,149}\.[a-zA-Z0-9]{1,16}$/u.test(name) ? name : null
  }

  function endpoint(peer,port) {
    if (typeof peer !== 'string' || !peer) return 'Unknown peer'
    return (peer.includes(':') ? '[' + peer + ']' : peer) + (port == null ? '' : ':' + port)
  }

  function receiptNote(r) {
    const recent = s.downloads85?.ledger14?.commands
    const matches = Array.isArray(recent) ? recent.filter(v => v.id === r.receipt) : []
    const command = matches[0]
    const checked = matches.length === 1 && isCase(r.receipt) && command.verified === true &&
      command.source === r.source && command.tool === r.tool && command.verb === r.parent &&
      command.state === 'Exit 0' && r.reason === command.state && Math.floor(command.end) === r.ts &&
      Number.isSafeInteger(command.files) && command.files > 0
    return checked ? 'Separate archive check passed · ' + quantity(command.files, 'file') :
      'Command outcome only · archive verification requires separate evidence'
  }

  function entry(r, index) {
    const receipt = r.kind === 'receipt', gap = r.kind === 'gap'
    const partial = gap && /^(Partial socket sample · |[0-9]+ ambiguous or incomplete rows$)/.test(r.reason)
    const terminal = r.kind === 'close' || r.kind === 'failed'
    const sent = r.deltaTx > 0, received = r.deltaRx > 0
    const direct = phases.has(r.kind), start = r.kind === 'operation', residual = r.kind === 'residual', advisory = r.kind === 'review'
    const reported = r.kind === 'connect' && r.reason === 'curl reported peer'
    const closed = r.kind === 'baseline' && r.reason === 'TCP closed without byte counters'
    const label = closed ? 'TCP closed' : reported ? 'curl peer' : direct ? phases.get(r.kind) : residual ? 'Process only' : advisory ? 'Past review' : receipt ? 'Task receipt' : partial ? 'Partial sample' : gap ? 'Coverage gap' :
      r.kind === 'baseline' ? (r.rx == null && r.tx == null ? 'Socket only' : 'First reading') : r.kind === 'reset' ? 'Counter reset' :
      sent && received ? 'Both directions' : sent && r.deltaRx === 0 ? 'Sent only' :
      received && r.deltaTx === 0 ? 'Received only' : sent ? 'Sent' : received ? 'Received' : 'Observation'
    const pid = r.pid == null ? '' : ' · PID ' + r.pid
    const name = receipt && resource(r)
    const command = (receipt || start) && r.tool ? [r.tool, r.parent].filter(Boolean).join(' ') : null
    const app = receipt || start ? name || command || 'Resource unknown' : gap ? 'Coverage' : (r.app || r.tool || r.source || 'Unknown app') + pid
    const peer = endpoint(r.peer,r.remote)
    const source = [r.git ? 'Git' : r.source, r.proto].filter(Boolean).join(' · ')
    const activity = start ? 'Terminal' : residual ? 'Peer unknown' : gap ? r.reason : receipt ? r.reason || 'Task' : peer
    const measurements = closed ? 'Final totals unavailable' : terminal && r.rx == null && r.tx == null ? 'Socket totals unknown' :
      terminal ? 'Total · ↓ ' + amount(r.rx) + '  ↑ ' + amount(r.tx) :
      start ? 'Outcome separate' :
      r.kind === 'attempt' ? 'Attempt only' : direct ? r.outcome || 'Outcome unknown' : advisory ? amount(r.bytes) + ' sent' :
      gap ? '' : command && r.bytes == null ? 'Outcome only' : receipt ? amount(r.bytes) + ' / ' + amount(r.total) :
      r.kind === 'activity' || residual ? 'Change · ↓ ' + amount(r.deltaRx) + '  ↑ ' + amount(r.deltaTx) : 'Change unknown'
    const facts = start ? ['Started ' + time(r.ts), 'Command registered · a separate receipt records the outcome'] :
      receipt ? ['Started ' + time(r.first) + ' · last event ' + time(r.ts),
      command ? receiptNote(r) : 'Task bytes ' + exact(r.bytes) + ' of ' + exact(r.total)] : gap ? [] : [
      'First seen ' + time(r.first) + ' · last reading ' + time(r.ts),
      terminal ? 'Local TCP totals · received ' + exact(r.rx) + ' · sent ' + exact(r.tx) :
      r.kind === 'attempt' ? 'Attempt only · connection unconfirmed' :
      reported ? 'Peer reported by curl · may be a proxy. No destination server or byte count inferred.' :
      direct ? 'Successful socket connection · no byte claim' : residual ? 'Process totals only · no endpoint match' :
        advisory ? 'Historical evidence only · see live review for current guard status' : 'Resource unknown · traffic only',
      'Local address ' + (r.local || 'unknown') + ' · port ' + (r.port ?? 'unknown'),
      r.kind === 'activity' || r.kind === 'baseline' ? 'Socket totals · received ' + exact(r.rx) + ' · sent ' + exact(r.tx) : '',
      r.kind === 'activity' || residual ? 'Received ' + exact(r.deltaRx) + ' · sent ' + exact(r.deltaTx) +
        (r.seconds > 0 ? ' in ' + num(r.seconds, 2, ' s') : '') : '',
      r.tool && 'Tool ' + r.tool, !direct && r.parent && 'Parent ' + r.parent
    ]
    if (terminal) facts.push('Includes protocol overhead where reported. Never add to sampled bytes. Peer delivery unconfirmed.')
    if (advisory && !isCase(r.caseId)) facts.push('No exact trace saved for this review.')
    if (r.reason) facts.push(r.reason)
    return '<details data-index="' + index + '"><summary><span class="line131">' +
      '<span><strong>' + esc(app) + '</strong><small>' + esc(time(r.ts)) + '</small></span>' +
      '<span>' + esc(activity) + '<small>' + esc(source) + '</small></span>' +
      '<span>' + esc(label) + '<small>' + esc(measurements) + '</small></span></span></summary>' +
      '<p>' + facts.filter(Boolean).map(v=>esc(v)).join('<br>') + '</p>' +
      (gap || ((direct || receipt) && (trace || !isCase(flowOf(r)))) || (advisory && (trace || !isCase(r.caseId))) ? '' : '<div class="review131" id="review131-' + index + '"></div>') + '</details>'
  }

  function clear() {
    clearTimeout(deadline)
    pending = null
    rows = []
    body.replaceChildren()
    older.disabled = newer.disabled = true
    status.textContent = ''
  }

  // Keep the search and cursor independent of the selected socket lifetime.
  function inspect(button, kind, id, title) {
    if (!dialog.open || !button.isConnected || trace || !isCase(id)) return
    traceKind = kind
    trace = id
    previous = stack
    $('traceLabel131').textContent = title
    traceBox.hidden = false
    $('query131').hidden = $('risk131').hidden = true
    latest()
    back.focus()
  }

  function flowButton(r) {
    const button = document.createElement('button')
    const command = r.kind === 'operation' || r.kind === 'receipt'
    const subject = command ? [r.tool, r.parent].filter(Boolean).join(' ') :
      [r.source, endpoint(r.peer,r.remote), r.port && 'local port ' + r.port].filter(Boolean).join(' · ')
    const title = (command ? 'Command history' : 'Connection history') + ' · ' + subject + ' · ' + time(r.ts)
    button.textContent = command ? 'Trace this command' : 'Trace this connection'
    button.setAttribute('aria-label', button.textContent + ' · ' + title)
    button.onclick = () => inspect(button, 'flow', flowOf(r), title)
    return button
  }

  function traceButton(r) {
    const button = document.createElement('button')
    const live = r.kind !== 'review'
    const identity = r.tool + ' · PID ' + r.pid + ' · ' + (live ? r.protocol : r.proto) +
      ' · local port ' + (live ? r.localPort : r.port) + ' · ' + endpoint(r.peer,live ? r.port : r.remote) +
      ' · ' + time(r.first)
    button.textContent = 'Trace ' + r.tool + ' · PID ' + r.pid
    button.setAttribute('aria-label','Trace ' + identity)
    button.disabled = !isCase(r.caseId)
    button.onclick = () => inspect(button, 'trace', r.caseId, 'Exact trace · ' + identity)
    return button
  }

  back.onclick = () => {
    trace = ''
    stack = previous
    previous = []
    traceBox.hidden = true
    $('query131').hidden = false
    $('traceLabel131').textContent = ''
    observe(s)
    if (!$('query131').hidden) {
      request()
      search.focus()
    }
  }
  browse.onclick = () => {
    filter.value = 'review'
    search.value = ''
    latest()
    search.focus()
  }

  function failure(message) {
    clear()
    send('connections131','close')
    status.textContent = message + ' Use Latest to retry.'
  }

  function request() {
    clear()
    pending = {request:++seq, kind:trace ? traceKind : filter.value,
      query:trace || search.value.trim(), before:stack.at(-1) || 0}
    status.textContent = 'Reading local history…'
    deadline = setTimeout(() => failure('History request expired.'), 15000)
    send('connections131',JSON.stringify(pending))
    dialog.scrollTop = 0
  }

  // Stable controls preserve focus while sample values change.
  function outbound(info) {
    const a = info.analysis, now = Date.now()/1000
    const fresh = ['observing','partial'].includes(info.state) && a && now >= a.ts && now - a.ts < 18 &&
      ['watching','learning','review'].includes(a.state) && Array.isArray(a.reviews)
    const alerts = fresh ? a.reviews.filter(r => r.until > now) : []
    const count = alerts.length + (alerts.length ? a.hidden || 0 : 0)
    clearTimeout(expiry)
    if (fresh) {
      const until = Math.min(a.ts + 18, ...alerts.map(r => r.until))
      expiry = setTimeout(() => outbound(info), Math.ceil((until - now) * 1000))
    }
    const title = info.state === 'off' ? 'Local history off' : !fresh ? 'Awaiting reliable samples' :
      count ? quantity(count, 'unusual send') : a.trained ? 'Comparing outbound rates' : 'Learning normal activity'
    const summary = fresh ? a.trained + ' of ' + a.eligible + ' tool baselines ready' : 'Inspect history'
    $('outbound131').dataset.review = count ? 'yes' : 'no'
    $('outboundStatus131').textContent = title
    $('outboundCount131').textContent = summary + ' ↗'
    const box = $('risk131'), list = $('riskRows131')
    box.hidden = !!trace || !dialog.open || info.state === 'off' || info.state === 'unavailable'
    if (box.hidden) {list.replaceChildren();return}
    $('riskState131').textContent = title
    const tools = fresh ? a.guardTools || {} : {}
    const states = Object.entries(tools).map(([tool,state]) => tool + ' (' + state + ')')
    $('riskSummary131').textContent = summary + (fresh ? ' · ' + time(a.ts) : '')
    $('tools131').textContent = states.length ? 'Guarded launches · ' + states.join(' · ') : 'No current guard evidence'
    browse.hidden = count <= alerts.length
    if (!browse.hidden) browse.textContent = 'Showing ' + alerts.length + ' of ' + count + ' · Browse all saved reviews'
    if (browse.hidden && document.activeElement === browse) search.focus({preventScroll:true})
    const used = new Set()
    for (const r of alerts) {
      const key = isCase(r.caseId) ? r.caseId : JSON.stringify([r.pid,r.birth,r.protocol,r.localPort,r.peer,r.port,r.first])
      used.add(key)
      let row = [...list.children].find(n => n.dataset.key === key)
      if (!row) {
        row = document.createElement('div')
        row.dataset.key = key
        row.append(traceButton(r),document.createElement('span'),document.createElement('small'))
        list.append(row)
      }
      row.children[1].textContent = '↑ ' + amount(Math.round(r.rate)) + '/s to ' +
        endpoint(r.peer,r.port) + ' · ' + r.protocol + ' · local port ' + r.localPort
      row.lastChild.textContent = amount(r.bytes) + ' over ' + r.seconds + ' s · prior p95 ' +
        amount(Math.round(r.baseline)) + '/s across ' + r.samples + ' samples · ' +
        (r.guarded && a.available && tools[r.tool] === 'review' ? 'Guard applies to new opt-in launches until ' + time(r.until) + ' unless renewed' : 'Review only')
    }
    for (const row of [...list.children]) {
      if (used.has(row.dataset.key)) continue
      if (row.contains(document.activeElement)) search.focus({preventScroll:true})
      row.remove()
    }
  }

  // The number of unseen connections is unknown. Never derive a percentage from local records.
  function coverage(info, disabled) {
    clearTimeout(sampleExpiry)
    const strip = $('signals133')
    strip.hidden = disabled
    const delivery = info?.transportDelivery
    const field = (id, text, caution = false) => {
      const node = $(id)
      if (node.textContent !== text) node.textContent = text
      node.dataset.caution = String(caution)
    }
    if (disabled) {
      for (const id of ['sample133','saved133','queue133','delivery133','scope133']) field(id,'')
      return
    }
    const age = Date.now()/1000 - info.ts
    const valid = Number.isFinite(info.ts) && info.ts > 0
    const fresh = valid && age >= 0 && age < 18 && ['observing','partial'].includes(info.state)
    if (fresh) sampleExpiry = setTimeout(() => coverage(info, false), Math.ceil((18-age)*1000))
    const mode = info.collector === 'independent' ? 'Independent collector' :
      info.collector === 'local' ? 'In-app collector' :
      info.collector === 'unavailable' ? 'Collector unavailable' : 'Collector unknown'
    const state = !fresh ? (valid ? 'Expired' : 'Unknown') :
      info.state === 'partial' ? coverageLabel(info.coverage) : 'Sampled'
    field('sample133', state + (valid ? ' · ' + new Date(info.ts*1000).toLocaleTimeString() : ''),
      !fresh || info.state === 'partial')
    field('scope133', mode + ' · Coverage across all apps unknown')
    field('saved133', delivery ? count(delivery.committed) + ' saved' : 'Unknown')
    field('queue133', delivery ? count(delivery.pending) + ' pending · ' +
      count(delivery.overflows) + ' refused' : 'Unknown', delivery?.overflows > 0 || delivery?.errors > 0)
    field('delivery133', !delivery ? 'Transport delivery unavailable.' :
      'Transport events · ' + count(delivery.durable) + ' pending on disk · ' +
      count(delivery.recovered) + ' recovered · ' + quantity(delivery.errors, 'failed attempt') +
      '. Last commit ' + time(delivery.lastCommit) + '.' +
      (delivery.pending > 0 ? ' Oldest pending ' + time(delivery.oldestPending) + '.' : ''))
  }

  // Interface and socket samples overlap. Neither is a total for all connections.
  const surfaces = Array.from(document.querySelectorAll('.capture134'))
  let compactText = '', comparisonExpiry
  function showCompact() {
    const node = document.querySelector('.captureMini134')
    if (node && node.textContent !== compactText) node.textContent = compactText
  }
  let localExpiry, pendingLocal, localReply
  const localButton = $('localToggle135')
  const localNotice = $('localNotice135')
  localButton.onclick = () => {
    if (pendingLocal || localButton.disabled) return
    const stop = localButton.getAttribute('aria-pressed') === 'true'
    pendingLocal = {stop}
    localReply = setTimeout(() => {
      if (!pendingLocal) return
      pendingLocal = null
      localNotice.textContent = 'No confirmation received. Check the latest inspection status.'
    },6500)
    localNotice.textContent = stop ? 'Stopping inspection…' : 'Requesting inspection…'
    send('connections131', stop ? 'local-stop' : 'local-start')
  }

  function inspection(info, current) {
    clearTimeout(localExpiry)
    const m = info?.monitor
    const panel = $('monitor135')
    panel.hidden = !m
    if (!m) {
      localButton.setAttribute('aria-pressed','false')
      pendingLocal = null
      for (const id of ['localNotice135','localValue135','interfaces135','cost135']) $(id).textContent = ''
      return ''
    }
    const now = Date.now()/1000
    const active = !!m.active && Number.isFinite(m.ends) && m.ends > now && m.ends-now <= 31
    const r = m.sample
    const dated = active && Number.isFinite(r?.ts) && r.ts <= now && now-r.ts < 18 &&
      Number.isFinite(r.seconds) && r.seconds > 0 && r.seconds < 18
    const note = {
      off:'Connection history permission changed.', gap:'Stopped after a sampling gap.',
      reset:'Counters reset. Start a new inspection.', cost:'Counter read exceeded its time budget.',
      busy:'Sampling paused to protect the history queue.', unavailable:'Interface counters unavailable.',
      ended:'Inspection ended.'
    }
    const state = active ? 'Inspecting until ' + time(m.ends) : m.active ? 'Inspection expired.' : note[m.state] || ''
    const value = active ? dated ? amount(r.rx) + ' received in ' + num(r.seconds,1,' s') :
      'Waiting for paired readings' : 'Loopback · on demand'
    if ($('localValue135').textContent !== value) $('localValue135').textContent = value
    localButton.setAttribute('aria-pressed',String(!!active))
    localButton.textContent = active ? 'Stop inspection' : 'Inspect for 30 s'
    localButton.disabled = !active && (!current || m.retryIn > 0)
    if (pendingLocal && !!active !== pendingLocal.stop) {
      clearTimeout(localReply)
      pendingLocal = null
    }
    const message = state + (m.retryIn > 0 ? ' Cooling down.' : '')
    if (!pendingLocal && localNotice.textContent !== message) localNotice.textContent = message
    const links = current ? (info.coverage.interfaces || []) : []
    const list = $('interfaces135')
    const signature = JSON.stringify(links)
    if (list.dataset.snapshot !== signature || !list.childElementCount) {
      list.dataset.snapshot = signature
      const items = links.map(row => {
        const item = document.createElement('span')
        item.textContent = row.name + '  ↓ ' + amount(row.rx) + '  ↑ ' + amount(row.tx)
        return item
      })
      list.replaceChildren(...(items.length ? items : ['No fresh link measurements']))
    }
    $('cost135').textContent = 'Packet capture off · Physical counter CPU time ' +
      (current && Number.isFinite(m.costMs) ? num(m.costMs,3,' ms') : 'unavailable')
    if (active) {
      const until = dated ? Math.min(m.ends,r.ts+18) : m.ends
      localExpiry = setTimeout(() => comparison(info,false), Math.ceil((until-now)*1000)+1)
    }
    return active ? ' · Loopback ' + (dated ? amount(r.rx) : 'sampling') :
      m.retryIn > 0 ? ' · Counter cooldown' : ''
  }

  function coverageLabel(c) {
    if (c?.recovering) return 'Rebuilding baseline'
    if (c?.closed && !Object.keys(c.issues || {}).length) return 'Limited totals'
    return 'Partial sample'
  }

  function sampleDetail(c) {
    const parts = []
    if (c.closed > 0) parts.push(count(c.closed) + ' TCP closed without totals')
    if (c.issues?.['no counters'] > 0) parts.push(count(c.issues['no counters']) + ' without counters')
    if (c.issues?.endpoints > 0) parts.push(quantity(c.issues.endpoints, 'unresolved endpoint'))
    const other = Object.entries(c.issues || {}).filter(([k]) => !['no counters','endpoints'].includes(k))
      .reduce((n, [, v]) => n + (Number.isSafeInteger(v) ? v : 0), 0)
    if (other) parts.push(quantity(other, 'unusable row'))
    if (c.recovering) parts.push('Awaiting a second reading')
    if (!parts.length) return ''
    return count(c.measured) + ' measured · ' + parts.join(' · ')
  }

  function comparison(info, portable) {
    clearTimeout(comparisonExpiry)
    const c = info.coverage
    const age = Date.now()/1000 - c?.ts
    const available = !portable && info.state !== 'off' && info.state !== 'unavailable'
    const dated = Number.isFinite(c?.ts) && c.ts > 0
    const expired = dated && (age < 0 || age >= 18)
    const current = available && dated && !expired && ['partial','observing'].includes(c.state) &&
      Number.isFinite(c.seconds) && c.seconds > 0 && c.seconds <= 18
    const partial = current && (info.state === 'partial' || c.state === 'partial')
    const state = info.state === 'off' ? 'History off' :
      !available || c?.state === 'unavailable' ? 'Comparison unavailable' : expired ? 'Sample expired' :
      !current ? 'Awaiting paired readings' : partial ? coverageLabel(c) : 'Sampled'
    const when = dated && available ? ' · ' + new Date(c.ts*1000).toLocaleTimeString() : ''
    const tcp = current ? count(c.tcpSeen) : 'Unknown'
    const mismatch = current && [c.unmatchedRx && 'received', c.unmatchedTx && 'sent'].filter(Boolean).join(' + ')
    const cue = mismatch ? 'Link bytes ' + mismatch + ' · no matching socket change' : ''
    const local = inspection(available ? info : null, current)
    const detail = current ? sampleDetail(c) : ''
    compactText = state + when + local + (detail ? ' · ' + detail : current ? ' · New TCP pairs ' + tcp : '') + (cue ? ' · ' + cue : '') + ' ↗'
    showCompact()
    if (current) {
      comparisonExpiry = setTimeout(() => comparison({state:info.state, coverage:c, monitor:info.monitor},false), Math.ceil((18-age)*1000))
    }
    const delta = (label, rx, tx) => '<span role="group" aria-label="' + label + ' · received ' + amount(rx) +
      ' · sent ' + amount(tx) + '">' + label + '<b aria-hidden="true"><span>↓ ' + amount(rx) +
      '</span><i> · </i><span>↑ ' + amount(tx) + '</span></b></span>'
    const caption = (detail || cue || 'Brief connections can go unseen') + local
    const content = '<span><strong>' + state + when + '</strong>' +
      (current ? num(c.seconds,1,' s') + ' · ' : '') + caption + '</span>' +
      (current ? '<span>New TCP pairs<b>' + tcp + '</b></span>' +
        delta('Links',c.linkRx,c.linkTx) + delta('Non-loopback sockets',c.socketRx,c.socketTx) : '')
    for (const node of surfaces) {
      node.hidden = portable || (!available && dialog.contains(node))
      node.dataset.caution = String(partial || !!cue || expired)
      if (node.dataset.render !== content) updateLiveRegion(node,content)
    }
  }

  function observe(frame) {
    const info = frame.connections131 || {state:'unavailable'}
    comparison(info, !!frame.portable)
    outbound(info)
    const page = info.page
    delete info.page
    if (!dialog.open) return
    const disabled = frame.portable || info.state === 'off' || info.state === 'unavailable'
    coverage(info, disabled)
    $('coverage131').textContent = frame.portable ? 'Available on the Mac supervisor only.' :
      info.state === 'off' ? 'Off · see Connection history in the Mac guide to opt in.' :
      disabled ? 'Local history unavailable. Check the Mac guide for setup.' :
      quantity(info.count, 'record') + ' · ' + quantity(info.gaps, 'coverage notice') +
      (Number.isSafeInteger(info.partials) ? ' (' + quantity(info.partials, 'partial sample') + ', ' +
        quantity(info.interruptions, 'interruption') + ', ' + count(info.gaps - info.partials - info.interruptions) + ' other)' : '') +
      ' · ' + count(info.dropped) + (info.dropped === 1 ? ' batch dropped' : ' batches dropped')
    $('capacity131').textContent = disabled ? '' : 'Estimated history at current intake · ' + projected(info.projectedSeconds)
    $('bounds131').textContent = disabled ? '' : 'Last sample ' + time(info.ts) + '. Local retention up to ' + count(info.retentionDays) +
      ' days or ' + count(info.maxRows) + ' rows, whichever comes first. Oldest record ' + time(info.oldest) + '.'
    const d = info.receiptDelivery
    $('receipts131').textContent = disabled ? '' : d ? 'Receipts · ' + count(d.pending) + ' pending · ' +
      count(d.recovered) + ' recovered · ' + quantity(d.errors, 'failed attempt') + ' · ' +
      count(d.overflows) + ' refused' : 'Receipt delivery unknown'
    $('query131').hidden = !!disabled || !!trace
    $('paging131').hidden = !!disabled
    if (disabled) {
      clear()
      trace = ''
      previous = []
      traceBox.hidden = true
      $('traceLabel131').textContent = ''
      $('tools131').textContent = ''
      $('query131').reset()
      return
    }
    if (!pending) {
      for (const d of body.querySelectorAll('details[open]')) review(+d.dataset.index)
      return
    }
    if (page?.request !== pending.request) return
    if (page.error || page.kind !== pending.kind || page.query !== pending.query ||
        page.before !== pending.before || !Array.isArray(page.rows) ||
        (trace && (!page.rows.length || !page.rows.every(row => row &&
          (traceKind === 'flow' ? flowOf(row) : row.caseId) === trace)))) {
      failure('History could not confirm this request.')
      return
    }
    clearTimeout(deadline)
    // The bridge no longer needs to send this snapshot on subsequent frames.
    send('connections131','close')
    rows = page.rows.slice(0,50).filter(r => r && typeof r === 'object')
    pending = null
    next = page.next
    older.disabled = !(Number.isSafeInteger(next) && next > 0 && (!page.before || next < page.before))
    newer.disabled = !stack.length
    status.textContent = (rows.length ? 'Page ' + (stack.length+1) + ' · ' + quantity(rows.length, 'row') : 'No matching records') +
      ' · snapshot ' + time(frame.ts) + ' · Latest refreshes this list'
    if (!trace && ['received','sent','both'].includes(filter.value))
      status.textContent += ' · Includes sampled changes, process-only changes and socket totals. Rows may overlap.'
    if (trace && traceKind === 'flow' && !next && !stack.length) {
      const registered = rows.some(r => r.kind === 'operation')
      const terminal = rows.some(r => r.kind === 'close' || r.kind === 'failed' || r.kind === 'receipt')
      if (!registered && rows.some(r => r.kind === 'receipt')) status.textContent += ' · No start recorded'
      if (!terminal) status.textContent += registered ? ' · No outcome recorded' : ' · No terminal event recorded'
    }
    body.innerHTML = rows.map(entry).join('')
    for (const d of body.children) d.ontoggle = () => { if (d.open) review(+d.dataset.index) }
  }

  function latest() {
    stack = []
    request()
  }
  $('query131').onsubmit = e => {e.preventDefault(); latest()}
  $('latest131').onclick = filter.onchange = latest
  search.oninput = () => {
    clear()
    status.textContent = 'Press Enter or Search to apply.'
  }
  older.onclick = () => {stack.push(next); request()}
  newer.onclick = () => {stack.pop(); request()}
  $('close131').onclick = () => dialog.close()
  dialog.onclose = () => {
    if (dialog.open) return
    clear()
    stack = []
    previous = []
    trace = ''
    traceBox.hidden = true
    $('traceLabel131').textContent = $('tools131').textContent = $('receipts131').textContent = ''
    $('query131').reset()
    coverage(null, true)
    clearTimeout(localReply)
    send('connections131','local-stop')
    pendingLocal = null
    $('limits131').open = false
    $('riskRows131').replaceChildren()
    $('coverage131').textContent = $('capacity131').textContent = $('bounds131').textContent = ''
    send('connections131','close')
    if (origin?.isConnected) origin.focus({preventScroll:true})
    else if (compact) $('miniBody').querySelector('[data-key="connections131"]')?.focus({preventScroll:true})
    origin = null
  }
  function open(button, direction = 'all', term = '') {
    if (!s || dialog.open) return
    origin = button
    filter.value = ({receiving:'received', sending:'sent', both:'both', review:'review'})[direction] || 'all'
    search.value = term.trim().slice(0,64)
    dialog.showModal()
    observe(s)
    if (!$('query131').hidden) {
      latest()
      const first = direction === 'review' && $('riskRows131').querySelector('button:enabled')
      const focus = first || search
      // On small windows keep delivery status in view and keyboard focus visible.
      if (focus.getBoundingClientRect().bottom > dialog.getBoundingClientRect().bottom) {
        $('close131').focus({preventScroll:true})
      } else focus.focus({preventScroll:true})
    }
  }
  function command(button, row) {
    if (!s || dialog.open || !button.isConnected || !isCase(row.id)) return
    origin = button
    filter.value = 'operation'
    dialog.showModal()
    observe(s)
    if (!$('query131').hidden)
      inspect(button, 'flow', row.id, 'Command history · ' + row.name + ' · ' + time(row.start))
  }
  return {open, observe, command, showCompact}
})()
