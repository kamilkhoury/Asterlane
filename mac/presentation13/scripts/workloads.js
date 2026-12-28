// Bucketed history has different spacing from the live stream.
function historyBreak115(a,b) {
  const bucket = {'1h':22,'24h':540,'7d':3780}[s.range]
  if (!bucket || s.portable) return traceGap85(a,b)
  return b <= a || b - a > Math.max(8,1.5 * bucket) || Math.floor(b/bucket) > Math.floor(a/bucket) + 1
}
function series(k) {
  const meta = s.history130
  if (!meta?.points || !meta.metrics?.[k])
    return s.history.map(([t, x], i) => [t, x[k], i]).filter(([t, v]) => Number.isFinite(t) && Number.isFinite(v))
  // A retained extremum belongs to its actual timestamp, never to the
  // representative at the end of the bucket.
  const rows = []
  for (const [end] of s.history) {
    for (const [t, point] of meta.points[end] || []) {
      if (Number.isFinite(point[k]))
        rows.push([t, point[k], rows.length, point.cuts?.includes(k) === true])
    }
  }
  rows.summary = meta.metrics[k]
  return rows
}

function historyCoverage130(rows) {
  const m = rows.summary
  if (!m) return null
  return m.count + ' of ' + s.history130.count + ' samples · ' + m.seconds + ' s observed · ' +
    m.gaps + (m.gaps === 1 ? ' break' : ' breaks') + ' · Through ' + stamp(s.history130.asOf)
}

function historyDetail130(rows, fmt) {
  const m = rows.summary
  if (!m) return 'Bucket-end samples only. Short spikes may be absent.'
  const at = t => new Date(t * 1000).toLocaleString()
  return 'Low ' + fmt(m.min) + ' at ' + at(m.minAt) + ' · Peak ' + fmt(m.max) + ' at ' + at(m.maxAt) +
    '. The line preserves sampled extremes. Gaps mark missing readings or intervals over eight seconds.'
}

function break130(rows, i) {
  if (!i) return true
  const [t,,index,cut] = rows[i], [prev,,last] = rows[i-1]
  return t <= prev || (typeof cut === 'boolean' ? cut : index !== last + 1 || historyBreak115(prev,t))
}
function graph(k, color, full = false, timeline = null) {
  let a = series(k)
  const start = timeline?.[0]?.[0] ?? a[0]?.[0], end = timeline?.at(-1)?.[0] ?? a.at(-1)?.[0]
  if (timeline) a = a.filter(([t]) => t >= start && t <= end)
  if (a.length < 2) return '<div class="small" style="margin-top:9px">Collecting trend…</div>'
  let y = a.map((x) => x[1]),
    lo = Math.min(...y),
    hi = Math.max(...y),
    h = full ? 175 : 38,
    span = end - start || 1
  if (['cpu', 'gpu', 'level'].includes(k)) {
    lo = 0
    hi = 100
  }
  const x = t => ((t - start) / span) * 500
  const ink = paint115(timeline ? 'compareHistory115' : full ? 'history115' : 'miniOutput115', k, a, x)
  // Keep explicit missing samples and clock breaks visible, even at wide time ranges.
  let line = a
    .map(
      ([t, v], i) =>
        (break130(a,i) ? 'M' : 'L') +
        x(t).toFixed(1) +
        ',' +
        (h - (hi === lo ? h / 2 : ((v - lo) / (hi - lo)) * (h - 4))).toFixed(1) +
        (break130(a,i) && (i === a.length - 1 || break130(a,i+1)) ? 'h.5' : ''),
    )
    .join(' ')
  return (
    '<svg class="chart" viewBox="0 0 500 ' +
    (h + 3) +
    '" preserveAspectRatio="none"><path d="M0 3H500 M0 ' +
    h / 2 +
    'H500 M0 ' +
    h +
    'H500" stroke="#2d3c49" fill="none" vector-effect="non-scaling-stroke"/>' +
    ink.defs + '<path d="' +
    line +
    '" fill="none" style="stroke:' + ink.stroke +
    '" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>'
  )
}
function tile(title, value, sub, k, tone, page) {
  return (
    '<button class="card" data-key="' + k + '" onclick="go(&quot;' + page + '&quot;)">' +
    '<span class="label">' + esc(title) + '</span><span class="stat" style="color:' + tone + ' !important">' +
    esc(value) + '</span><span class="small">' + esc(sub) + '</span>' +
    '<svg class="chart" aria-hidden="true" viewBox="0 0 200 32" preserveAspectRatio="none"></svg></button>'
  )
}
function aggregate(rows) {
  let map = new Map()
  for (let r of rows) {
    if (!map.has(r[0])) map.set(r[0], [r[0], 0, 0, '', null, null, null, null, null, '', '', null])
    let g = map.get(r[0])
    g[1]++
    for (let j of [4, 5, 6, 7, 8, 11]) if (Number.isFinite(r[j])) g[j] = (g[j] ?? 0) + r[j]
  }
  return [...map.values()]
}
const fmt = { 4: (v) => num(v, 1, '%'), 5: gb, 6: gb, 7: rate, 8: rate, 11: rate }
const heads = { 4: 'CPU', 5: 'RSS', 6: 'Footprint', 7: 'Reads', 8: 'Writes', 11: 'Δ footprint' }
const order = (a, k) => a.slice().sort((x, y) => (y[k] ?? -Infinity) - (x[k] ?? -Infinity))
function table(a, k, short, group, labels) {
  function cell109(row, col) {
    let value = fmt[col](row[col])
    if (short) return col === 4 && Number.isFinite(row[col]) ? num(row[col]/100, 2, ' cores') : value
    if (group && (row.measured?.[col] || 0) < row[1])
      value += '<small class="coverage109">' + (row.measured?.[col] || 0) + '/' + row[1] + ' measured</small>'
    return value
  }
  let cols = short ? [4, 6, ...([4, 6].includes(k) ? [] : [k])] : [4, 6, 5, 11, 7, 8]
  let sel = group ? 0 : 1
  let h =
    '<table><thead><tr><th>' +
    (group ? 'Job' : 'Process') +
    '</th><th>' +
    (group ? 'PIDs' : 'PID') +
    '</th>' +
    cols
      .map(
        (i) =>
          '<th>' +
          (short
            ? i === 4 ? 'CPU cores' : heads[i]
            : '<button onclick="sort=' +
              i +
              ';paint()">' +
              heads[i] +
              (i === k ? (descending42 ? ' ↓' : ' ↑') : '') +
              '</button>') +
          '</th>',
      )
      .join('') +
    '</tr></thead><tbody>'
  return (
    h +
    a
      .map(
        (r, i) =>
          '<tr data-row="' +
          i +
          '" class="' +
          (selected === String(r[sel]) ? 'chosen' : '') +
          '" style="cursor:pointer"><td data-workload title="' +
          esc(r[0]) +
          '">' +
          esc(r[0]) +
          (labels[i] ? '<small class="coverage109" style="display:block;color:var(--secondary)">' + esc(labels[i]) + '</small>' : '') +
          '</td><td>' +
          r[1] +
          '</td>' +
          cols
            .map(
              (j) =>
                '<td class="' + (hotcell(j, r[j]) || (k === j ? 'good' : '')) + '">' + cell109(r, j) + '</td>',
            )
            .join('') +
          '</tr>',
      )
      .join('') +
    '</tbody></table>'
  )
}
// A row follows its process lifetime, never its position in a live ranking.
let frozenBirths = null,
  selectedWorker = ''
function processKey(ids, births) {
  return ids
    .map((pid) => pid + '@' + (births?.[pid] ?? '?'))
    .sort()
    .join(',')
}
function processRows(node, keys, activate) {
  const body = node.querySelector('tbody')
  const rows = [...body.querySelectorAll('tr[data-row]')]
  let current = null
  function move(row) {
    if (!row || current === row) return
    for (const [item, index] of [
      [current, -1],
      [row, 0],
    ]) {
      if (!item) continue
      if (activate) item.tabIndex = index
      const button = item.querySelector('.act46')
      if (button) button.tabIndex = index
    }
    current = row
    node.dataset.cursor = row.dataset.focus120
  }
  for (const [index, row] of rows.entries()) {
    if (!keys[index]) {
      row.setAttribute('aria-disabled', 'true')
      const button = row.querySelector('.act46')
      if (button) button.disabled = true
    }
    row.dataset.focus120 = keys[index]
    if (activate) {
      row.tabIndex = -1
      row.onclick = () => {
        if (row.isConnected && keys[index]) activate(index)
      }
      row.onfocus = () => move(row)
    }
    const action = row.querySelector('.act46')
    if (action) {
      action.dataset.focus120 = keys[index]
      action.tabIndex = -1
      action.onfocus = () => move(row)
      action.setAttribute('aria-label', 'Controls for ' + row.cells[1].textContent)
    }
  }
  move(rows.find((row) => row.dataset.focus120 === node.dataset.cursor) || rows[0])
  body.onkeydown = (event) => {
    const row = event.target.closest('tr[data-row]')
    if (!row) return
    if (modifiedActivation(event)) {
      if (['Enter', ' '].includes(event.key)) event.preventDefault()
      return
    }
    if (event.target === row && activate && ['Enter', ' '].includes(event.key)) {
      event.preventDefault()
      if (!event.repeat) row.click()
      return
    }
    const step = {
      ArrowUp: row.previousElementSibling,
      ArrowDown: row.nextElementSibling,
      Home: rows[0],
      End: rows.at(-1),
    }
    if (!Object.hasOwn(step, event.key)) return
    event.preventDefault()
    const next = step[event.key]
    if (next) (event.target === row ? next : next.querySelector('.act46'))?.focus()
  }
}
function restoreProcessFocus(node) {
  const active = document.activeElement
  if (!node.contains(active) || !active.dataset.focus120) return () => {}
  const key = active.dataset.focus120,
    selector = active.matches('button') ? 'button.act46' : 'tr[data-row]'
  return () => {
    const next =
      !key.includes('?') && [...node.querySelectorAll(selector)].find((el) => el.dataset.focus120 === key)
    if (next) {
      if (next === active) return
      next.focus({ preventScroll: true })
      return
    }
    const status = node === $('leaders') ? $('leaderStatus') : $('processStatus')
    status.textContent = 'The selected process or group changed. Choose another row.'
    status.focus({ preventScroll: true })
  }
}
function inspectLeader(name, k, identity) {
  function open() {
    const members = s.jobs.filter((r) => r[0] === name).map((r) => r[1])
    if (!members.length || processKey(members, s.control.ids) !== identity) {
      $('switchLive').hidden = true
      const status = frozen ? $('processStatus') : $('leaderStatus')
      status.textContent = 'The selected group changed. Select it again.'
      status.focus({ preventScroll: true })
      return
    }
    frozen = null
    frozenBirths = null
    frozenContext109 = null
    $('freeze').textContent = 'Freeze list'
    $('source109').value = 'all'
    $('group').value = 'groups'
    $('load42').selectedIndex = 0
    $('search').value = ''
    $('switchLive').hidden = true
    selected = name
    selectedWorker = ''
    sort = k
    go('jobs')
  }
  if (!frozen) {
    open()
    return
  }
  $('liveGroup').textContent = name
  $('openLive').onclick = open
  $('switchLive').hidden = false
  go('jobs')
  $('keepFrozen').focus({ preventScroll: true })
}
// Hold the six displayed positions only during interaction. Continue updating
// measurements even when a group falls below sixth place.
function leaders(groups, k) {
  const node = $('leaders')
  const prior = [...node.querySelectorAll('tr[data-row]')]
  const hold = prior.length && node.dataset.rank === String(k) && node.matches(':hover, :focus-within')
  let rows
  if (hold) {
    const byName = new Map(groups.map((g) => [g[0], g]))
    rows = prior.map((row) => byName.get(row.dataset.name) || [row.dataset.name, '—'])
  } else {
    rows = order(groups, k).slice(0, 6)
  }
  node.dataset.rank = String(k)
  rowsTo('leaders', rows, k, true, true)
}

function modifiedActivation(event) {
  return event.ctrlKey || event.altKey || event.metaKey || event.shiftKey
}

function guardLeaderClicks(node) {
  let press
  const target = (event) => event.target.closest('button, tr[data-row]')
  node.addEventListener('pointerdown', (event) => {
    press = target(event)
  }, true)
  node.addEventListener('pointercancel', () => { press = null })
  node.addEventListener('click', (event) => {
    const row = event.target.closest('tr[data-row]')
    // Assistive technologies and keyboard activation can click without pointerdown.
    const changed = event.detail > 0 && press && press !== target(event)
    press = null
    if (!row || row.hasAttribute('aria-disabled') || changed || modifiedActivation(event)) {
      event.preventDefault()
      event.stopImmediatePropagation()
    }
  }, true)
}

// Reuse accessible cells and buttons by group name and complete process lifetime
// set. Never put a replacement identity behind an existing accessibility target.
function updateLeaders(node, fresh, rows, keys) {
  if (!node.firstElementChild) {
    node.title = 'Ranks hold while hovering or focused. Measurements continue to update.'
    guardLeaderClicks(node)
  }
  const old = node.querySelector('table')
  const incoming = [...fresh.tBodies[0].rows]
  incoming.forEach((row, i) => {
    row.dataset.name = rows[i][0]
  })
  if (!old || old.tHead.innerHTML !== fresh.tHead.innerHTML) {
    node.replaceChildren(fresh)
    return
  }
  const body = old.tBodies[0]
  const prior = new Map([...body.rows].map((row) => [row.dataset.name, row]))
  const targets = incoming.map((next, i) => {
    const row = prior.get(next.dataset.name)
    if (!row || row.dataset.focus120 !== keys[i]) return next
    row.dataset.row = String(i)
    row.className = next.className
    for (const cell of next.cells) {
      const current = row.cells[cell.cellIndex]
      if (cell.hasAttribute('data-workload')) {
        // Update attribution in place. Keep the row and its action target stable.
        if (current.innerHTML !== cell.innerHTML) current.replaceChildren(...cell.childNodes)
        continue
      }
      if (cell.firstElementChild) continue
      if (current.textContent !== cell.textContent) current.textContent = cell.textContent
      current.className = cell.className
    }
    return row
  })
  for (const row of prior.values()) if (!targets.includes(row)) row.remove()
  targets.forEach((row, i) => {
    if (row !== body.rows[i]) body.insertBefore(row, body.rows[i] || null)
  })
}
function rowsTo(id, a, k, short, group, scope = s.jobs) {
  const node = $(id),
    restore = restoreProcessFocus(node),
    live = short || !frozen
  const by = new Map()
  if (group)
    for (const r of scope) {
      if (!by.has(r[0])) by.set(r[0], [])
      by.get(r[0]).push(r)
    }
  const context = live ? s : frozenContext109
  const sets = a.map(r => group ? by.get(r[0]) || [] : [r])
  const labels = sets.map(rows => rows.length ? originText112(rows, context) : '')
  const members = sets.map(rows => rows.map(r => r[1]))
  const keys = members.map((ids) => processKey(ids, live ? s.control.ids : frozenBirths))
  const content = short ? document.createElement('div') : node
  content.innerHTML = table(a, k, short, group, labels)
  if (!s.portable && live) {
    content.querySelector('thead tr').insertAdjacentHTML('afterbegin', '<th>Action</th>')
    for (const tr of content.querySelectorAll('tr[data-row]')) {
      tr.insertAdjacentHTML('afterbegin', '<td>' + act46(members[+tr.dataset.row]) + '</td>')
    }
  }
  if (short) updateLeaders(node, content.firstElementChild, a, keys)
  processRows(node, keys, (index) => {
    if (short) {
      inspectLeader(a[index][0], k, keys[index])
      return
    }
    selected = String(a[index][group ? 0 : 1])
    selectedWorker = group ? '' : keys[index]
    $('processStatus').textContent = ''
    paint()
  })
  restore()
}
function freezeRows() {
  if (!s) return
  frozen = frozen ? null : s.jobs
  frozenBirths = frozen ? s.control.ids : null
  frozenContext109 = frozen ? {
    frozen: true, origin: s.origin, ts: s.ts, cores: s.cores, processScanValid: s.processScanValid,
    lineage112: s.lineage112, control: { ids: frozenBirths },
  } : null
  $('switchLive').hidden = true
  $('freeze').innerText = frozen ? 'Unfreeze' : 'Freeze list'
  paint()
}
function jobs() {
  let r = frozen || s.jobs,
    q = $('search').value.trim().toLowerCase(),
    g = $('group').value === 'groups'
  const births = frozen ? frozenBirths : s.control.ids
  const context = frozen ? frozenContext109 || {} : s
  const source = $('source109').value
  const recent = context.frozen || live13(context.ts, Date.now() / 1000)
  const hiddenSource = context.lineage112 ? !hasOrigins112(context) :
    !recent || context.processScanValid === false || context.origin?.socketState === 'Unavailable' || context.origin?.state !== 'Live'
  const byPid = new Map(r.map(x => [x[1], x[10]]))
  const origins = context.origin?.rows || {}
  const viaSSH = x => !hiddenSource && (context.lineage112
    ? !!lineageRow112(x, context)
    : !!origins[x[1]]?.[2] && origins[x[1]][2] !== 'Unconfirmed')
  function originDetail(x) {
    if (hiddenSource) return 'Unavailable'
    const evidence = lineageRow112(x, context)
    if (!evidence) return viaSSH(x) ? 'SSH · ' + origins[x[1]][1] : originText112([x], context) || 'Unconfirmed'
    return 'SSH session #' + evidence.session + ' · ' + (evidence.peer || 'Peer unknown')
  }
  function matches(x) {
    if (!q) return true
    const uid = owner112(x, context)
    return [x[0], x[1], x[10], byPid.get(x[2]), origins[x[1]]?.[1], uid == null ? '' : 'UID ' + uid,
      viaSSH(x) ? originDetail(x) : ''].join(' ').toLowerCase().includes(q)
  }
  let f = r
      .filter((x) => [true, x[4] > 0, x[11] > 0, x[8] > 0, x[6] > 1073741824][$('load42').selectedIndex])
      .filter(x => source === 'all' || (!hiddenSource && !!viaSSH(x) === (source === 'ssh')))
      .filter(matches),
    a = order(g ? aggregate(f) : f, sort)
  // The launch chain and protection controls also read the selection after this render.
  if (g ? selectedWorker : selected && (
    selectedWorker !== processKey([Number(selected)], births) || !f.some(r => String(r[1]) === selected)
  )) {
    selected = ''
    selectedWorker = ''
  }
  if (!descending42) a.reverse()
  workloadSummary109(f, context, viaSSH, hiddenSource)
  if (g) {
    const grouped = new Map(a.map(row => [row[0], row]))
    for (const row of f) {
      const entry = grouped.get(row[0])
      entry.measured ||= {}
      for (const col of [4, 5, 6, 7, 8, 11])
        if (Number.isFinite(row[col])) entry.measured[col] = (entry.measured[col] || 0) + 1
    }
  }
  rowsTo('list', a, sort, false, g, f)
  $('counter').innerText = hiddenSource && source !== 'all' ? 'SSH filter unavailable · choose All origins' :
    f.length +
    ' matching processes · ' +
    f.filter((x) => x[6] != null).length +
    ' with footprint access · grouped totals may be partial. ' +
    (frozen ? 'Frozen snapshot.' : '')
  let detailRows = order(
    f.filter((x) => String(x[g ? 0 : 1]) === selected),
    4,
  )
  const restore = restoreProcessFocus($('inspect'))
  const fresh = live13(s.ts, Date.now() / 1000) && s.processScanValid !== false
  $('inspect').innerHTML = detailRows.length
    ? '<h2>' +
      esc(detailRows[0][0]) +
      '</h2><div class="scroll"><table><tr><th>Action</th><th>Executable</th><th>PID</th><th>Local UID</th><th>Origin</th><th>Parent</th><th>State</th><th>Elapsed</th><th>CPU</th><th>Footprint</th></tr>' +
      detailRows
        .map(
          (x, i) =>
            '<tr data-row="' +
            i +
            '"><td>' +
            (frozen ? 'Replay' : !fresh ? 'Expired' : !births?.[x[1]] ? 'Read only' : act46([x[1]])) +
            '</td><td>' +
            esc(x[10]) +
            '</td><td>' +
            x[1] +
            '</td><td>' +
            esc(owner112(x, context) ?? '—') +
            '</td><td>' +
            esc(originDetail(x)) +
            '</td><td>' +
            esc((byPid.get(x[2]) || 'Parent') + ' #' + x[2]) +
            '</td><td>' +
            esc(x[3]) +
            '</td><td>' +
            esc(x[9]) +
            '</td><td>' +
            pc(x[4]) +
            '</td><td>' +
            gb(x[6]) +
            '</td></tr>',
        )
        .join('') +
      '</table></div><p class="small">Local UID identifies the account running a process. SSH shows launch ancestry. A peer address alone cannot identify a person. R running · S sleeping · T stopped · U waiting. Process names and project names are inferred from executable and accessible working directory. Select Individual processes to exclude a PID.</p>'
    : 'Select a row for parent IDs, per-process memory, runtime and status.'
  if (!frozen && detailRows.length)
    processRows(
      $('inspect'),
      detailRows.map((r) => processKey([r[1]], births)),
      null,
    )
  restore()
}
function exemption(pid) {
  const born = s.control.ids[pid],
    pinned = s.control.pins.includes(+pid)
  if (!born || frozen || !live13(s.ts, Date.now()/1000) || s.processScanValid === false || !/^\d+$/.test(String(born))) return ''
  return (
    '<button onclick="send(&quot;protect&quot;,&quot;' +
    Number(pid) +
    '/' +
    String(born) +
    '&quot;)">' +
    (pinned ? 'Remove protection' : 'Protect PID ' + Number(pid)) +
    '</button>'
  )
}
function auditDisk() {
  const [total, free] = s.local,
    c = s.storageCheck,
    v = s.capacity,
    age = Date.now() / 1000
  const good = (t) => Number.isFinite(t) && age >= t - 5 && age - t < 90
  const current = fresh95(c?.at, 90),
    apfs = apfs95(),
    ok = current && !!apfs
  const rows = [
    ['Immediately free', spaceGB(free, 2) + ' · ' + gb(free)],
    ['Free bytes', free.toLocaleString('en-US')],
    ['Occupied incl. overhead', spaceGB(total - free, 2)],
    ['Total', spaceGB(total, 2)],
  ]
  if (good(v?.at))
    rows.push(
      ['Available for important work', spaceGB(v.important, 2)],
      ['Available for optional work', spaceGB(v.opportunistic, 2)],
      [
        'Potential extra · conditional',
        spaceGB95(Number.isFinite(v.important) ? Math.max(0, v.important - free) : null),
      ],
      ['macOS estimates', stamp(v.at)],
    )
  const status = !current ? 'No recent comparison' : ok ? 'Within 64 MiB' : 'Check discrepancy'
  const compare = current
    ? details([
        ['Home volume', c.device],
        ['Home volume used', spaceGB95(apfs?.used)],
        ['Other volumes & overhead', spaceGB95(apfs?.other)],
        ['Container free', spaceGB(c.free, 2)],
        ['Filesystem at check', spaceGB(c.observed, 2)],
        ['Difference', Math.abs(c.free - c.observed).toLocaleString('en-US') + ' bytes'],
      ])
    : ''
  return (
    '<div class="pair">' +
    card(
      'Filesystem · ' + stamp(s.ts),
      details(rows) +
        '<p>Alerts and copy plans use immediately free space. macOS estimates depend on what the system can reclaim or reserves for other work.</p>',
    ) +
    (s.portable
      ? ''
      : card(
          'APFS · ' + (current ? stamp(c.at) : 'diskutil'),
          '<strong style="color:' +
            (ok ? 'var(--green)' : 'var(--amber)') +
            '">' +
            status +
            '</strong>' +
            compare +
            '<p>Every 30 seconds the monitor compares capacity and free bytes with diskutil. Writes during the check can change the result. Both readings describe the same storage.</p>',
        )) +
    '</div>'
  )
}


let frozenContext109 = null

function workCells109(entries) {
  return '<div class="workCells109">' + entries.map(([name, value, note]) =>
    '<div><small>' + esc(name) + '</small><strong>' + esc(String(value ?? 'Unknown')) +
    '</strong><span>' + esc(note) + '</span></div>').join('') + '</div>'
}

function workloadSummary109(rows, context, viaSSH, hiddenSource) {
  const measured = rows.filter(row => Number.isFinite(row[4]))
  const cores = measured.reduce((sum, row) => sum + row[4], 0) / 100
  const ssh = rows.filter(viaSSH)
  const sshReadings = ssh.filter(row => Number.isFinite(row[4]))
  const unavailable = context.origin?.socketState === 'Unavailable'
  const limited = context.lineage112?.limited
  const count = hiddenSource || (limited && !ssh.length) ? null : (limited ? '≥' : '') + ssh.length
  const host = measured.length && context.cores > 0 ? num(100 * cores / context.cores, 1, '%') : null
  $('sample109').innerHTML = workCells109([
    ['Filtered CPU', measured.length ? num(cores, 2, ' cores') : null, measured.length + ' / ' + rows.length + ' measured'],
    ['Host capacity', host, context.cores ? context.cores + ' logical cores' : 'Core count unavailable'],
    ['SSH lineage', count, sshReadings.length
      ? num(sshReadings.reduce((total, row) => total + row[4], 0)/100, 2, ' cores') + ' · ' + sshReadings.length + '/' + ssh.length
      : 'No CPU readings'],
  ]) + '<p>' + esc((frozen ? 'Frozen' : live13(context.ts, Date.now()/1000) ? 'Sample' : 'Last sample') + ' · ' +
    stamp(context.ts) + ' · ' + (hiddenSource ? 'Launch origin unavailable' : limited ? 'Partial ancestry' : 'Launch ancestry') +
    (unavailable ? ' · TCP inventory unavailable' : '')) + '</p>'
}

function prioritySummary(control) {
  if (!live13(s.ts, Date.now()/1000)) return 'Last sample ' + ago(s.ts) + '. Waiting for live scheduling data.'
  if (s.processScanValid !== true) return 'Process scan unavailable. Changes withheld.'
  if (control.errors.includes('offline')) return 'Watchdog offline. Priority changes are unverified.'
  if (!control.enabled) return 'Observation only. Automatic scheduling is off.'
  return control.decisions?.summary || 'Per-process decision details unavailable.'
}
function priorityContext121(live) {
  if (!live) return ''
  const vm = s.vm121, ssh = s.lineage112?.sshObservation
  const messages = []
  if (ssh?.state === 'Observed' && priorityCount(ssh.sessions) != null)
    messages.push('Account SSH · ' + ssh.sessions + ' observed · ' + num(ssh.age, 0, ' s old') + ' · observation only')
  const delayed = Object.entries(s.slowInputs || {}).filter(([,ms])=>Number.isFinite(ms) && ms>=250)
    .sort((a,b)=>b[1]-a[1]).slice(0,3)
  if (delayed.length) messages.push('Delayed inputs · ' + delayed.map(([k,ms])=>k + ' ' + num(ms/1000,2,' s')).join(' · '))
  let html = messages.map(x=>'<p>'+esc(x)+'</p>').join('')
  if (!vm || vm.ts !== s.ts || !Array.isArray(vm.rows)) return html
  const rows = vm.rows.filter(r=>Number.isSafeInteger(r.pid) && r.pid>1 &&
    typeof r.birth==='string' && s.control.ids[r.pid]===r.birth)
  if (!rows.length && !vm.count) return html
  html += '<h3>Virtual machines · host observations</h3>'
  html += workCells109(rows.map(r=>['VM · PID ' + r.pid,
    Number.isFinite(r.footprint) && r.footprint >= 0 ? num(r.footprint/2**30,2,' GiB') : null,
    Number.isFinite(r.cpu) && r.cpu>=0 ? num(r.cpu/100,2,' CPU cores') : 'CPU unavailable']))
  return html + '<p>' + esc(rows.length + ' of ' + vm.count +
    ' Apple VM services for this account · host footprint only · guest activity unavailable') + '</p>'
}

function priorityAudit109() {
  const control = s.control, o = s.origin, a = o?.peerAssessment
  const live = priorityCurrent()
  const confirmed = confirmedReductions(control)
  const decisions = live ? control.decisions : null
  const peers = live && a?.stamp === s.ts ? a : null
  const state = !live ? 'Waiting for fresh process data' : peers?.state || 'Peer assessment unavailable'
  const summary = prioritySummary(control)
  const stages = [['Candidates','candidates'], ['Qualified','qualified'], ['Requested','requested']]
  const counts = stages.map(([title,key]) => '<span>' + title + ' <b>' +
    (priorityCount(decisions?.[key]) ?? '—') + '</b></span>').join('')
  $('audit109').innerHTML = '<div class="spread"><h2>Decision record</h2><small>' +
    esc(stamp(s.ts)) + '</small></div>' +
    '<div class="prioritySummary"><strong>' + esc(summary) + '</strong><div>' + counts +
    '<span>Confirmed <b>' + (confirmed ?? '—') + '</b></span></div></div>' + workCells109([
      ['Observed', live ? s.jobs.length : null, live && priorityCount(control.eligible) != null ?
        control.eligible + ' process identities' : 'Identities unavailable'],
      ['SSH sessions', peers?.observed, peers?.observed != null ? peers.confirmed + ' identity matches' : 'Socket count unavailable'],
      ['Preferred processes', peers?.matched, peers?.candidates != null ? peers.candidates + ' address candidates' : 'Awaiting identity'],
      ['Active reductions', confirmed, confirmed == null ? 'Readback unavailable' : 'Watchdog confirmations'],
    ]) + '<p>' + esc(state + (peers?.neighborAge != null ? ' · Neighbor sample ' + peers.neighborAge + ' s old at decision' : '')) +
    '</p>' + priorityContext121(live)
}

function continuityBalance109() {
  const b = s.power, plan = s.chargePlan, q = s.origin?.queue
  const status = powerStatus(), fresh = live13(s.ts, Date.now()/1000)
  const flow = batteryFlow109(status ? {} : b)
  const known = !status && !flow.conflict && Number.isFinite(b.input) && Number.isFinite(b.load) && b.input >= 0 && b.load >= 0
  const jobs = fresh && Array.isArray(q?.rows) ? q.rows.filter(r => r[4] === 'Running').length : null
  const reductions = confirmedReductions(s.control)
  const max = known ? Math.max(1, b.input, b.load) : 1
  const meter = (value, tone) => '<span><i style="width:' + Math.min(100, value / max * 100) +
    '%;background:' + tone + '"></i></span>'
  const scope = jobs == null ? 'Managed activity unavailable' : jobs + ' registered jobs running'
  const response = reductions != null ? reductions + ' active priority reductions · ' +
    s.control.pins.length + ' manual protections' : 'Priority readback unavailable'
  const stage = plan && fresh && !status ? 'Stage ' + plan.stage + ' · ' + plan.why : 'Power policy unavailable'
  const next = flow.conflict ? 'Flow and current disagree. Wait for corroborating readings.'
    : flow.out && b.ac ? 'Check negotiated input. Existing remote jobs can continue drawing power even when new starts are held.'
      : status ? 'Wait for a fresh power update.' : 'Compare results in the before and after panel.'
  $('continuityBalance109').innerHTML = '<div class="spread"><h2>Power balance</h2><small>' +
    esc(status || stamp(b.stamp)) + '</small></div>' + workCells109([
      [b.ac === true ? 'AC input' : 'Input', known ? w(b.input) : null, !status && b.rated != null ? w(b.rated) + ' rated' : 'Rating unavailable'],
      ['Host demand', known ? w(b.load) : null, known && b.ac && b.load > b.input ? w(b.load - b.input) + ' above input' : 'System total'],
      ['Battery flow', flow.signed, flow.label],
    ]) + (known ? '<div class="balanceMeter109" aria-hidden="true">' +
      meter(b.input, 'var(--info102)') + meter(b.load, signal115('net', b.net).tone) + '</div>' : '') +
    '<p><b>' + esc(stage) + '</b></p><p>' + esc(scope + ' · ' + response) +
    '</p><p>' + esc(jobs === 0 && reductions === 0 ? 'No registered work to shed. ' + next : next) +
    '</p>' + (plan?.stage && fresh && !status ? '<small>Release review · 90 s stable at target or a confirmed plateau. A hold alone does not establish savings.</small>' : '')
}
