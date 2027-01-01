// Use the same capacity model, time windows, controls and evidence as Overview.
const memoryWorkspace = (() => {
  const plot = $('ramPlot'), readout = $('ramPoint').firstElementChild
  const latest = $('ramPoint').lastElementChild
  const amount = n => Number.isFinite(n) && n >= 0 ? memoryAmount112(n) : 'Unknown'
  const measured = n => Number.isFinite(n) && n >= 0
  const count = n => Number.isSafeInteger(n) && n >= 0 ? n.toLocaleString() : 'Unknown'
  const GiB = 2 ** 30
  let minutes = 15, samples = [], pinned = null, hover = null, page = 0
  const fact = ([label, value]) => '<div><small>' + esc(label) + '</small><b>' + esc(value) + '</b></div>'

  function capacity(live) {
    const m = memoryCapacity112(s)
    const pressure = ['Normal','Elevated','Critical'].includes(s.pressure) ? s.pressure : 'Unknown'
    const signal = memorySignal114(m, pressure, live)
    $('ramBalance').style.setProperty('--ramTone', signal.tone)
    $('ramStatus').textContent = live ? pressure + ' pressure' : 'Last reading'
    $('ramStamp').textContent = (live ? 'Sample ' : 'Stale · ') + stamp(s.ts)
    const rail = '<div class="ramRail" aria-hidden="true">' +
      (m.percent == null ? '' : '<i style="width:' + m.percent + '%"></i>') +
      (m.boundary == null ? '' : '<span style="left:' + m.boundary + '%"></span>') + '</div>'
    updateLiveRegion($('ramPlan'),
      '<div class="ramHeadline"><strong>' + (m.percent == null ? 'Unknown' : num(m.percent, 1, '%')) +
      '</strong><span>' + esc(m.amount) + '<small>Estimated use · ' + esc(signal.reason) + '</small></span></div>' +
      rail + (m.boundary == null ? '' : '<small class="ramBoundary">Marker · reserve begins at ' + num(m.boundary,1,'%') + ' use</small>') +
      '<div class="ramLabels">' + [
        ['Headroom', amount(m.head)], ['Target reserve', amount(m.boundary == null ? null : m.reserve)],
        [m.margin, amount(m.balance == null ? null : Math.abs(m.balance))]
      ].map(fact).join('') + '</div>')
    const gpu = fresh95(s.gpuAt ?? s.ts, 20) ? s.gpuMem : null
    updateLiveRegion($('ramFacts'), [
      ['Wired',amount(s.wired)], ['Compressed',amount(s.compressed)], ['File-backed',amount(s.cached)],
      ['Shared GPU',amount(gpu)], ['Swap used',amount(s.swap)], ['Swap out',measured(s.swapOut) ? rate52(s.swapOut) : 'Unknown']
    ].map(fact).join(''))
  }

  const relative = t => 1 - (s.ts - t) / (minutes * 60)
  function locate(t) {
    let lo = 0, hi = samples.length - 1
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (samples[mid][0] < t) lo = mid + 1
      else hi = mid
    }
    return lo && t - samples[lo-1][0] <= samples[lo][0] - t ? lo - 1 : lo
  }
  function inspect() {
    const marker = plot.lastElementChild
    latest.disabled = pinned == null
    const t = pinned ?? hover ?? s.ts
    const i = locate(t), row = samples[i]
    const missing = !row || (pinned != null && row[0] !== t) ||
      (hover != null && pinned == null && Math.abs(row[0] - t) > gap85(t))
    marker.hidden = missing
    if (!missing) marker.style.left = (100 * relative(row[0])) + '%'
    const msg = missing ? (pinned != null ? 'Sample outside this window' : 'No sample here') :
      [stamp(row[0]),amount(row[2].m.used),row[2].pressure + ' pressure'].join(' · ')
    readout.textContent = msg
    plot.setAttribute('aria-valuenow', i)
    plot.setAttribute('aria-valuemax', Math.max(0,samples.length-1))
    plot.setAttribute('aria-valuetext', msg)
  }

  function history() {
    samples = historyPoints(s.ts - minutes * 60, s.ts)
    updateLiveRegion($('ramTimes'), [1,.5,0].map(x =>
      '<span>' + new Date((s.ts - x*minutes*60)*1000).toTimeString().slice(0,5) + '</span>'
    ).join(''))
    const paths = new Map()
    let last = null
    for (const row of samples) {
      const m = row[2].m
      if (m.percent == null) { last = null; continue }
      const x = (600 * relative(row[0])).toFixed(2)
      const y = (115 - m.percent * 1.1).toFixed(2)
      const tone = memoryCue115(row).tone
      const join = last && !traceGap85(last.t, row[0])
      const point = x + ' ' + y
      if (!paths.has(tone)) paths.set(tone, [])
      paths.get(tone).push('M' + (join ? last.point : point) + 'L' + point)
      if (m.boundary != null && join && last.boundary === m.boundary) {
        if (!paths.has('limit')) paths.set('limit', [])
        const segments = paths.get('limit')
        if (!last.linked) segments.push('M' + last.x + ' ' + (115 - 1.1 * m.boundary).toFixed(2))
        segments.push('H' + x)
      }
      last = {t:row[0], x, point, boundary:m.boundary, linked: join && last.boundary === m.boundary}
    }
    plot.firstElementChild.innerHTML = [...paths].map(([tone, path]) =>
      '<path vector-effect="non-scaling-stroke" fill="none" ' +
      (tone === 'limit' ? 'stroke="var(--secondary)" stroke-width="1" stroke-dasharray="4 4"' :
        'stroke="' + tone + '" stroke-width="2.5" stroke-linecap="round"') +
      ' d="' + path.join('') + '"/>').join('')
    inspect()
  }

  function underPointer(e) {
    const r = plot.getBoundingClientRect()
    return s.ts - (1 - cap84(100 * (e.clientX-r.left)/r.width) / 100) * minutes * 60
  }
  plot.onpointermove = e => { if (pinned == null) { hover = underPointer(e); inspect() } }
  plot.onpointerleave = () => { hover = null; inspect() }
  plot.onclick = e => {
    const t = underPointer(e), row = samples[locate(t)]
    if (row && Math.abs(row[0]-t) <= gap85(t)) { pinned = row[0]; inspect() }
  }
  latest.onclick = () => { pinned = hover = null; plot.focus({preventScroll:true}); inspect() }
  plot.onkeydown = e => {
    if (!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End','Escape'].includes(e.key)) return
    e.preventDefault()
    e.stopPropagation()
    if (e.key === 'Escape') return latest.onclick()
    const i = locate(pinned ?? s.ts)
    const delta = ['ArrowLeft','ArrowDown'].includes(e.key) ? -1 : 1
    const next = e.key === 'Home' ? 0 : e.key === 'End' ? samples.length-1 : i + delta
    pinned = samples[Math.min(samples.length-1,Math.max(next,0))]?.[0] ?? null
    inspect()
  }
  const intervals = $('ramHistory').querySelectorAll('[data-minutes]')
  for (const btn of intervals) btn.onclick = () => {
    minutes = Number(btn.dataset.minutes)
    for (const item of intervals) item.setAttribute('aria-pressed', item === btn)
    pinned = hover = null
    history()
  }

  const field = $('ramFind'), sortBy = $('ramSort')
  const ramList = $('ramList')
  const perPage = 6
  const processAvailable = () => current85() && s.processScanValid === true && !s.portable
  function consumers() {
    const query = field.value.trim().toLowerCase()
    const kind = sortBy.value
    const rows = s.processScanValid && Array.isArray(s.jobs) && s.control ? activity61(5) : []
    const trends = s.origin?.system?.trends || {}
    const filtered = rows.filter(r => {
      if (kind === 'growth' && !(r.growth > 0)) return false
      if (kind === 'ssh' && !r.ssh) return false
      if (kind === 'vm' && !/Virtualization\.VirtualMachine|Virtual machines?|\bqemu-system|\bVirtualBoxVM/i.test(r.name + ' ' + r.job)) return false
      return [r.name,r.pid,r.source,r.job].join(' ').toLowerCase().includes(query)
    })
    if (kind === 'growth') filtered.sort((a,b) => b.growth - a.growth || a.pid - b.pid)
    const last = Math.max(0, Math.ceil(filtered.length / perPage) - 1)
    page = Math.min(last, page)
    $('ramNext').disabled = page >= last
    $('ramPrevious').disabled = page === 0
    $('ramPage').textContent = filtered.length ? (page+1) + ' / ' + (last+1) : ''
    $('ramCoverage').textContent = !s.processScanValid ? 'Process sample unavailable' :
      filtered.length + ' of ' + rows.length + ' measured · Bars show share of physical capacity. Growth alone cannot identify a leak.'
    const start = page * perPage
    const result = filtered.slice(start, start + perPage).map(r => {
      const trend = trends[r.pid]
      const changes = Array.isArray(trend) && Number.isFinite(trend[0]) && measured(trend[1]) && trend[1] > 0 ?
        (trend[0] > 0 ? '+' : '') + bytes(trend[0]) + ' / ' + trend[1] + 's' : 'No trend'
      const share = s.ram > 0 && Number.isFinite(s.ram) ? cap84(100 * r.v / s.ram) : null
      const bar = share == null ? '' : '<div aria-hidden="true" class="ramBar"><i style="width:' + share + '%"></i></div>'
      const id = s.control.ids?.[r.pid]
      const button = processAvailable() && id && Number.isSafeInteger(r.pid)
        ? '<button data-pid="' + r.pid + '" data-revision="' + esc(id) + '" aria-label="Controls for ' + esc(r.name) + ', PID ' + r.pid + '">Controls</button>'
        : '<small>Observe only</small>'
      const value = r.v < GiB ? num(r.v/2**20,1,' MiB') : amount(r.v)
      return '<div class="ramTask" data-key="' + esc([r.pid,id,r.name].join('/')) + '">' +
        '<div><b>' + esc(r.name) + '</b><small>PID ' + esc(r.pid) + ' · ' + esc(r.source || 'Origin unknown') + '</small></div>' +
        '<div><b>' + esc(value) + '</b> ' + (r.mem == null ? 'RSS' : 'footprint') + bar + '</div>' +
        '<div>' + esc(changes) + '</div>' + button + '</div>'
    }).join('')
    if (!ramList.matches(':active')) updateLiveRegion(ramList, result || '<p>No matching measurements.</p>')
  }
  ramList.onclick = e => {
    const b = e.target.closest('button[data-pid]')
    if (!b || !processAvailable() || String(s.control.ids?.[b.dataset.pid]) !== b.dataset.revision) return
    panel46([Number(b.dataset.pid)])
  }
  field.oninput = sortBy.onchange = () => { page = 0; consumers() }
  $('ramPrevious').onclick = () => { page = Math.max(0,page-1); consumers() }
  $('ramNext').onclick = () => { page++; consumers() }

  const runs = $('ramRuns')
  const commands = {queued:['pause','stop'],running:['pause','stop'],paused:['resume','stop'],failed:['resume']}
  const batchAvailable = () => current85() && !s.portable && s.waves?.available === true &&
    Date.now()/1000 >= s.ts && Date.now()/1000 - s.ts <= 15
  let pending = null, positions = new Map()
  const fraction = v => measured(v) && v <= 1 ? num(100*v,1,'%') : 'Unavailable'
  function batches() {
    const valid = s.waves?.available === true && Array.isArray(s.waves.jobs)
    // Ledger timestamps change after each commit. Keep job targets anchored.
    const rows = valid ? s.waves.jobs.slice(0,40).sort((a,b) =>
      (positions.get(a.job) ?? 40) - (positions.get(b.job) ?? 40)) : []
    if (valid) positions = new Map(rows.map((r,i) => [r.job,i]))
    const allowed = batchAvailable()
    if (pending && (!allowed || Date.now() >= pending.until ||
        !rows.some(r => r.job === pending.job && r.revision === pending.revision))) pending = null
    const html = rows.map(row => {
      const {job,state,revision,done,total,updated} = row
      const pct = Number.isSafeInteger(done) && done >= 0 && Number.isSafeInteger(total) && done <= total && total > 0 ?
        100 * done / total : null
      const moving = grew('wave/' + job, done, total, updated, allowed && ['running','queued'].includes(state))
      const meter = receivedMeter(pct, moving, 'Committed · ' + job, state === 'completed' ? 'done' : state)
      const options = allowed && Object.hasOwn(commands,state) && typeof revision === 'string' && revision
        ? commands[state] : []
      const buttons = options.map(action => '<button data-id="' + esc(job) + '" data-revision="' +
        esc(revision) + '" data-do="' + action + '" aria-label="' + action + ' batch ' + esc(job) +
        '"' + (pending?.job === job ? ' disabled' : '') + '>' + action[0].toUpperCase() + action.slice(1) + '</button>').join('')
      return '<div class="ramBatch" data-key="' + esc(job) + '"><div class="spread"><b>' +
        esc(row.task) + ' · ' + esc(state) + '</b><span>' + count(done) + ' / ' + count(total) + ' committed</span></div>' +
        '<small>' + esc(row.source || 'Source unknown') + ' · ' + esc(job.slice(0,12)) + (job.length > 12 ? '…' : '') + '</small>' +
        '<details><summary><span class="ramMeter">' + meter + 'Checkpoint details</span></summary>' +
        '<p>Job ' + esc(job) + '</p><p>' +
        count(row.waves) + ' waves · Batch size ' + count(row.batch) + ' · ' + count(row.bytes) + ' B · ' +
        (measured(updated) && updated > 0 ? esc(new Date(updated*1000).toLocaleString()) : 'Update time unknown') +
        '</p><p>Last worker peak · ' + fraction(row.worker_fraction) + ' of limit · Guest at boundary · ' +
        fraction(row.guest_fraction) + ' of capacity</p><p>' + (row.archived === true ? 'Archive verified' :
          row.archived === false ? 'No verified archive' : 'Archive status unavailable') +
        '</p></details><div class="spread"><span>' + esc(row.reason || '') + '</span><div class="row">' + buttons + '</div></div></div>'
    }).join('')
    if (!runs.matches(':active')) updateLiveRegion(runs, html || '<small>' +
      (valid ? 'No registered jobs' : 'Batch status unavailable') + '</small>')
    const message = !allowed && rows.length ? 'Read only · waiting for fresh status' : pending ?
      'Awaiting confirmation from the runner' : s.waves?.feedback || ''
    if ($('ramFeedback').textContent !== message) $('ramFeedback').textContent = message
  }
  runs.onclick = e => {
    const b = e.target.closest('button[data-do]')
    if (!b || !batchAvailable()) return
    const {id, revision, do:action} = b.dataset
    const row = s.waves.jobs.find(r => r.job === id && r.revision === revision)
    if (!row || !Object.hasOwn(commands,row.state) || !commands[row.state].includes(action) || pending?.job === id) return
    pending = {job:id,revision,until:Date.now()+12000}
    send('waveControl', id, {action, revision, observed:String(s.ts)})
    batches()
  }

  function paint() {
    capacity(current85())
    history()
    consumers()
    batches()
  }
  return {paint}
})()
