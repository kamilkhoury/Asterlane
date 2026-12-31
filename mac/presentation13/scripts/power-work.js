// Keep process identities in this view only. Store energy totals only for surviving identities.
const powerWork143 = (() => {
  const history = [], labels = ['Estimated W', 'GPU ms/s', 'CPU %', 'Session Wh']
  let live, pinned, selected = 0, serial = 0, pending, expires
  const now = () => Date.now() / 1000
  const stamp = t => new Date(t * 1000).toLocaleTimeString()
  const valid = n => Number.isFinite(n) && n >= 0
  const value = (v,i) => !valid(v) ? 'N/A' : i === 3 ? energyText(v) :
    v.toFixed(i ? 1 : 2) + [' W',' ms/s','%'][i]
  function energyText(wh) {
    if (!valid(wh)) return 'Unavailable'
    if (wh > 0 && wh < .0001) return '<0.1 mWh'
    return wh > 0 && wh < .1 ? (wh * 1000).toFixed(1)+' mWh' : wh.toFixed(2)+' Wh'
  }
  function elapsed(seconds) {
    if (seconds < 60) return seconds.toFixed(1)+' s'
    return seconds < 3600 ? (seconds/60).toFixed(1)+' min' : (seconds/3600).toFixed(2)+' h'
  }
  function energyMarkup(frame) {
    if (!frame || frame.portable) return ''
    const meta = frame.history130, e = meta?.energy
    const span = {'1h':3600, '24h':86400, '7d':604800}[frame.range]
    if (!span || meta?.status !== 'ready' || meta.asOf - meta.start !== span) return ''
    const head = '<div class="energy148" role="group" aria-label="Host energy history"><h3>Energy · '+esc(frame.range)+'</h3>'
    if (!e || !e.covered || !e.intervals || ![e.covered,e.missing,e.intervals,e.mixed,e.demandWh,e.inputWh,
        e.drawWh,e.chargeWh,e.meanW].every(valid) || e.covered+e.missing !== span)
      return head + '<small>No complete power intervals in this range. Earlier snapshots alone cannot establish energy.</small></div>'
    const percent = 100*e.covered/span
    const cells = [['System demand',energyText(e.demandWh)],['Adapter input',energyText(e.inputWh)],
                   ['Battery supplied',energyText(e.drawWh)],['Battery gained',energyText(e.chargeWh)]]
    return head + '<div class="energy148grid">'+cells.map(([name,text])=>
      '<div><small>'+name+'</small><b>'+esc(text)+'</b></div>').join('')+'</div>'+
      '<div aria-hidden="true" class="energy148bar"><i style="width:'+percent+'%"></i></div>'+
      '<small><b>'+elapsed(e.covered)+' observed</b> · '+elapsed(e.missing)+' uncovered · '+
      e.meanW.toFixed(1)+' W mean demand · Through '+esc(new Date(meta.asOf*1000).toLocaleString())+'</small>'+
      '<small>Estimated from '+e.intervals+' complete intervals. Battery figures use the net flow in each interval. '+
      (e.mixed ? e.mixed+' crossed a source change. ' : '')+'Missing time is excluded.</small></div>'
  }
  let costs = new Map()
  function collect(frame) {
    const ranks = labels.map(()=>[])
    const previous = costs, dt = frame.processInterval148
    costs = new Map()
    if (frame.processScanValid !== true) return ranks
    const integrate = valid(dt) && dt > 0 && dt < 20
    for (const r of frame.jobs || []) {
      const pid = r[1], birth = frame.control?.ids?.[pid]
      if (!Number.isSafeInteger(pid) || pid < 2 || costs.has(pid)) continue
      // Only count intervals actually received. A PID alone cannot establish continuity.
      let cost
      if (integrate && valid(r[13]) && r[13] <= 500 && typeof birth === 'string' &&
          /^[1-9]\d*$/.test(birth) && costs.size < 4096) {
        const old = previous.get(pid)
        cost = {birth, seconds:dt, joules:r[13]*dt}
        if (old?.birth === birth) {
          cost.seconds += old.seconds
          cost.joules += old.joules
        }
        costs.set(pid,cost)
      }
      const scores = [r[13], frame.gpuJobs?.scores?.[pid]?.[0], r[12], cost ? cost.joules/3600 : null]
      let row
      for (let i=0; i<labels.length; i++) {
        const list = ranks[i], n = scores[i]
        if (!valid(n) || n === 0 || (list.length === 5 && n <= list[4].scores[i])) continue
        row ??= {pid, name:r[10] || r[0], parent:r[2], birth, seconds:cost?.seconds,
          origin:originText112([r],frame), scores}
        const pos = list.findIndex(item => item.scores[i] < n)
        list.splice(pos < 0 ? list.length : pos,0,row)
        if (list.length > 5) list.pop()
      }
    }
    return ranks
  }
  function show() {
    open61(3)
    render()
    $('pw143rank').focus({preventScroll:true})
    $('powerWork143').scrollIntoView({block:'nearest'})
  }
  function updateTop() {
    const box = $('powerTop143')
    if (!box) return
    box.hidden = !live || compact
    if (box.hidden) return
    if (!box.firstChild) {
      box.innerHTML = '<button type="button"><b>Workload history ↗</b><span></span><span></span></button>'
      box.firstChild.onclick = show
    }
    const ranks = live && live13(live.ts,now()) ? live.ranks : []
    box.querySelectorAll('span').forEach((el,i) => {
      const row = ranks[i]?.[0]
      const text = (i ? 'GPU' : 'Est. power') + ' · ' + (row ?
        row.name + ' #' + row.pid + ' · ' + value(row.scores[i],i) : 'No active estimate')
      if (el.textContent !== text) el.textContent = el.title = text
    })
  }
  function observe(frame) {
    if (frame?.portable) { history.length = 0; pinned = null }
    if (!frame || frame.portable || frame.frozen || !live13(frame.ts,now())) {
      costs.clear()
      live = null
      updateTop()
      return
    }
    if (live?.ts !== frame.ts) {
      if (live && live.ts > frame.ts) costs.clear()
      const b = frame.power || {}, at = b.stamp
      live = {ts:frame.ts, ranks:collect(frame)}
      if (valid(b.load) && valid(at) && Math.abs(frame.ts-at) <= 6 &&
          b.intelligence?.state === 'fresh' && power143.read().direction !== 'unknown' &&
          (!history.length || at > history.at(-1).at)) {
        history.push({...live, at, demand:b.load, input:b.input, flow:b.net})
      }
      while (history.length > 320 || (history.length && frame.ts-history[0].at > 1800)) {
        if (history.shift() === pinned) pinned = null
      }
    }
    updateTop()
  }
  function mount(box) {
    box.innerHTML = `<div class="pw143head"><h3>Workloads at a glance</h3>
      <select id="pw143rank" aria-label="Rank by resource">${labels.map((l,i)=>'<option value="'+i+'">'+l+'</option>').join('')}</select>
      <button id="pw143peak">Peak demand</button><button id="pw143now">Live</button></div>
      <div id="pw143plot"></div><small id="powerProbe152"></small>
      <input type="range" min="0" id="pw143range" aria-label="Review recorded demand and workloads">
      <div id="pw143when"></div><div id="pw143rows"></div>
      <div id="pw143threads" role="status"></div>
      <small>Session history · up to 30 min · select a demand sample or use the slider. Process samples are within 6 s. Rankings show positive measurements only. CPU uses 100% per core. GPU time can overlap.</small>
      <small>Session Wh accumulates estimated energy for the same PID and start time across observed scan intervals. It resets on identity or measurement loss. Process estimates exclude some device costs and must not be added to system demand.</small>
      <div id="pw143budget"></div>`
    $('pw143rank').onchange = e => { selected = Number(e.target.value); render(true) }
    $('pw143range').oninput = e => pin(history[Number(e.target.value)])
    $('pw143now').onclick = () => pin(null)
    $('pw143peak').onclick = () => pin(history.reduce((a,b)=>a && a.demand>b.demand ? a : b,null))
    const graph = $('pw143plot')
    graph.onpointermove = e => { if (e.pointerType !== 'touch') probe(e,false) }
    graph.onpointerleave = graph.onpointercancel = clearProbe
    graph.onclick = e => probe(e,true)
    $('pw143range').onkeydown = e => {
      if (e.key === 'Escape') { e.stopPropagation(); pin(null) }
    }
    $('pw143rows').addEventListener('focusout', () => queueMicrotask(render))
    $('pw143rows').addEventListener('pointerout', e => {
      if (e.target.closest('button') && e.currentTarget.dataset.held) requestAnimationFrame(() => render())
    })
    $('pw143rows').onclick = e => {
      const button = e.target.closest('button')
      if (button) inspect(Number(button.dataset.pid),button.dataset.birth)
    }
  }
  function clearProbe() {
    $('powerProbe152').textContent = history.length ? 'Point to preview demand. Select a bar to hold its workloads.' : ''
    $('pw143plot').querySelector('.probe152')?.classList.remove('probe152')
  }
  function probe(e,hold) {
    const graph = $('pw143plot'), rect = graph.querySelector('svg')?.getBoundingClientRect()
    if (!rect?.width || !history.length) return
    const start = history[0].at, span = history.at(-1).at - start
    const f = ((e.clientX-rect.left)*800/rect.width - 4)/792
    const time = start + f*span
    // Bars are discrete observations. Restrict hit testing to the visible bar
    // and a small pointer tolerance. Empty space never picks a remote sample.
    const radius = e.pointerType === 'touch' ? 8 : 3
    const index = probeIndex152(history,time, (a,b) => b.at-a.at > 8,
      radius*span*800/(792*rect.width), h => h.at)
    const row = history[index]
    clearProbe()
    if (!row || Math.abs((span ? (row.at-start)/span : .5)-f)*rect.width*792/800 > radius) {
      $('powerProbe152').textContent = 'No demand sample here'
      return
    }
    if (hold) {
      pin(row)
      $('pw143range').focus({preventScroll:true})
      return
    }
    graph.querySelector('svg').children[index].classList.add('probe152')
    $('powerProbe152').textContent = 'Preview · '+stamp(row.at)+' · '+value(row.demand,0)
  }
  function pin(row) {
    pinned = row
    pending = null
    clearTimeout(expires)
    $('pw143threads').textContent = ''
    render(true)
  }
  function plot() {
    const slider = $('pw143range'), n = history.length, current = pinned || history[n-1]
    slider.max = Math.max(0,n-1)
    slider.disabled = !n
    slider.value = pinned ? history.indexOf(pinned) : Math.max(0,n-1)
    $('pw143peak').disabled = !n
    $('pw143now').setAttribute('aria-pressed',String(!pinned))
    slider.setAttribute('aria-valuetext',current ? stamp(current.at)+' · '+value(current.demand,0) : 'No samples')
    const graph = $('pw143plot')
    graph.hidden = !n
    clearProbe()
    if (!n) return
    const ceiling = Math.max(1,...history.map(h=>h.demand)), start = history[0].at
    const width = Math.max(1,history[n-1].at-start)
    graph.innerHTML = '<svg viewBox="0 0 800 54" preserveAspectRatio="none" aria-hidden="true">' +
      history.map(h=>{
        const x = n===1 ? 400 : 4+792*(h.at-start)/width
        return '<path class="'+(h===current?'point':'sample')+'" d="M'+x+' 52V'+(52-48*h.demand/ceiling)+'h.01'+'"><title>'+
          esc(stamp(h.at)+' · '+value(h.demand,0))+'</title></path>'
      }).join('')+'</svg>'
  }
  function updateText(el,text) {
    if (el.textContent !== text) el.textContent = text
  }
  function updateRows(rows,list) {
    if (!list.length) {
      if (!rows.querySelector(':scope > small')) {
        const empty = document.createElement('small')
        empty.textContent = 'No positive readings in this interval.'
        rows.replaceChildren(empty)
      }
      return
    }
    // Keep native accessibility targets intact when consumption or rank changes.
    const key = row => row.pid + '/' + (row.birth ?? '')
    const wanted = new Set(list.map(key))
    const existing = new Map()
    for (const item of Array.from(rows.children)) {
      if (wanted.has(item.dataset.identity)) existing.set(item.dataset.identity,item)
      else item.remove()
    }
    list.forEach((row,index) => {
      const identity = key(row)
      let item = existing.get(identity)
      if (!item) {
        item = document.createElement('div')
        item.className = 'pw143item'
        item.dataset.identity = identity
        item.innerHTML = '<div><b></b><small></small></div><div><b></b><small></small></div><small></small>'
      }
      const [task,metrics,action] = item.children
      updateText(task.firstElementChild,row.name+' · '+row.pid)
      updateText(task.lastElementChild,[row.parent ? 'Parent '+row.parent : '',row.origin].filter(Boolean).join(' · '))
      updateText(metrics.firstElementChild,value(row.scores[selected],selected))
      const other = labels.map((l,i)=>i===selected || i===3 ? '' : l.split(' ')[0]+' '+value(row.scores[i],i))
      if (row.seconds) other.push((selected===3 ? '' : energyText(row.scores[3])+' · ')+elapsed(row.seconds).replace(' ','\u00a0')+' sampled')
      updateText(metrics.lastElementChild,other.filter(Boolean).join(' · '))
      const canRead = !pinned && row.birth && /^\d+$/.test(row.birth) && window.webkit?.messageHandlers?.pulse
      if (canRead && action.tagName !== 'BUTTON') {
        const button = document.createElement('button')
        button.type = 'button'
        button.dataset.pid = row.pid
        button.dataset.birth = row.birth
        button.setAttribute('aria-label','Sample CPU threads for PID '+row.pid)
        button.textContent = 'CPU threads'
        action.replaceWith(button)
      } else if (!canRead) {
        if (action.tagName === 'BUTTON') action.replaceWith(document.createElement('small'))
        updateText(item.lastElementChild,pinned ? 'History' : 'No live access')
      }
      const before = rows.children[index] || null
      if (item !== before) {
        if (item.parentNode === rows && rows.moveBefore) rows.moveBefore(item,before)
        else rows.insertBefore(item,before)
      }
    })
  }
  function render(explicit = false) {
    const box = $('powerWork143')
    if (!box) return
    box.hidden = resource61 !== 3
    if (box.hidden) return
    if (!$('pw143rank')) mount(box)
    plot()
    updateLiveRegion($('pw143budget'), energyMarkup(s))
    const rows = $('pw143rows')
    // Only passive refreshes hold a target. Explicit history and ranking changes always win.
    if (!explicit && !pinned && (rows.matches(':active') || rows.contains(document.activeElement) ||
        rows.querySelector('button:hover'))) {
      if (!rows.dataset.held) {
        rows.dataset.held = '1'
        $('pw143when').textContent = $('pw143when').textContent.replace('Live processes', 'Held for inspection')
      }
      return
    }
    delete rows.dataset.held
    const active = live && live13(live.ts,now())
    const frame = pinned || (active ? live : null)
    const last = history.at(-1)
    $('pw143when').textContent = pinned ?
      'Held · '+stamp(pinned.at)+' · Demand '+value(pinned.demand,0)+' · Input '+value(pinned.input,0)+
      ' · Battery '+(Number.isFinite(pinned.flow) ? pinned.flow.toFixed(1)+' W' : 'N/A')+
      ' · Processes '+stamp(pinned.ts) :
      (active ? 'Live processes · '+stamp(live.ts) : 'Live process sample unavailable') +
      (last ? '   /   Latest matched demand '+value(last.demand,0)+' · '+stamp(last.at) : '   /   Waiting for fresh demand')
    updateRows(rows,frame?.ranks[selected] || [])
  }
  function inspect(pid,birth) {
    const message = $('pw143threads')
    if (pending) return
    if (pinned || !live || !live13(live.ts,now()) || s?.control?.ids?.[pid] !== birth ||
        !live.ranks[selected].some(r=>r.pid===pid && r.birth===birth)) {
      message.textContent = 'Process or sample changed. Refresh the live selection.'
      return
    }
    pending = {pid,birth,request:String(++serial)}
    message.textContent = 'Sampling CPU time · PID '+pid
    expires = setTimeout(()=>receive({request:pending?.request}),3500)
    send('powerThreads143',[pid,birth,pending.request].join('/'))
  }
  function receive(data) {
    if (!pending || pending.request !== data.request) return
    const {pid,birth} = pending
    pending = null
    clearTimeout(expires)
    const target = $('pw143threads')
    if (!target) return
    if (!data.rows || s?.control?.ids?.[pid] !== birth || pinned || resource61 !== 3) {
      target.textContent = 'No matching CPU sample for PID '+pid+'. The task may have changed, exited or be unavailable.'
      return
    }
    const rows = data.rows.split(',').map(pair=>{
      const [id,ns] = pair.split('/')
      return 'TID '+id+' · '+(Number(ns)/1e6).toFixed(1)+' ms'
    })
    target.textContent = 'PID '+pid+' · '+stamp(now())+' · '+data.paired+' paired threads over '+data.ms+
      ' ms · CPU time only   /   '+rows.join('   /   ')
  }
  return {observe,render,receive,energyMarkup}
})()
