// Shared transfer evidence. Observations never acquire job controls.
const groups14 = [
  ['active', 'Active', 'Current transfer tasks', 'M4 15v5h16v-5M12 3v12m-5-5 5 5 5-5'],
  ['background', 'Background', 'System and application tasks', 'M3 7l9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4'],
  ['unattributed', 'Unattributed', 'Traffic observations · task unconfirmed', 'M3 12h4l3-8 4 16 3-8h4'],
  ['history', 'History', 'Past outcomes · local record', 'M4 4v6h6M4 10a8 8 0 1 1 0 5M12 7v6l4 2'],
  ['coverage', 'Coverage', 'Sources and limitations', 'M12 3l8 3v6q0 5-8 9-8-4-8-9V6zM8 12l3 3 5-6'],
]
const view14 = { group: 'active', page: 0, term: '', size: 6 }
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
    exact(row.bytes) ? count(row.bytes) + ' ' + (row.domain || '') : ''
  const measured = !fraction && total
    ? [count(row.bytes) + ' / ' + count(row.total), live && row.rate > 0 ? rate(row.rate, true) : '']
        .filter(Boolean).join(' · ') : ''
  const track = pct != null || moving ? receivedMeter(pct, moving, row.name, live || history ? row.state : null) : ''
  const verify = exact(row.verified) && total && row.verified <= row.total
    ? '<span class="verify109">Verified · ' + meterPercent(100 * row.verified / row.total) + '%</span>' : ''
  const when = t => Number.isFinite(t) && t > 0 ? new Date(t * 1000).toLocaleString() : 'Unavailable'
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
  return '<summary onclick="event.stopPropagation()">' + marker14(row, coverage) + '<span class="name14"><bdi>' + esc(row.name) + '</bdi><small>' +
    esc(heading) + '</small></span><span class="state14"><b>' + esc(status) +
    '</b><small>' + esc(metric) + '</small>' + verify + '</span>' + track +
    (measured ? '<span class="amount14">' + esc(measured) + '</span>' : '') + '</summary><dl>' +
    evidence.map(([k,v]) => '<div><dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd></div>').join('') + '</dl>'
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

function renderLedger14(d, term) {
  const report = d.ledger14
  const available = report && [report.rows, report.history, report.coverage].every(Array.isArray)
  commands133(available && !s.portable ? report : null, term)
  $('ledger14').hidden = !available
  if (!available) return
  const current = fresh14(report.ts)
  const coverage = view14.group === 'coverage'
  renderSensors14(coverage, term)
  const all = {active:[], background:[], unattributed:[], history:[], coverage:[]}
  for (const row of [...report.rows, ...report.history, ...report.coverage]) {
    const fields = [row.name,row.app,row.source,row.pid,row.detail,row.reason,row.state,row.id,row.confidence]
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
  const rows = coverage || group === 'history' ? all[group] : orderedTransfers(all[group])
  if (term !== view14.term) {
    view14.term = term
    view14.page = 0
  }
  view14.page = Math.max(0,Math.min(view14.page,Math.ceil(rows.length / size)-1))
  const box = $('items14')
  const prev = new Map([...box.children].map(node => [node.dataset.key, node]))
  const focus = box.contains(document.activeElement) ? document.activeElement : null
  const focusedKey = focus?.closest('details')?.dataset.key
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
    const node = prev.get(key) || document.createElement('details')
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
  $('empty14').textContent = term ? 'No matching records in this section.' :
    !current ? 'Waiting for a fresh report.' : 'No records in this section.'
  $('paging14').hidden = rows.length <= size
  $('paging14').firstElementChild.disabled = !start
  $('paging14').lastElementChild.disabled = start + size >= rows.length
  $('range14').textContent = (start + 1) + '–' + Math.min(start + size, rows.length) + ' of ' + rows.length
  const folders = d.discovery
  $('folders14').hidden = !coverage || !folders || s.portable === true
  if (folders) $('locations14').textContent = folders.roots + (folders.roots === 1 ? ' folder' : ' folders') + ' · direct children only · ' +
    folders.offline + ' offline · ' + folders.skipped + ' skipped'
}
