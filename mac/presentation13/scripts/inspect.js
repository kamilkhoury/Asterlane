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

  function series(data, idx, start, width) {
    const points = data.filter(([,v]) => Number.isFinite(v[idx]))
    if (!points.length) return {count:0, path:'', text:'Unknown'}
    const values = points.map(([,v]) => v[idx])
    const hi = [0,1,4].includes(idx) ? 100 : Math.max(...values,1)
    let last, path = '', broken = false
    for (const [time, row] of data) {
      if (!Number.isFinite(row[idx])) { last = null; broken = true; continue }
      const gap = last != null && traceGap85(last,time)
      broken ||= gap
      const x = (time-start)*180/width, y = 32 - row[idx]*30/hi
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
      line('Current eligibility ranking',q.order.join(' → ') || 'Held') +
      line('Over 15 min since service or arrival',q.waiting) +
      line('Repeated source and destination pairs',q.duplicates) +
      '<p>One scheduling decision per work unit. Start times depend on competing work.</p>'
    return leader + w.summary.map(([name,n]) => line(name,n ?? 'Unknown')).join('') +
      section('Admission and priority',line('Scheduler',w.reason || 'Unknown') + queue) +
      section('Collector budget',line('App and sampled workers · host CPU',
        Number.isFinite(w.cpu) ? num(w.cpu,2,'%') : 'Unknown') + healthView(w.health))
  }

  function draw() {
    const span = Number($('span130').value)
    const windowAt = t => rows.filter(([x]) => x > t-span && x <= t)
    const now = windowAt(selected), prior = windowAt(selected-span)
    const exact = now.at(-1)?.[0] === selected ? now.at(-1)[1] : []
    const cards = fields.map((label,i) => {
      const idx=indices[i], a=series(now,idx,selected-span,span), b=series(prior,idx,selected-span*2,span)
      const chart = a.path ? '<svg aria-hidden="true" viewBox="0 0 180 34" preserveAspectRatio="none">' +
        '<path stroke="currentColor" stroke-width="1.6" stroke-linecap="round" fill="none" d="' +
        a.path + '"/></svg>' : '<p>No measurements</p>'
      return '<article>' + label + '<strong>' + value(i,exact[idx]) + '</strong>' + chart +
        '<small>Mean ' + value(i,a.mean) + ' · ' + a.count + (a.partial?' partial':' samples') +
        '<br>Prior ' + value(i,b.mean) + ' · ' + b.count + (b.partial?' partial':' samples') + '</small></article>'
    })
    $('when130').textContent = 'Frozen · ' + clock(selected)
    $('peak130').title = 'Window ending ' + clock(anchor)
    $('result130').innerHTML = '<p>Retained samples only · sample means for consecutive windows. ' +
      'Each trace has its own scale. Missing measurements stay blank.</p><div class="grid130">' +
      cards.join('') + '</div>' + section('Highest observed CPU process',context(evidence.get(selected)))
    $('peak130').disabled = !peak()
  }

  function peak() {
    const idx = indices[Number($('peakKey130').value)]
    return rows.filter(([t,v]) => t > anchor - Number($('span130').value) && Number.isFinite(v[idx]))
      .reduce((a,b) => !a || a[1][idx] <= b[1][idx] ? b : a, null)
  }

  function open() {
    if (!s || dialog.open) return
    const held = tab === 'overview' ? held84 : null
    capture(held ?? s.ts)
    $('related130').replaceChildren(document.createTextNode('Open current view'))
    for (const key of route[tab] || []) {
      const b = document.createElement('button')
      b.textContent = liveName(key)
      b.onclick = () => { dialog.close(); go(key); $('nav'+key).focus({preventScroll:true}) }
      $('related130').append(b)
    }
    dialog.showModal()
    dialog.scrollTop = 0
  }
  fields.forEach((name,i) => $('peakKey130').add(new Option(name,String(i))))
  $('peak130').onclick = () => { const hit=peak(); if (hit) { selected=hit[0]; draw() } }
  $('span130').onchange = () => { selected=anchor; draw() }
  $('peakKey130').onchange = draw
  $('current130').onclick = () => capture(s.ts)
  $('miniInspect130').onclick = $('inspect130').onclick = $('clock').onclick = open
  $('openSample130').onclick = () => { $('whatChanged111').close(); open() }
  $('close130').onclick = () => dialog.close()
  return {observe}
})()
