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

  const pressureTone = pressure => ({Normal:tones115.normal, Elevated:tones115.watch, Critical:tones115.high})[pressure] || tones115.unknown
  const facts = [
    ['Wired','lock96','Resident pages that macOS cannot page out.'],
    ['Compressed','inference','Physical space occupied by compressed memory. This is separate from the original size.'],
    ['File-backed','storage','Memory backed by files. Some pages can be reclaimed.'],
    ['Shared GPU','gpu','Reported GPU allocation. It can overlap process memory and is not an extra pool.'],
    ['Swap used','storage','Storage occupied by swapped pages. It can remain allocated after pressure falls.'],
    ['Swap out','signals','New writes to swap per second. A zero rate does not imply empty swap.']
  ]
  let selectedFact = 0
  const polar = (pct, radius) => {
    const angle = (140 + pct * 2.6) * Math.PI / 180
    return [(110 + radius*Math.cos(angle)).toFixed(2),(110 + radius*Math.sin(angle)).toFixed(2)].join(' ')
  }
  const ticks = Array.from({length:41}, (_,i) =>
    'M' + polar(i*2.5,104) + 'L' + polar(i*2.5,i%4 ? 101 : 96)).join('')
  function dial(m) {
    const arc = 'M' + polar(0,83) + 'A83 83 0 1 1 ' + polar(100,83)
    const value = m.percent == null ? 'Unknown' : num(m.percent,1,'%')
    return '<div class="ramDial"><svg viewBox="0 0 220 178" aria-hidden="true" fill="none">' +
      '<path d="' + ticks + '" stroke="var(--secondary)" stroke-width="1.5"/>' +
      '<path d="' + arc + '" stroke="var(--edge)" stroke-width="16" stroke-linecap="round"/>' +
      '<path d="' + arc + '" pathLength="100" stroke="var(--ramTone)" stroke-width="16" stroke-linecap="round" ' +
      'class="ramArc" stroke-dasharray="100 100" stroke-dashoffset="' + (100-(m.percent ?? 0)) + '" opacity="' + (m.percent ? 1 : 0) + '"/>' +
      (m.boundary == null ? '' : '<path d="M' + polar(m.boundary,72) + 'L' + polar(m.boundary,94) + '" stroke="var(--text)" stroke-width="3"/>') +
      '</svg><div><strong>' + value + '</strong><small>Estimated use</small></div></div>'
  }
  // Short traces use only measured rows from the existing one-hour buffer.
  const streams = ['wired','compressed',null,null,'swap','swapOut']
  function spark(rows, i) {
    const key = streams[i]
    if (!key) return {html:'<small>Snapshot</small>', summary:''}
    const points = rows.filter(([,r])=>measured(r?.[key]) && !(i < 2 && measured(r.ram) && r[key] > r.ram))
    if (points.length < 2) return {html:'<small>Awaiting history</small>', summary:''}
    const peak = Math.max(...points.map(([,r])=>r[key]))
    const scale = peak || 1
    let last = null
    const trace = points.map(([t,r]) => {
      const verb = last == null || traceGap85(last,t) ? 'M' : 'L'
      last = t
      return verb + (100*(t-s.ts+300)/300).toFixed(2) + ' ' + (21-18*r[key]/scale).toFixed(2)
    }).join('')
    const summary = '5 min peak ' + (i===5 ? rate52(peak) : amount(peak)) + ' · ' + points.length + ' readings. '
    return {summary,html:'<svg class="ramSpark" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true">' +
      '<path d="'+trace+'" stroke="currentColor" fill="none" stroke-width="1.7" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>'}
  }
  function capacity(live) {
    $('ram').classList.toggle('ramLive', live)
    const m = memoryCapacity112(s)
    const pressure = ['Normal','Elevated','Critical'].includes(s.pressure) ? s.pressure : 'Unknown'
    const signal = memorySignal114(m, pressure, live)
    $('ramBalance').style.setProperty('--ramTone', signal.tone)
    $('ramStatus').style.setProperty('--pressure',live ? pressureTone(pressure) : tones115.unknown)
    $('ramStatus').textContent = live ? pressure + ' pressure' : 'Last reading'
    $('ramStamp').textContent = (live ? 'Sample ' : 'Stale · ') + stamp(s.ts)
    updateLiveRegion($('ramPlan'), dial(m) + '<div class="ramLabels">' +
      [['Used / physical',m.amount],['Headroom', amount(m.head)], ['Target reserve', amount(m.boundary == null ? null : m.reserve)],
        [m.margin, amount(m.balance == null ? null : Math.abs(m.balance))]].map(fact).join('') +
      '</div><small class="ramBoundary">' + esc(signal.reason) + (m.boundary == null ? '' : ' · Reserve marker at ' + num(m.boundary,1,'%')) + '</small>')
    const gpu = fresh95(s.gpuAt ?? s.ts, 20) ? s.gpuMem : null
    const values = [s.wired,s.compressed,s.cached,gpu,s.swap,s.swapOut]
    const rows = [...buffer].filter(([t]) => t >= s.ts-300 && t <= s.ts).sort((a,b) => a[0]-b[0])
    const traces = facts.map((_,i)=>spark(rows,i))
    updateLiveRegion($('ramFacts'),facts.map(([name,key],i) => {
      const v = values[i]
      const valid = measured(v) && !(i < 3 && m.total != null && v > m.total)
      const value = !valid ? 'Unknown' : i === 5 ? rate52(v) : amount(v)
      return '<button data-fact="' + i + '" aria-pressed="' + (selectedFact === i) + '" aria-controls="ramExplain">' +
        '<small>' + icon(key) + name + '</small><b>' + esc(value) + '</b>' + traces[i].html + '</button>'
    }).join(''))
    const v = values[selectedFact]
    const share = selectedFact < 3 && measured(v) && m.total && v <= m.total ? num(v/m.total*100,1,'%') + ' of RAM. ' : ''
    $('ramExplain').textContent = traces[selectedFact].summary + share + facts[selectedFact][2]
  }
  $('ramFacts').onclick = e => {
    const choice = e.target.closest('[data-fact]')
    if (choice) { selectedFact = Number(choice.dataset.fact); capacity(current85()) }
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
    const missing = !row || (pinned == null && hover == null && row[0] !== s.ts) || (pinned != null && row[0] !== t) ||
      (hover != null && pinned == null && Math.abs(row[0] - t) > gap85(t))
    marker.hidden = missing
    if (!missing) marker.style.left = (100 * relative(row[0])) + '%'
    const dot = marker.firstElementChild
    dot.hidden = missing || row[2].m.percent == null
    if (!dot.hidden) {
      dot.style.top = (100*ordinate(row[2].m.percent)/120)+'%'
      dot.style.background = memoryCue115(row).tone
    }
    const msg = missing ? (pinned != null ? 'Sample outside this window' : 'No sample here') :
      [stamp(row[0]),amount(row[2].m.used),row[2].pressure + ' pressure',
        overlay == null ? '' : (overlay === 0 ? 'CPU ' : 'GPU ') + (compare(row) == null ? 'Unknown' : num(compare(row),1,'%'))].filter(Boolean).join(' · ')
    readout.textContent = msg
    plot.setAttribute('aria-valuenow', i)
    plot.setAttribute('aria-valuemax', Math.max(0,samples.length-1))
    plot.setAttribute('aria-valuetext', msg)
  }

  let overlay = null, peak = null
  const ordinate = pct => (99 - .94*pct).toFixed(2)
  const compare = row => overlay != null && measured(row[1][overlay]) && row[1][overlay] <= 100 ? row[1][overlay] : null
  const peakButton = $('ramPeak')
  const toggles = $('ramInspect').querySelectorAll('[data-overlay]')
  for (const b of toggles) b.onclick = () => {
    const index = Number(b.dataset.overlay)
    overlay = overlay === index ? null : index
    for (const other of toggles) other.setAttribute('aria-pressed', Number(other.dataset.overlay) === overlay)
    history()
  }
  peakButton.onclick = () => {
    if (peak) { pinned = peak[0]; inspect(); plot.focus({preventScroll:true}) }
  }
  function history() {
    samples = historyPoints(s.ts - minutes * 60, s.ts)
    updateLiveRegion($('ramTimes'), [1,.5,0].map(x =>
      '<span>' + new Date((s.ts - x*minutes*60)*1000).toTimeString().slice(0,5) + '</span>'
    ).join(''))
    const paths = new Map()
    const add = (key, segment) => {
      if (!paths.has(key)) paths.set(key, [])
      paths.get(key).push(segment)
    }
    let last = null, floor = null
    peak = null
    for (const row of samples) {
      const {m,pressure} = row[2]
      const x = (600 * relative(row[0])).toFixed(2)
      const join = last && !traceGap85(last.t,row[0])
      const point = m.percent == null ? null : x + ' ' + ordinate(m.percent)
      const extra = compare(row)
      if (point) {
        if (!peak || m.percent >= peak[2].m.percent) peak = row
        const linked = join && last.point
        add(memoryCue115(row).tone,'M' + (linked || point) + 'L' + point)
        if (linked) {
          if (!floor) { floor = ['M'+last.x+' 99L'+last.point]; add('area',floor) }
          floor.push('L'+point)
        }
      }
      if (floor && (!point || !join)) { floor.push('L'+last.x+' 99Z'); floor = null }
      const connected = join && m.boundary != null && last.boundary === m.boundary
      if (connected) {
        if (!last.connected) add('limit','M'+last.x+' '+ordinate(m.boundary))
        add('limit','H'+x)
      }
      if (join && extra != null && last.extra != null)
        add('compare','M'+last.x+' '+ordinate(last.extra)+'L'+x+' '+ordinate(extra))
      // Pressure has its own axis. Height distinguishes states without relying on color.
      const y = {Normal:117,Elevated:112,Critical:107}[pressure] ?? 119
      if (!join || pressure !== last.pressure) add('strip'+pressureTone(pressure),'M'+x+' '+y)
      add('strip'+pressureTone(pressure),'H'+x)
      last = {x,connected,t:row[0],point,pressure,boundary:m.boundary,extra}
    }
    if (floor) floor.push('L'+last.x+' 99Z')
    const svg = '<defs><linearGradient id="ramFill" x2="0" y2="1"><stop stop-color="var(--action)" stop-opacity=".19"/><stop offset="1" stop-color="var(--action)" stop-opacity=".02"/></linearGradient></defs>'
    const line = (key, stroke, width, dash = '') => paths.has(key) ?
      '<path vector-effect="non-scaling-stroke" fill="none" stroke-linecap="round" stroke="'+stroke+'" stroke-width="'+width+'" '+dash+' d="'+paths.get(key).join('')+'"/>' : ''
    plot.firstElementChild.innerHTML = svg +
      '<path fill="url(#ramFill)" d="'+(paths.get('area') || []).map(part=>part.join('')).join('')+'"/>' +
      line('compare', 'var(--info102)',1.6) + line('limit','var(--secondary)',1,'stroke-dasharray="4 4"') +
      [...paths.keys()].map(k=> k.startsWith('strip') ? line(k,k.slice(5),4) : k.startsWith('var(') ? line(k,k,2.6) : '').join('')
    peakButton.disabled = !peak
    peakButton.textContent = peak ? 'Peak ' + num(peak[2].m.percent,1,'%') : 'No peak'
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
  const groups = [
    ['vm','VMs','system',r => /^(?:com\.apple\.Virtualization\.VirtualMachine|Virtual machines?|qemu-system-[\w-]+|VirtualBoxVM)$/i.test(r.name)],
    ['ssh','SSH','network',r => r.ssh],
    ['agents','Agents & models','assistance',r => /^(?:Hermes(?: Agent| Desktop)?|llama-server|ollama|mlx_lm\.server|claude|codex|ChatGPT)$/i.test(r.name)],
    ['runtime','Runtimes','inference',r => /^(?:python[\d.]*|java|node|ruby|deno|bun|swift|perl|dotnet)$/i.test(r.name)],
    ['system','OS services','ram',r => /^(?:kernel_task|launchd|WindowServer|Finder|Dock|loginwindow|powerd|mds|mds_stores|coreaudiod|cfprefsd|syslogd|runningboardd)$/.test(r.name)]
  ]
  $('ramGroups').onclick = e => {
    const group = e.target.closest('[data-kind]')?.dataset.kind
    if (!group) return
    sortBy.value = group === sortBy.value ? 'size' : group
    page = 0
    consumers()
  }
  function consumers() {
    const query = field.value.trim().toLowerCase()
    const kind = sortBy.value
    const ready = s.processScanValid === true && Array.isArray(s.jobs) && !!s.control
    const rows = ready ? activity61(5).filter(row => Number.isFinite(row.v)) : []
    const trends = s.origin?.system?.trends || {}
    const group = groups.find(g => g[0] === kind)
    updateLiveRegion($('ramGroups'),groups.map(([key,label,mark,test]) =>
      '<button data-kind="' + key + '" aria-pressed="' + (key===kind) + '">' + icon(mark) + esc(label) +
      '<b>' + (ready ? rows.filter(test).length : '?') + '</b></button>').join(''))
    const filtered = rows.filter(r => {
      if (kind === 'growth' && !(r.growth > 0)) return false
      if (group && !group[3](r)) return false
      return [r.name,r.pid,r.source,r.job].join(' ').toLowerCase().includes(query)
    })
    if (kind === 'growth') filtered.sort((a,b) => b.growth - a.growth || a.pid - b.pid)
    const last = Math.max(0, Math.ceil(filtered.length / perPage) - 1)
    page = Math.min(last, page)
    $('ramNext').disabled = page >= last
    $('ramPrevious').disabled = page === 0
    $('ramPage').textContent = filtered.length ? (page+1) + ' / ' + (last+1) : ''
    $('ramCoverage').textContent = !ready ? 'Process sample unavailable' :
      filtered.length + ' of ' + rows.length + ' measured · Bars show share of physical capacity. Groups use reported names except SSH, which requires session evidence.'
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
        '<details><summary><b>' + esc(r.name) + '</b><small>PID ' + esc(r.pid) + ' · ' + esc(r.source || 'Origin unknown') + '</small></summary>' +
        '<small>Parent PID ' + count(r.pp) + ' · ' + esc(r.job) + '</small><small>' + esc(r.state) +
        (r.ssh ? ' · SSH ancestry observed' : ' · No confirmed SSH ancestry') + '</small></details>' +
        '<div><b>' + esc(value) + '</b> ' + (r.mem == null ? 'RSS' : 'footprint') + bar + '</div>' +
        '<div>' + esc(changes) + (trend?.[2] ? '<small>Sustained growth</small>' : '') + '</div>' + button + '</div>'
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
