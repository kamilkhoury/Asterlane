// Shared transfer evidence. Observations never acquire job controls.
const groups14 = [
  ['active', 'Active', 'Current transfer tasks', 'M4 15v5h16v-5M12 3v12m-5-5 5 5 5-5'],
  ['background', 'Background', 'System and application tasks', 'M3 7l9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4'],
  ['unattributed', 'Unattributed', 'Traffic observations · task unconfirmed', 'M3 12h4l3-8 4 16 3-8h4'],
  ['history', 'History', 'Download history · newest first', 'M4 4v6h6M4 10a8 8 0 1 1 0 5M12 7v6l4 2'],
  ['coverage', 'Coverage', 'Sources and limitations', 'M12 3l8 3v6q0 5-8 9-8-4-8-9V6zM8 12l3 3 5-6'],
]
const view14 = { group: 'active', page: 0, term: '', size: 6 }
let focusHistory136 = false
function clearHistory136() {
  for (const id of ['source136', 'outcome136', 'find85']) $(id).value = ''
  view14.page = 0
  downloads85()
}
function showHistory136() {
  view14.group = 'history'
  view14.page = 0
  focusHistory136 = true
  go('downloads')
}
for (const id of ['openHistory136','modelHistory136'])
  $(id).insertAdjacentHTML('afterbegin', icon('history'))

window.destinationFeedback136 = ({message}) => {
  $('reply136').textContent = typeof message === 'string' ? message : 'Destination unavailable.'
}
function historyRequest136() {
  const report = s?.downloads85?.ledger14
  if (s?.portable || compact || tab !== 'downloads' || view14.group !== 'history' ||
      $('transfers123').hidden || !fresh14(report?.ts)) {
    window.destinationFeedback136({message:'Wait for a fresh local report.'})
    return null
  }
  return report
}
$('remember136').onclick = () => {
  const report = historyRequest136()
  if (typeof report?.remember136 !== 'boolean') return
  $('reply136').textContent = ''
  send('remember136', report.remember136 ? 'off' : 'on')
}
$('items14').addEventListener('click', event => {
  const button = event.target.closest('button[data-destination]')
  if (!button) return
  event.stopPropagation()
  const report = historyRequest136()
  if (!report) return
  const id = button.dataset.destination
  const matches = report.history.filter(row => row.id === id)
  if (!/^[0-9a-f]{32}$/.test(id) || matches.length !== 1 || matches[0].location136 !== true) {
    window.destinationFeedback136({message:'This record no longer has a unique destination.'})
    return
  }
  $('reply136').textContent = ''
  send('destination136', id)
})

function historyFilters136(report, current) {
  const visible = view14.group === 'history'
  $('historyTools136').hidden = !visible
  if (!visible) return
  const button = $('remember136')
  button.hidden = s.portable || typeof report.remember136 !== 'boolean'
  button.disabled = !current
  button.setAttribute('aria-pressed', String(report.remember136 === true))
  const retention = 'Up to 256 records over seven days. A signal ending does not confirm a saved file.'
  const privacy = retention + (button.hidden ? '' :
    report.remember136 ? ' Future destinations are kept privately on this Mac.' :
    ' Destination recording is off by default. Turn it on to remember future locations locally.')
  if ($('privacy136').textContent !== privacy) $('privacy136').textContent = privacy
  for (const [id, field, label] of [['source136','source','All sources'], ['outcome136','state','All outcomes']]) {
    const select = $(id), selected = select.value
    const values = [...new Set([selected, ...report.history.map(row => row[field])].filter(Boolean))].sort()
    const key = JSON.stringify(values)
    if (select.dataset.options !== key) {
      select.replaceChildren(new Option(label,''), ...values.map(v => new Option(v,v)))
      select.value = selected
      select.dataset.options = key
    }
  }
}
function driveLabel136(row) {
  const drive = typeof row.drive136 === 'string' && /^Drive [12]$/.test(row.drive136) ? row.drive136 : ''
  const folder = typeof row.modelKey136 === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_ .-]{0,199}$/.test(row.modelKey136)
    ? row.modelKey136 : ''
  return [drive,folder].filter(Boolean).join(' · ')
}

function fresh14(t, ttl = 18) {
  return !document.body.classList.contains('stale') &&
    Number.isFinite(t) && s.ts >= t && s.ts - t <= ttl
}
function ledgerSummary14(report) {
  if (!fresh14(report.ts) || !Array.isArray(report.rows)) return 'No current report'
  return ['active', 'background'].map(g =>
    report.rows.filter(r => r.group === g && fresh14(r.ts, r.ttl)).length + ' ' + g
  ).join(' · ') + (report.commands?.length ? ' · ' + report.commands.length + (report.commands.length === 1 ? ' command' : ' commands') : '')
}
function pick14(group) {
  view14.group = group
  view14.page = 0
  downloads85()
  $('tab14-' + group).focus({preventScroll:true})
}
function turn14(step) {
  view14.page += step
  downloads85()
  $('records14').focus({preventScroll:true})
}
for (const [i, [group, label, , path]] of groups14.entries()) {
  const tab = document.createElement('button')
  tab.id = 'tab14-' + group
  tab.setAttribute('role', 'tab')
  tab.setAttribute('aria-controls', 'records14')
  tab.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + path +
    '"/></svg><span>' + label + '</span><b>—</b><small></small>'
  tab.onclick = () => pick14(group)
  tab.onkeydown = e => {
    const n = groups14.length
    const index = {ArrowLeft:(i+n-1)%n, ArrowRight:(i+1)%n, Home:0, End:n-1}[e.key]
    if (!Number.isInteger(index)) return
    e.preventDefault()
    pick14(groups14[index][0])
  }
  $('tabs14').append(tab)
}

function advances14(row) {
  return row.moving === true && fresh14(row.ts, 10) && fresh14(row.ts, row.ttl)
}
function signal14(tab, group, rows, current) {
  const count = condition => rows.filter(condition).length
  const moving = current && ['active', 'background'].includes(group) ? count(advances14) : 0
  const gaps = group === 'coverage' ? count(r => !['Observed', 'Observing'].includes(r.state)) : 0
  const old = count(r => !fresh14(r.ts, r.ttl))
  const failed = count(r => ['Failed', 'Error'].includes(r.state))
  const apple = count(r => r.source === 'Apple')
  const process = count(r => r.source === 'Process')
  let label
  if (!current && group !== 'history') label = 'Report stale'
  else if (!rows.length) label = 'No records'
  else if (group === 'history') label = failed ? failed + ' failed' : 'Past outcomes'
  else if (group === 'coverage') label = gaps ? gaps + ' limited' : 'Reporting'
  else if (moving) label = moving + ' advancing'
  else if (old) label = old + ' older'
  else if (group === 'active') label = 'Awaiting growth'
  else if (group === 'background') label = apple === rows.length ? 'Software Update' : 'System & apps'
  else label = process === rows.length ? 'Process activity' : process ? 'Files & activity' : 'File activity'
  tab.classList.toggle('advancing14', !!moving)
  tab.classList.toggle('limited14', !!gaps && current)
  tab.querySelector('b').textContent = current || group === 'history' ? rows.length : '—'
  tab.querySelector('small').textContent = label
}
function marker14(row, coverage) {
  const path = coverage ? 'M4 6h16M4 12h16M4 18h16M9 3v6M15 9v6M9 15v6' :
    row.source === 'Process' ? 'M2 12h5l3-8 4 16 3-8h5' :
    row.source === 'Apple' ? 'M4 17V5h16v12H4M9 21h6M12 5v8m-3-3 3 3 3-3' :
    row.source === 'Model worker' ? 'M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10' :
    row.source === 'Managed CLI' ? 'M3 5h18v14H3zM6 9l3 3-3 3M12 15h5' :
    'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h4'
  return '<svg class="mark14" viewBox="0 0 24 24" aria-hidden="true"><path d="' + path + '"/></svg>'
}
function record14(row, current, coverage) {
  const history = view14.group === 'history'
  const live = current && fresh14(row.ts, row.ttl) && !history
  const exact = n => Number.isSafeInteger(n) && n >= 0
  const total = exact(row.total) && row.total > 0 && exact(row.bytes) && row.bytes <= row.total
  const fraction = Number.isFinite(row.fraction) && row.fraction >= 0 && row.fraction <= 1
  const pct = fraction ? row.fraction * 100 : total ? 100 * row.bytes / row.total : null
  const moving = live && advances14(row)
  const status = !history && (!current || (!live && !coverage)) ? 'Last seen · ' + row.state : row.state
  const heading = coverage ? row.detail : [row.app, row.source,
    exact(row.pid) ? 'PID ' + row.pid : '', row.confidence].filter(Boolean).join(' · ')
  const count = value => value < 1000 ? value + ' B' : bytes(value)
  const metric = pct != null ? meterPercent(pct) + '% ' + (fraction ? 'operation' : (row.domain || '').toLowerCase()) :
    live && Number.isFinite(row.rate) ? rate(row.rate, true) :
    exact(row.bytes) ? count(row.bytes) + ' ' + (row.domain || '') : history ? 'Size unknown' : ''
  const measured = !fraction && total
    ? [count(row.bytes) + ' / ' + count(row.total), live && row.rate > 0 ? rate(row.rate, true) : '']
        .filter(Boolean).join(' · ') : ''
  const track = pct != null || moving ? receivedMeter(pct, moving, row.name, live || history ? row.state : null) : ''
  const checked = !fraction && exact(row.verified) && total && row.verified <= row.total
  const verification = checked ? '<span class="checked153">' +
    receivedMeter(100 * row.verified / row.total, false, row.name + ' verified bytes') + '</span>' : ''
  const verify = checked
    ? '<span class="verify109">Verified · ' + meterPercent(100 * row.verified / row.total) + '%</span>' : ''
  const when = t => Number.isFinite(t) && t > 0 ? new Date(t * 1000).toLocaleString() : 'Unavailable'
  const destination = history && driveLabel136(row)
  const located = history && row.location136 === true && /^[0-9a-f]{32}$/.test(row.id) && !s.portable
  const evidence = coverage ? [['Last report',when(row.ts)]] : [
    ['Evidence',row.reason || 'No additional evidence'], ['Start / first seen',when(row.start)],
    ['Last event',when(row.ts)], ['Measurement',row.domain || 'Unknown'],
    ['Control', row.source === 'Process' ? 'Traffic only · file unknown' :
      row.source === 'Apple' ? 'System-managed stage' : row.app || row.source || 'Unknown'],
    ...(fraction ? [['Operation',metric]] : [
      ['Observed bytes',exact(row.bytes) ? row.bytes.toLocaleString() + ' B' : 'Unknown'],
      ['Total',total ? row.total.toLocaleString() + ' B' : 'Unknown'],
    ]),
    ...(exact(row.verified) ? [['Verified bytes',row.verified.toLocaleString() + ' B']] : []),
    ['PID',exact(row.pid) ? row.pid : 'Unknown'], ['Record',row.id],
  ]
  const date = history ? '<small class="date136">' + esc(when(row.ts)) + '</small>' : ''
  const record = '<summary onclick="event.stopPropagation()">' + marker14(row, coverage) + '<span class="name14"><bdi>' + esc(row.name) + '</bdi><small>' +
    esc(heading) + '</small>' + date + '</span><span class="state14"><b>' + esc(status) +
    '</b><small>' + esc(metric) + '</small>' + verify + '</span>' + track + verification +
    (measured ? '<span class="amount14">' + esc(measured) + '</span>' : '') + '</summary><dl>' +
    evidence.map(([k,v]) => '<div><dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd></div>').join('') + '</dl>'
  if (!history) return record
  const location = destination || (located ? 'On this Mac or a mounted drive' : 'Destination unknown')
  const action = located ? '<button type="button" aria-haspopup="dialog" data-destination="' + row.id +
    '" aria-label="View destination for ' + esc(row.name) + '"' + (current ? '' : ' disabled') +
    '>View destination</button>' : ''
  return '<details>' + record + '</details><div class="place136"><small>' + esc(location) + '</small>' + action + '</div>'
}
// A command can finish between samples. Keep recent results above all transfer tabs.
function commands133(report, term) {
  const list = $('commandRows133')
  const previous = new Map([...list.children].map(button => [button.dataset.key, button]))
  const focused = list.contains(document.activeElement) ? document.activeElement : null
  const seen = new Set()
  let index = 0
  const clock = t => Number.isFinite(t) && t > 0 ? new Date(t * 1000).toLocaleString() : 'Unknown'
  const items = Array.isArray(report?.commands) ? report.commands.slice(0,6) : []
  for (const item of items) {
    if (!item || typeof item.id !== 'string' || !/^[0-9a-f]{32}$/.test(item.id) || seen.has(item.id)) continue
    seen.add(item.id)
    const label = [item.tool, item.verb].filter(Boolean).join(' ') || item.source || 'Terminal'
    const name = item.name || label
    const verified = item.verified === true && item.state === 'Exit 0'
    const check = verified ? 'Archive verified' +
      (Number.isSafeInteger(item.files) && item.files >= 0 ? ' · ' + item.files.toLocaleString() + (item.files === 1 ? ' file' : ' files') : '') : ''
    if (term && ![label,name,item.source,item.state,check].join(' ').toLowerCase().includes(term)) continue
    const running = item.state === 'Running'
    const current = running && fresh14(report.ts) && Math.abs(Date.now()/1000-report.ts) < 18
    const start = item.start, end = current ? report.ts : item.end
    const valid = Number.isFinite(start) && start > 0 && Number.isFinite(end) && end >= start
    const span = end - start
    const duration = valid ? ' · ' + (span === 0 ? '<1s' :
      span < 60 && !Number.isInteger(span) ? span.toFixed(3) + 's' : readDuration(span)) : ''
    const ended = valid && new Date(start*1000).toDateString() === new Date(end*1000).toDateString()
      ? new Date(end*1000).toLocaleTimeString() : clock(end)
    const status = running && !current ? 'Last seen running' : item.state || 'Unknown'
    const timing = 'Started ' + clock(start) + (current ? (valid ? ' · elapsed' : ' · duration unknown') :
      running || end == null ? ' · end unknown' : ' · ended ' + (valid ? ended : 'Unknown')) + duration
    const button = previous.get(item.id) || document.createElement('button')
    if (!button.dataset.key) {
      button.dataset.key = item.id
      button.setAttribute('aria-haspopup','dialog')
      button.setAttribute('aria-controls','connections131')
      button.innerHTML = marker14({source:'Managed CLI'},false) +
        '<span><bdi></bdi><small></small></span><span><strong></strong><small></small></span><i aria-hidden="true">↗</i>'
    }
    button.onclick = () => historyConnections131.command(button, item)
    const text = [name, (name === label ? '' : label + ' · ') + timing, status, check || 'Command only']
    button.querySelectorAll('bdi,small,strong').forEach((node,i) => {
      if (node.textContent !== text[i]) node.textContent = text[i]
    })
    button.dataset.state = verified ? 'verified' : current ? 'running' :
      ['Held','Incomplete','Failed'].includes(status) ? 'attention' : 'past'
    if (list.children[index] !== button) list.insertBefore(button, list.children[index] || null)
    previous.delete(item.id)
    index++
  }
  for (const button of previous.values()) button.remove()
  $('commands133').hidden = !index
  if (focused && document.activeElement !== focused)
    (focused.isConnected ? focused : $('find85')).focus({preventScroll:true})
}

// Same physical interfaces and five-minute window as Compact. Inspection changes no job.
const traffic153 = (() => {
  const plot = $('trafficPlot153'), chart = plot.querySelector('svg'), marker = plot.querySelector('i')
  const follow = $('follow153'), peak = $('peak153')
  let samples = [], selected = null, maximum = null, end = 0, scale = 0
  const x = t => (t - end + 300) / 300
  const valid = value => Number.isFinite(value) && value >= 0
  const y = (value, sign) => 56 + sign * (value / (scale || 1)) * 52
  function inspect(time) {
    const index = samples.findIndex(row => row[0] === time)
    selected = index < 0 ? null : time
    const point = samples[index < 0 ? samples.length - 1 : index]
    const [at, rx, tx] = point || []
    const when = !point ? 'No readings' :
      (selected !== null ? 'Held' : fresh14(at, 10) ? 'Latest' : 'Last seen') + ' · ' + stamp(at)
    const read = v => valid(v) ? rate52(v, true) : 'N/A'
    $('receive153').textContent = read(rx)
    $('send153').textContent = read(tx)
    $('instant153').textContent = when
    marker.hidden = !point
    if (point) {
      marker.style.left = (100 * x(at)) + '%'
      for (const [key,value,sign] of [['rx',rx,-1], ['tx',tx,1]]) {
        marker.classList.toggle(key, valid(value))
        if (valid(value)) marker.style.setProperty('--' + key, 100 * y(value, sign)/112 + '%')
      }
    }
    follow.setAttribute('aria-pressed', String(selected === null))
    plot.setAttribute('aria-valuenow', Math.max(0, samples.indexOf(point)))
    plot.setAttribute('aria-valuetext', when + ', receive ' + (valid(rx) ? read(rx) : 'unknown') +
      ', send ' + (valid(tx) ? read(tx) : 'unknown'))
  }
  peak.onclick = () => { inspect(maximum?.[0]); plot.focus({preventScroll:true}) }
  follow.onclick = () => inspect(null)
  plot.onkeydown = e => {
    if (!samples.length) return
    const last = samples.length - 1
    const i = selected === null ? last : samples.findIndex(row => row[0] === selected)
    const key = {Home:0, End:last, ArrowLeft:i-1, ArrowDown:i-1, ArrowRight:i+1, ArrowUp:i+1}[e.key]
    if (e.key !== 'Escape' && !Number.isInteger(key)) return
    e.preventDefault()
    e.stopPropagation()
    inspect(e.key === 'Escape' ? null : samples[Math.max(0,Math.min(last,key))][0])
  }
  function choose(e) {
    if (!samples.length) return
    const box = plot.getBoundingClientRect(), target = end - 300 + (e.clientX - box.left) * 300 / box.width
    const closest = samples.reduce((a,b) => Math.abs(a[0]-target) < Math.abs(b[0]-target) ? a : b)
    if (selected !== closest[0]) inspect(closest[0])
  }
  plot.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return
    plot.focus({preventScroll:true})
    plot.setPointerCapture(e.pointerId)
    choose(e)
  }
  plot.onpointermove = e => { if (plot.hasPointerCapture(e.pointerId)) choose(e) }
  return () => {
    end = s.ts
    const points = []
    for (const [t, row] of buffer) {
      if (Number.isFinite(t) && t >= end - 300 && t <= end)
        points.push([t, row.physicalRx, row.physicalTx])
    }
    points.sort((a,b) => a[0] - b[0])
    samples = points.filter(([,rx,tx]) => valid(rx) || valid(tx))
    maximum = null
    scale = 0
    for (const point of samples) {
      const [,rx,tx] = point
      if (valid(rx) && (!maximum || rx >= maximum[1])) maximum = point
      scale = Math.max(scale, valid(rx) ? rx : 0, valid(tx) ? tx : 0)
    }
    // Both directions have the same linear scale. Close at gaps and keep singletons visible.
    function trace(column, sign, color) {
      let area = '', line = '', start = null, previous, path
      function close() {
        if (start === null) return
        line += path + 'h.01'
        area += path + 'V56H' + start + 'Z'
        start = null
      }
      for (const point of points) {
        const t = point[0], value = point[column]
        if (!valid(value) || traceGap85(previous,t)) close()
        if (!valid(value)) continue
        const px = (800*x(t)).toFixed(2), py = y(value, sign).toFixed(2)
        if (start === null) { start = px; path = 'M' } else path += 'L'
        path += px + ' ' + py
        previous = t
      }
      close()
      return '<g style="color:' + color + '"><path d="' + area + '" fill="currentColor" opacity=".14"/>' +
        '<path d="' + line + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" ' +
        'stroke-linecap="round" vector-effect="non-scaling-stroke"' +
        (sign > 0 ? ' stroke-dasharray="5 3"' : '') + '/></g>'
    }
    chart.innerHTML = trace(1,-1,'var(--action)') + trace(2,1,sendInk152)
    peak.disabled = !maximum
    peak.textContent = maximum ? 'Peak ↓ ' + rate52(maximum[1]) : 'Peak unavailable'
    peak.title = maximum ? 'Inspect peak receive at ' + stamp(maximum[0]) : 'No receive samples'
    $('edge153').textContent = stamp(end)
    plot.setAttribute('aria-valuemax', Math.max(0, samples.length-1))
    plot.setAttribute('aria-disabled', String(!samples.length))
    inspect(selected)
  }
})()

function renderLedger14(d, term) {
  traffic153()
  const report = d.ledger14
  const available = report && [report.rows, report.history, report.coverage].every(Array.isArray)
  commands133(available && !s.portable ? report : null, term)
  $('openHistory136').hidden = $('modelHistory136').hidden = !available
  $('ledger14').hidden = !available
  if (!available) return
  const current = fresh14(report.ts)
  const coverage = view14.group === 'coverage'
  renderSensors14(coverage, term)
  historyFilters136(report, current)
  const all = {active:[], background:[], unattributed:[], history:[], coverage:[]}
  for (const row of [...report.rows, ...report.history, ...report.coverage]) {
    const fields = [row.name,row.app,row.source,row.pid,row.detail,row.reason,row.state,row.id,row.confidence]
    if (row.group === 'history') fields.push(driveLabel136(row))
    if (term && !fields.join(' ').toLowerCase().includes(term)) continue
    const group = row.group || 'coverage'
    if (Object.hasOwn(all, group)) all[group].push(row)
  }
  for (const [group, , title] of groups14) {
    const tab = $('tab14-' + group)
    const selected = view14.group === group
    tab.tabIndex = selected ? 0 : -1
    tab.setAttribute('aria-selected', selected)
    signal14(tab, group, all[group], current)
    if (selected) {
      $('records14').setAttribute('aria-labelledby', tab.id)
      $('group14').textContent = title
    }
  }
  $('health14').textContent = [current ? 'Updated ' + stamp(report.ts) : 'Report stale',
    report.truncated ? report.truncated + ' history entries omitted' : '',
    !report.persistent ? 'Session only' : ''].filter(Boolean).join(' · ')
  const {group, size} = view14
  const history = group === 'history'
  const source = history ? $('source136').value : ''
  const outcome = history ? $('outcome136').value : ''
  const rows = history ? all.history.filter(row => (!source || row.source === source) && (!outcome || row.state === outcome))
    .sort((a,b) => b.ts-a.ts || a.id.localeCompare(b.id)) : coverage ? all[group] : orderedTransfers(all[group])
  const query = JSON.stringify([term,source,outcome])
  if (query !== view14.term) {
    view14.term = query
    view14.page = 0
  }
  view14.page = Math.max(0,Math.min(view14.page,Math.ceil(rows.length / size)-1))
  const box = $('items14')
  const prev = new Map([...box.children].map(node => [node.dataset.key, node]))
  const focus = box.contains(document.activeElement) ? document.activeElement : null
  const focusedKey = focus?.closest('[data-key]')?.dataset.key
  if (focusedKey && view14.page === view14.renderedPage) {
    const index = rows.findIndex(row => group + ':' + (row.id || row.name) === focusedKey)
    if (index >= 0) view14.page = Math.floor(index / size)
  }
  const start = view14.page * size
  view14.renderedPage = view14.page
  const keys = new Map()
  let position = 0
  for (const row of rows.slice(start, start + size)) {
    const identity = row.id || row.name
    const occurrence = keys.get(identity) || 0
    keys.set(identity, occurrence + 1)
    const key = group + ':' + identity + (occurrence ? ':' + occurrence : '')
    const node = prev.get(key) || document.createElement(history ? 'div' : 'details')
    node.classList.toggle('record136',history)
    prev.delete(key)
    node.dataset.key = key
    node.classList.toggle('attention14', current && ['Unavailable', 'Partial', 'Disabled',
      'Waiting', 'Stalled', 'Failed', 'Error'].includes(row.state))
    node.classList.toggle('advancing14', current && group !== 'history' && advances14(row))
    const html = record14(row, current, coverage)
    if (node.dataset.render !== html) updateLiveRegion(node, html)
    if (box.children[position] !== node) box.insertBefore(node, box.children[position] || null)
    position++
  }
  prev.forEach(node => node.remove())
  if (focus && focus !== document.activeElement)
    (focus.isConnected ? focus : $('records14')).focus({preventScroll:true})
  $('empty14').hidden = !!rows.length
  $('empty14').textContent = term || source || outcome ? 'No matching records in this section.' :
    !current ? 'Waiting for a fresh report.' : 'No records in this section.'
  $('paging14').hidden = rows.length <= size
  $('paging14').firstElementChild.disabled = !start
  $('paging14').lastElementChild.disabled = start + size >= rows.length
  $('range14').textContent = (start + 1) + '–' + Math.min(start + size, rows.length) + ' of ' + rows.length
  if (focusHistory136 && !compact && history && tab === 'downloads') {
    focusHistory136 = false
    $('tab14-history').focus({preventScroll:true})
    $('tabs14').scrollIntoView({block:'nearest'})
  }
  const folders = d.discovery
  $('folders14').hidden = !coverage || !folders || s.portable === true
  if (folders) $('locations14').textContent = folders.roots + (folders.roots === 1 ? ' folder' : ' folders') + ' · direct children only · ' +
    folders.offline + ' offline · ' + folders.skipped + ' skipped'
}
