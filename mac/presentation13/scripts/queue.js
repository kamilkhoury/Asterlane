// Bind only the actions offered by these controls to the native bridge.
function requestInferenceHold() {
  if (s.held) send('resume')
  else send('hold')
}
const pendingQueue126 = new Map()
function queueStatus126(message) {
  for (const id of ['queueReply126', 'queueAlert126', 'queueSignal126']) {
    const el = $(id)
    if (el) el.textContent = message
  }
}
function queueFeedback126(reply) {
  const pending = pendingQueue126.get(reply.revision126)
  if (!pending) return
  pendingQueue126.delete(reply.revision126)
  queueStatus126(pending.name + ' · ' + reply.message)
}
function refreshQueue126() {
  if (!pendingQueue126.size) return
  for (const receipt of s.queueReceipts126 || []) queueFeedback126(receipt)
  for (const [revision126, pending] of pendingQueue126) {
    if (performance.now() - pending.start > 20000)
      queueFeedback126({revision126, message: 'No confirmation · check current job state'})
  }
}
function queueAction(op, id, revision126, desired) {
  const jobs = s.queue.filter(j => j.id === id)
  const now = Date.now() / 1000
  const job = jobs.length === 1 && jobs[0]
  const target = op === 'pin' ? (job.pin > now ? 'Unpinned' : 'Pinned') :
    op === 'cancel' ? 'Canceled' : op === 'pause' && job.state !== 'Paused' ? 'Paused' :
    op === 'continue' && job.state === 'Paused' ? 'Queued' : null
  if (!job || !target || desired !== target || s.portable || !current85() ||
      !(now >= s.ts && now - s.ts <= 15) || !/^[a-f0-9]{32}$/.test(revision126) ||
      job.revision126 !== revision126 || !['Running','Waiting','Queued','Retry','Paused'].includes(job.state)) {
    queueStatus126('Queue target expired · review the latest state')
    return false
  }
  if (pendingQueue126.has(revision126)) return false
  pendingQueue126.set(revision126, { name: job.name, start: performance.now() })
  queueStatus126(job.name + ' · Awaiting confirmation')
  const fields = {revision126, desired, observed: String(s.ts)}
  if (op === 'pause') send('pause', id, fields)
  if (op === 'continue') send('continue', id, fields)
  if (op === 'pin') send('pin', id, fields)
  if (op === 'cancel') send('cancel', id, fields)
  return true
}
function filteredQueue() {
  const v = $('state42').value,
    q = $('qfind').value.toLowerCase()
  return s.queue.filter(
    (j) =>
      (v === 'All' || (v === 'Pending' ? !['Done', 'Error', 'Canceled'].includes(j.state) : v === j.state)) &&
      (j.name + ' ' + j.kind).toLowerCase().includes(q),
  )
}
function priorityCount(value) {
  return Number.isSafeInteger(value) && value >= 0 ? value : null
}
function priorityCurrent() {
  return live13(s.ts, Date.now()/1000) && s.processScanValid === true
}
// Older frames report leases only. A missing new readback must never fall back to leases.
function confirmedReductions(c) {
  if (!priorityCurrent() || c.errors?.includes('offline')) return null
  if (c.decisions) return priorityCount(c.decisions.confirmed)
  return c.errors?.length ? null : priorityCount(c.active?.length)
}
function confirmedWorkers(c) {
  const count = confirmedReductions(c)
  if (count == null) return null
  const pids = c.active.filter(pid => c.ids[pid] && !c.errors.includes(String(pid)))
  return pids.length === count ? pids : null
}
function priorityReason(c, pid) {
  const reason = c.decisions?.reasons?.[pid]
  return priorityCurrent() && typeof reason === 'string' ? reason.trim() : ''
}
function ranked42(c) {
  const filter = $('candidate42').selectedIndex
  if (!filter) return c.ranks
  // Pins can exclude workers from the candidate ranking altogether.
  const ranked = new Map(c.ranks.map((row) => [Number(row[1]), row]))
  const names = new Map(s.jobs.map((row) => [row[1], row[0]]))
  return (filter === 1 ? confirmedWorkers(c) ?? [] : c.pins).map(Number).map((pid) =>
    ranked.get(pid) || [names.get(pid) || 'Unresolved process', pid, null, filter === 1 ? 'Lease' : 'Protected'],
  )
}
function priorityEvidence(c, [name, pid, score, state]) {
  const [pri, nice] = s.priorities?.[pid] || []
  const active = confirmedWorkers(c)
  const failed = active == null || c.errors.includes(String(pid))
  const current = live13(s.ts, Date.now() / 1000) && s.processScanValid === true && !!c.ids[pid]
  const outcome = !current ? 'Identity or sample unavailable' : failed ? 'Unverified' :
    active.includes(String(pid)) ? 'Watchdog confirmed reduction' :
    c.pins.includes(+pid) ? 'Protected until release, exit or restart' :
    state === 'Requested' ? 'No confirmed reduction' : 'No active reduction'
  return '<div data-pid="' + Number(pid) + '" data-birth="' + esc(c.ids[pid]) + '">' +
    detail(name + ' · ' + pid, score == null ? 'Outside ranking' : 'Score ' + score) +
    detail('Observed PRI / nice', current ? (pri ?? '—') + ' / ' + (nice ?? '—') : 'Unavailable') +
    detail('Decision', priorityReason(c, pid) || state) + detail('Outcome', outcome) +
    (current ? exemption(pid) + act46([+pid]) : '') + '</div>'
}
function powerValid120() {
  const stamp = s.power?.stamp, now = Date.now() / 1000
  return stamp > 0 && live13(s.ts, now) && fresh95(stamp, 100) && !clockAhead(stamp, now)
}
function powerStatus() {
  const b = s.power
  if (!Number.isFinite(b.stamp) || b.stamp <= 0) return 'Unavailable'
  if (clockAhead(b.stamp, s.ts) || clockAhead(b.stamp, Date.now() / 1000)) return 'Clock mismatch'
  if (!powerValid120()) return 'Stale'
  if (!Number.isFinite(b.level) || b.level < 0 || b.level > 100) return 'Unavailable'
  return ''
}
function powerLast() {
  const b = s.power
  if (powerStatus() !== 'Stale' || !Number.isFinite(b.level) || b.level < 0 || b.level > 100)
    return 'No current reading'
  return 'Last ' + pc(b.level) + ' · ' + ago(b.stamp)
}
function compactGroup126(metric) {
  const leader = order(aggregate(s.jobs), metric)[0]
  if (!leader || leader[metric] == null) return []
  return s.jobs.filter(row => row[0] === leader[0])
    .map(row => [row[1], s.control.ids?.[row[1]]]).sort((a,b) => a[0] - b[0])
}
function inspectPeek126(button) {
  const key = button.dataset.key
  if (key === 'connections') return openClients126()
  if (s.portable) return go('jobs')
  const group = compactGroup126(key === 'cpuTop' ? 4 : 6)
  if (!priorityCurrent() || !group.length || group.some(([, birth]) => !birth) ||
      button.dataset.revision !== JSON.stringify(group)) {
    $('miniNote').textContent = 'Workload changed or unavailable · review the current group'
    return
  }
  panel46(group.map(([pid]) => pid))
}
// Each compact tab has its own viewport. Never scroll on a telemetry refresh.
const compactOffsets = [0, 0, 0, 0]
function mini42(tiles, lead, top) {
  const peek = (id, key, label, v, power = null) => {
    let value = esc(v)
    if (power && !power.status) {
      value = id === 'flow' ? power143.metric(power,'net',power.signed)
        : power143.metric(power,'input',power.input)+' / '+power143.metric(power,'load',power.load)
    }
    const metric = id === 'cpuTop' ? 4 : id === 'memory' ? 6 : null
    const action = metric || id === 'connections' ? 'inspectPeek126(this)' : 'go(&quot;' + key + '&quot;)'
    const revision = metric ? ' data-revision="' + esc(JSON.stringify(compactGroup126(metric))) + '"' : ''
    return '<button class="peek" data-key="' + id + '"' + revision + ' onclick="' + action + '">' +
      esc(label) + '<b>' + value + ' ↗</b></button>'
  }
  let content
  if (miniPage === 0) {
    content = '<div class="grid">' + tiles + '</div>' +
      peek('free', 'storage', 'Free storage', spaceGB(s.local[1])) +
      peek('cpuTop', 'jobs', 'CPU · 100% per core', top(4)) +
      peek('output', 'inference', 'Output', speed(inferenceDisplay(s).rate))
  } else if (miniPage === 1) {
    content = miniLead() +
      peek('gpu', 'inference', 'Host GPU', pc(s.gpu)) +
      peek('connections', 'map', 'Inference clients', s.clients?.length ?? 'Unknown') +
      peek('cpuTop', 'jobs', 'CPU · 100% per core', top(4)) +
      peek('memory', 'jobs', 'Memory', top(6)) +
      peek('priority', s.portable ? 'jobs' : 'priorities', 'Priority changes', s.portable ? 'Read only' : confirmedReductions(s.control) ?? 'Unknown') +
      peek('stage', 'continuity', 'Protection stage', s.continuity.stage)
  } else if (miniPage === 2) {
    const ledger = s.downloads85?.ledger14
    content = miniLead() +
      peek('downloads', 'downloads', 'Transfer tasks', ledger ? ledgerSummary14(ledger) : 'Unavailable') +
      (Array.isArray(ledger?.history) ? '<button class="peek" data-key="history136" onclick="showHistory136()">Download history<b>' +
        ledger.history.length + ' records ↗</b></button>' : '') +
      (s.portable ? '' : '<button class="peek" data-key="connections131" aria-haspopup="dialog" aria-controls="connections131" onclick="historyConnections131.open(this)">Connection history<b class="captureMini134">Inspect ↗</b></button>') +
      peek('free', 'storage', 'Free storage', spaceGB(s.local[1])) +
      peek('io', 'storage', 'Reads / writes', rate(s.read) + ' / ' + rate(s.write)) +
      smbPanel138.peek() +
      peek('lan', 'network', 'Ethernet ↓ / ↑', rate52(s.lanRx) + ' / ' + rate52(s.lanTx)) +
      peek('wifi', 'network', 'Wi-Fi ↓ / ↑', rate52(s.wifiRx) + ' / ' + rate52(s.wifiTx)) +
      peek('route', 'network', 'IPv4 route · Bluetooth', status52().route + ' · ' + status52().bt.label) +
      peek('shares', 'storage', 'Mounted shares', mountedCount95()) +
      (s.portable ? '' : peek('running', 'queue', 'Running tasks', s.queue.filter((j) => j.state === 'Running').length))
  } else {
    const reading = power143.read()
    const {status,display,when} = reading
    const waiting = !when && status
    content = miniLead() +
      peek('input', 'system', when ? 'Last input / demand' : 'Input / demand', waiting || display.input + ' / ' + display.load, reading) +
      peek('flow', 'system', when ? 'Last battery flow' : 'Battery flow', waiting || display.signed, reading) +
      peek('thermal', 'overview', 'Thermal · ' + (current85() ? s.thermal ?? 'Unknown' : 'Stale'), thermal142.compactSummary()) +
      peek('ram', 'continuity', 'RAM headroom', gb(s.continuity.head)) +
      peek('findings', 'signals', 'Findings', assessment().count ?? 'Unknown')
  }
  $('mini').className = miniPage === 0 ? 'full' : ''
  const body = $('miniBody')
  const lastTab = Number(body.dataset.view)
  if (lastTab !== miniPage && lastTab in compactOffsets) compactOffsets[lastTab] = body.scrollTop
  body.dataset.view = miniPage
  if (body.dataset.render !== content) updateLiveRegion(body, content)
  if (miniPage === 2) historyConnections131.showCompact()
  if (lastTab !== miniPage) body.scrollTop = compactOffsets[miniPage]
  $('miniNote').innerHTML = badge(lead.level) + esc(lead.title)
  Array.from($('miniTabs').children).forEach((b, i) => b.setAttribute('aria-pressed', i === miniPage))
}

// Each map sample carries its own identifiers. Never reconstruct one from a replay PID.
const dimensions43 = {
  3: ['CPU', (v) => num(v, 1, '%')],
  4: ['Memory', gb],
  5: ['Reads', rate],
  6: ['Writes', rate],
  7: ['Growth', rate],
  10: ['GPU time', (v) => num(v, 1, ' ms/s')],
}
let field43 = 3,
  details43 = null,
  asked43 = '',
  askedTime43 = 0,
  liveTarget43 = '',
  busy43 = false,
  receipts43 = [],
  attempt43 = null,
  pending43 = '',
  sticky43 = null
function rank43(rows) {
  return rows.slice().sort((a, b) => (b[field43] ?? -Infinity) - (a[field43] ?? -Infinity))
}
function show43(r) {
  return dimensions43[field43][1](r[field43])
}
function move43(n) {
  $('mapQuery').value = ''
  mode42 = 'process'
  focusPid(n)
}
function priorities43(f) {
  const rs = rank43(f.jobs.filter((r) => r[field43] != null && r[field43] > 0)).slice(0, 5)
  const gt = f.device
  $('gpuNote44').textContent =
    field43 !== 10 || mode42 !== 'process'
      ? ''
      : !gt?.available
        ? 'Per-process counters unavailable on this platform.'
        : !Object.keys(gt.scores || {}).length
          ? 'Waiting for paired GPU counters…'
          : 'Measured GPU time · ms per second over ' +
            num(gt.interval, 1, ' s') +
            ' · ' +
            gt.heavy +
            ' clients ≥30 ms/s · ' +
            (gt.limited
              ? 'Background work deferred'
              : gt.watching
                ? 'Watching contention'
                : 'Normal scheduling') +
            '. GPU work can overlap.'
  $('rankStrip').innerHTML =
    mode42 === 'process'
      ? rs
          .map(
            (r) =>
              '<button aria-current="' +
              (r[1] === focus42) +
              '" onclick="move43(' +
              r[1] +
              ')" title="' +
              esc(r[0]) +
              ' · PID ' +
              r[1] +
              ' · Relative to the leading process"><span>' +
              esc(r[0]) +
              '</span><small>PID ' + r[1] + '</small><b>' +
              esc(show43(r)) +
              '</b><i style="background:var(--info102);width:' +
              (rs[0][field43] > 0 ? cap84(100 * r[field43] / rs[0][field43]) : 0) +
              '%"></i></button>',
          )
          .join('')
      : ''
  $('resource43').hidden = mode42 !== 'process'
}
function token43(f, pid) {
  return f && f.ids?.[pid] ? pid + '/' + f.ids[pid] : ''
}
function nowAllowed43(t) {
  return (
    !!t &&
    tab === 'map' &&
    !heldFrames &&
    !compact &&
    !s.portable &&
    Math.abs(Date.now() / 1000 - s.ts) < 12 &&
    t === token43(tape.at(-1), t.split('/')[0]) &&
    t === liveTarget43
  )
}
function taskDetails(data) {
  if (data.token !== liveTarget43 || !nowAllowed43(data.token)) return
  details43 = data
  renderCommands43()
}
function renderCommands43() {
  const area = $('actionLine'),
    t = liveTarget43
  area.replaceChildren()
  if (!nowAllowed43(t)) {
    area.textContent = heldFrames
      ? 'Replay is read-only. Return live to control a current process.'
      : s.portable
        ? 'Process control requires the native Mac app.'
        : !t
          ? 'System or unavailable process identity. Controls disabled.'
          : 'Waiting for current readings.'
    return
  }
  if (!window.webkit?.messageHandlers?.pulse) {
    area.textContent = 'Native process control is unavailable.'
    return
  }
  if (!details43 || details43.token !== t) {
    area.textContent = 'Checking process identity…'
    return
  }
  const pid = +t.split('/')[0],
    pin = s.control.pins.includes(pid)
  if (pin || !details43.reason) {
    const protect = document.createElement('button')
    protect.id = 'protect43'
    protect.textContent = pin ? 'Unprotect' : 'Protect'
    protect.title = 'Exclude from automatic priority lowering and block manual termination until unprotected.'
    protect.disabled = busy43
    protect.onclick = () => {
      if (!nowAllowed43(t) || busy43) return
      asked43 = ''
      details43 = null
      send('protect', t)
      area.textContent = 'Checking updated protection…'
    }
    area.append(protect)
  }
  if (pin || details43.reason) {
    area.append(
      document.createTextNode(pin ? 'Protected from priority changes and stop actions.' : details43.reason),
    )
    return
  }
  const gui = details43.app === '1'
  const diagnose = document.createElement('button')
  diagnose.textContent = 'Check waits'
  diagnose.id = 'study44'
  diagnose.disabled = busy43 || !!(s.waitStudy?.token && !s.waitStudy?.ts)
  diagnose.onclick = () => {
    if (nowAllowed43(t)) send('study', t)
  }
  area.append(diagnose)
  const actions = [
    ['stop', gui ? 'Quit app' : 'Stop · TERM', ''],
    ['force', 'Force kill', 'danger'],
  ]
  const current = s.jobs.find((r) => r[1] === pid)
  if (current && current[0] === 'Qwen · Local') {
    const btn = document.createElement('button')
    btn.textContent = s.held ? 'Resume service' : 'Pause service'
    btn.onclick = () => {
      if (nowAllowed43(t)) requestInferenceHold()
    }
    area.append(btn)
  }
  if (current && current[0] !== 'Qwen · Local')
    actions.unshift(current[3].startsWith('T') ? ['resume', 'Resume', ''] : ['pause', 'Pause', ''])
  if (gui) actions.splice(1, 0, ['restart', 'Restart', 'reopen'])
  if (gui) actions.push(['hardRestart', 'Force restart', 'danger'])
  const note = document.createElement('small')
  note.textContent =
    'PID ' + t.split('/')[0] + ' · ' + details43.name + (gui ? ' · app' : ' · single process')
  area.append(note)
  for (let [op, label, style] of actions) {
    const b = document.createElement('button')
    b.className = style
    b.dataset.action = op
    b.textContent = label
    b.disabled = busy43
    b.onclick = () => {
      if (busy43 || !nowAllowed43(t) || details43?.token !== t) return
      busy43 = true
      pending43 = t
      attempt43 = { t: s.ts, cpu: s.cpu, head: s.continuity.head, rate: s.liveRate, name: details43.name }
      renderCommands43()
      send('recovery', op + '/' + t)
    }
    area.append(b)
  }
}
function taskReport(d) {
  if (d.token !== pending43) return
  busy43 = d.phase === 'waiting'
  let summary = d.action + ' · ' + attempt43.name + ' #' + d.token.split('/')[0] + ' — ' + d.status
  $('result46').textContent = summary
  if ($('panel46').open) list46()
  $('actionStatus').textContent = summary
  $('actionStatus').className = ['blocked', 'timeout'].includes(d.phase) ? 'warn43' : ''
  if (!busy43) {
    let receipt = {
      text: summary,
      before: attempt43,
      after: null,
      when: Date.now() / 1000,
      compare: ['exited', 'existing', 'reopened'].includes(d.phase),
    }
    receipts43.unshift(receipt)
    receipts43.length = Math.min(20, receipts43.length)
    pending43 = ''
    attempt43 = null
    asked43 = ''
    details43 = null
    updateReceipts43()
  }
  renderCommands43()
}

function observedPriority(c) {
  if (!live13(s.ts, Date.now()/1000) || s.processScanValid !== true)
    return note53('Waiting for fresh process readings. Saved interventions remain available below.')
  const rows = s.jobs.filter(r => Number.isFinite(r[4]) && r[4] >= 0)
    .sort((a,b) => b[4] - a[4] || a[1] - b[1]).slice(0,8)
  if (!rows.length) return note53('No process CPU readings in this sample.')
  const active = confirmedWorkers(c)
  return note53('Highest measured CPU, including work outside the candidate list. 100% equals one core.') +
    table53(['Process', 'PID', 'CPU', 'PRI', 'Nice', 'Scheduler state'], rows.map(([name,pid,,,cpu]) => {
      const [pri,nice] = s.priorities?.[pid] || []
      const reason = priorityReason(c,pid)
      const state = active == null || c.errors.includes(String(pid)) ? 'Unverified' :
        !c.ids[pid] ? 'Identity unavailable' :
        active.includes(String(pid)) ? 'Reduced' :
        c.pins.includes(pid) ? 'Protected' : !c.enabled ? 'Observation only' :
        reason || (c.ranks.some(r => r[1] === pid) ? 'Ranked' : 'Outside ranking')
      const text = reason && reason !== state ? state + ' · ' + reason : state
      return [name,pid,num(cpu,1,'%'),pri ?? '—',nice ?? '—',text]
    }))
}
