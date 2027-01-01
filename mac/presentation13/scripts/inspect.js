// The inspector is a local snapshot. Only exact timestamps join metrics to a witness.
const witness130 = (() => {
  const dialog = $('sample130'), witnesses = new Map()
  const fields = ['CPU', 'GPU', 'Host reads', 'Host writes', 'Battery', 'Receive', 'Send', 'RAM used']
  const indices = [0, 1, 2, 3, 4, 5, 6, 8]
  const value = (i, x) => !Number.isFinite(x) ? 'Unknown' :
    i === 7 ? gb(x) : [0,1,4].includes(i) ? num(x,1,'%') : rate(x)
  const clock = t => new Date(t * 1000).toLocaleString()
  const route = {
    overview:['map','history','system'], map:['jobs','network'], continuity:['queue','priorities'],
    signals:['assistance','history'], network:['downloads','map'], jobs:['map','priorities'],
    ram:['jobs','continuity','queue'],
    priorities:['jobs','queue'], system:['storage','history'], inference:['assistance','queue'],
    storage:['downloads','system'], iot:['radio','network'], radio:['iot','network'],
    queue:['continuity','priorities'], downloads:['network','storage'], history:['overview','signals'],
    assistance:['inference','signals']
  }
  const liveName = v => pages[v] + ' ↗'
  const line = (label, detail) => '<div class="route130"><span>' + esc(String(label)) +
    '</span><b>' + esc(String(detail)) + '</b></div>'
  const section = (label, body) => '<section><h3>' + esc(label) + '</h3>' + body + '</section>'
  let anchor, rows, selected, evidence, lastTime

  function observe(frame) {
    if (!Number.isSafeInteger(frame.ts)) return
    if (frame.ts < lastTime) witnesses.clear()
    lastTime = frame.ts
    if (witnesses.has(frame.ts) ||
        !live13(frame.ts, Date.now()/1000)) return
    const jobs = frame.processScanValid && Array.isArray(frame.jobs) ? frame.jobs : []
    const interval = jobs.some(j => Number.isFinite(j[12]) && j[12] >= 0)
    const cpu = row => row[interval ? 12 : 4]
    const measured = jobs.reduce((best, j) =>
      Number.isFinite(cpu(j)) && cpu(j) > 0 && (!best || cpu(j) > cpu(best)) ? j : best, null)
    const origin = measured ? originText112([measured], frame) : ''
    const lead = measured ? [String(measured[10] || measured[0]).slice(0,80), measured[1],
      cpu(measured), origin || 'Origin unconfirmed', interval ? 'Sample interval' : 'OS average'] : null
    const control = frame.control?.decisions
    const health = frame.cost130, dispatch = frame.dispatch130
    const sensorRows = frame.iot95?.rows
    const sensors = Array.isArray(sensorRows) ? sensorRows.filter(r => Array.isArray(r) &&
      Number.isFinite(r[3]) && Number.isFinite(r[4]) && r[4] >= 0 &&
      frame.ts >= r[3] && frame.ts-r[3] <= r[4]).length : null
    const lanes = frame.sentinel86?.lanes
    const ssh = frame.origin?.socketState === 'Live' ? frame.origin.sessions : null
    const summary = [
      ['SSH sessions', ssh], ['OS-confirmed reductions', control?.confirmed],
      ['Queue', dispatch?.count], ['Fresh imported sensors', sensors],
      ['Wi-Fi signal', fresh95(frame.radio?.stamp,120) && frame.radio?.wifi?.signal < 0
        ? frame.radio.wifi.signal + ' dBm' : null],
      ['Configured integrity scopes', Array.isArray(lanes) ? lanes.length : null],
      ['Local free', Number.isFinite(frame.local?.[1]) ? spaceGB(frame.local[1]) : null]
    ]
    witnesses.set(frame.ts,{lead,summary,health,dispatch,reason:frame.control?.reason,
      cpu:frame.review?.cost?.cpuHost})
    while (witnesses.size > 90) witnesses.delete(witnesses.keys().next().value)
  }

  function capture(t) {
    const history = new Map()
    for (const [time, v] of history88) if (time > t - 2700 && time <= t) history.set(time,v)
    for (const [time, v] of buffer) if (time > t - 2700 && time <= t) history.set(time,pack116(v))
    rows = [...history].sort((a,b) => a[0]-b[0])
    anchor = t
    evidence = new Map(witnesses)
    selected = t
    draw()
  }

  const valid = (idx,x) => Number.isFinite(x) && x>=0 && (![0,1,4].includes(idx) || x<=100)

  function series(data, idx, start, width, hi) {
    const points = data.filter(([,v]) => valid(idx,v[idx]))
    if (!points.length) return {count:0, path:'', text:'Unknown'}
    const values = points.map(([,v]) => v[idx])
    let last, path = '', broken = false
    for (const [time, row] of data) {
      if (!valid(idx,row[idx])) { last = null; broken = true; continue }
      const gap = last != null && traceGap85(last,time)
      broken ||= gap
      const x = (time-start)*600/width, y = 96 - row[idx]*92/hi
      path += (last == null || gap ? 'M' : 'L') + x.toFixed(2) + ',' + y.toFixed(2) + 'h0.01'
      last = time
    }
    return {count:values.length, path, mean:values.reduce((a,b)=>a+b,0)/values.length,
      partial:broken || points[0][0]-start > 6 || start+width-points.at(-1)[0]>6}
  }

  function healthView(cost) {
    if (!cost) return '<p>Collector timings unavailable for this sample.</p>'
    const prior = cost.last
    const top = Object.entries(cost.stages || {}).sort((a,b) => b[1]-a[1])
    return '<p>Wall time per stage · ' + cost.cadence + ' s target. Timings can overlap. ' +
      'Background workers and renderer cost are separate.</p>' +
      (prior ? line('Prior frame · ' + prior.cadence + ' s target', prior.bytes + ' B') +
        line('Encode / write to pipe', prior.encodeMs + ' / ' + prior.sendMs + ' ms') +
        line('Prior cycle / recent p95', prior.totalMs + ' / ' + prior.p95Ms + ' ms') +
        line('Cycles over their target', prior.missed + ' of ' + prior.frames) : '') +
      '<details><summary>' + esc(top[0]?.[0] || 'Stages') + ' · ' +
      (top.length ? esc(String(top[0][1])) + ' ms · ' : '') + 'All timings</summary>' +
      top.map(([name,ms]) => line(name,ms+' ms')).join('') + '</details>'
  }

  function context(w) {
    if (!w) return '<p>Session evidence unavailable at this time. No current process substituted.</p>'
    const j = w.lead, q = w.dispatch
    const leader = j ? line(j[0] + ' · PID ' + j[1],num(j[2],1,'%')) +
      '<p>' + esc(j[3]) + ' · ' + j[4] + ' · 100% per logical core. Coincidence alone cannot establish cause.</p>' :
      '<p>No positive CPU reading with a valid process scan.</p>'
    const queue = !q || q.limited ? '<p>Dispatch order unavailable.</p>' :
      q.count === 0 ? '<p>No pending dispatch.</p>' :
      line('Current eligibility ranking',(q.order || []).join(' → ') || 'Held') +
      line('Over 15 min since service or arrival',q.waiting) +
      line('Repeated source and destination pairs',q.duplicates) +
      '<p>One scheduling decision per work unit. Start times depend on competing work.</p>'
    return leader + w.summary.map(([name,n]) => line(name,n ?? 'Unknown')).join('') +
      section('Admission and priority',line('Scheduler',w.reason || 'Unknown') + queue) +
      section('Collector budget',line('App and sampled workers · host CPU',
        Number.isFinite(w.cpu) ? num(w.cpu,2,'%') : 'Unknown') + healthView(w.health))
  }

  // Keep the time domain fixed while stepping, including when telemetry is sparse.
  let windowRows = []
  function draw() {
    const span = Number($('span130').value), start = anchor-span
    windowRows = rows.filter(([t]) => t > start && t <= anchor)
    const prior = rows.filter(([t]) => t > start-span && t <= start)
    const metric = Number($('peakKey130').value)
    const traces = fields.map((label,i) => {
      const idx = indices[i]
      const high = [0,1,4].includes(idx) ? 100 :
        Math.max(1,...[...windowRows,...prior].map(([,v]) => valid(idx,v[idx]) ? v[idx] : 0))
      const a = series(windowRows,idx,start,span,high)
      const b = series(prior,idx,start-span,span,high)
      const path = (r,type) => r.count ? '<path class="'+type+'" d="'+r.path+'"/>' : ''
      const lines = path(b,'previous153') + path(a,'current153')
      const count = r => r.count ? r.count+(r.partial?' partial':' samples') : 'No samples'
      const means = 'Mean '+value(i,a.mean)+' · '+count(a)+'<br>Prior '+value(i,b.mean)+' · '+count(b)
      const card = '<button class="measure153" data-index="'+i+'" aria-pressed="'+(i===metric)+'">'+
        '<span>'+label+'</span><strong></strong><svg aria-hidden="true" viewBox="0 0 600 100" preserveAspectRatio="none">'+
        lines+'</svg><small>'+means+'</small></button>'
      return {card,lines,high}
    })
    const active = traces[metric]
    $('metric153').textContent = fields[metric]
    $('ceiling153').textContent = value(metric,active.high)
    $('chart153').innerHTML = active.lines
    $('from153').textContent = stamp(start)
    $('end153').textContent = stamp(anchor)
    $('scrub153').max = Math.max(0,windowRows.length-1)
    $('scrub153').disabled = windowRows.length<2
    $('peak130').title = 'Window ending ' + clock(anchor)
    $('peak130').disabled = !peak()
    const grid = $('grid153')
    const focus = grid.contains(document.activeElement) ? document.activeElement.dataset.index : null
    grid.innerHTML = traces.map(t=>t.card).join('')
    if (focus != null) grid.children[focus].focus({preventScroll:true})
    inspect()
  }

  function inspect() {
    const index = windowRows.findIndex(([t])=>t===selected)
    const exact = windowRows[index]?.[1] || []
    const span = Number($('span130').value), i = Number($('peakKey130').value)
    const read = k => valid(indices[k],exact[indices[k]]) ? value(k,exact[indices[k]]) : 'Unknown'
    $('when130').textContent = 'Frozen · ' + clock(selected)
    $('reading153').textContent = read(i)
    $('marker153').hidden = index<0
    $('marker153').style.left = (100*(1-(anchor-selected)/span))+'%'
    $('scrub153').value = Math.max(0,index)
    $('scrub153').setAttribute('aria-valuetext',index<0 ? 'No matching sample' :
      clock(selected)+' · '+fields[i]+' '+read(i))
    $('step153').textContent = index<0 ? 'No sample' : (index+1)+' / '+windowRows.length
    fields.forEach((label,k) => {
      $('grid153').children[k].querySelector('strong').textContent = read(k)
    })
    $('context153').innerHTML = section('Highest observed CPU process',context(evidence.get(selected)))
  }

  $('grid153').onclick = e => {
    const el = e.target.closest('button[data-index]')
    if (!el) return
    el.focus({preventScroll:true})
    $('peakKey130').value = el.dataset.index
    draw()
    if (e.detail && $('chart153').getBoundingClientRect().top < dialog.getBoundingClientRect().top+100) {
      dialog.scrollTop = 0
      $('scrub153').focus({preventScroll:true})
    }
  }
  $('scrub153').oninput = e => {
    const row = windowRows[Number(e.target.value)]
    if (row) { selected=row[0]; inspect() }
  }
  $('chart153').onclick = e => {
    const bounds = e.currentTarget.getBoundingClientRect()
    const span = Number($('span130').value)
    const at = anchor - span*(bounds.right-e.clientX)/bounds.width
    const hit = windowRows.reduce((best,row) => !best || Math.abs(row[0]-at)<Math.abs(best[0]-at) ? row : best,null)
    if (!hit || Math.abs(hit[0]-at)>Math.min(5,span*10/bounds.width)) return
    selected = hit[0]
    inspect()
  }
  function peak() {
    const idx = indices[Number($('peakKey130').value)]
    return rows.filter(([t,v]) => t > anchor - Number($('span130').value) && valid(idx,v[idx]))
      .reduce((a,b) => !a || a[1][idx] <= b[1][idx] ? b : a, null)
  }

  let origin
  function open(event) {
    if (!s || dialog.open) return
    origin = event?.currentTarget || (compact ? $('miniInspect130') : $('clock'))
    const held = tab === 'overview' ? held84 : null
    capture(held ?? s.ts)
    $('related130').replaceChildren(document.createTextNode('Open current view'))
    for (const key of route[tab] || []) {
      const b = document.createElement('button')
      b.textContent = liveName(key)
      b.onclick = () => { origin=null; dialog.close(); go(key); $('nav'+key).focus({preventScroll:true}) }
      $('related130').append(b)
    }
    dialog.showModal()
    dialog.scrollTop = 0
  }
  fields.forEach((name,i) => $('peakKey130').add(new Option(name,String(i))))
  $('peak130').onclick = () => { const hit=peak(); if (hit) { selected=hit[0]; inspect() } }
  $('span130').onchange = () => { selected=anchor; draw() }
  $('peakKey130').onchange = draw
  $('current130').onclick = () => capture(s.ts)
  $('miniInspect130').onclick = $('inspect130').onclick = $('clock').onclick = open
  $('openSample130').onclick = () => { $('whatChanged111').close(); open() }
  dialog.addEventListener('close', () => {
    if (!dialog.open) origin?.focus({preventScroll:true})
  })
  $('close130').onclick = () => dialog.close()
  return {observe}
})()
