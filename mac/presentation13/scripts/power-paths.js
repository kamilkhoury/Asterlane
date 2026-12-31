// A power offer, electricity at the battery controller and estimated chip use have separate clocks.
const powerPaths = (() => {
  const finite = Number.isFinite
  const list = v => Array.isArray(v) ? v.filter(x => x && typeof x === 'object') : []
  const live = (at, limit) => {
    const now = Math.max(s.ts, Date.now()/1000)
    return !s.frozen && !s.portable && live13(s.ts, now) && finite(at) && at > 0 && at <= now && now-at <= limit
  }
  const watts = v => finite(v) && v > 0 && v <= 500
  const rating = v => watts(v) ? Number(v.toFixed(2)) + ' W' : 'Unknown'
  const supply = () => s.power?.intelligence?.supply
  function current() {
    const x = supply()
    if (x?.state !== 'selected' || !live(x.at,12) || s.power?.ac === false) return null
    const chosen = list(x.ports).filter(p=>p.selected === true)
    return chosen.length===1 && chosen[0].name && watts(chosen[0].watts) ? chosen[0] : null
  }
  function device(key) {
    const d = s.power?.domains
    return d?.state === 'live' && d.source === 'IOReport' && live(d.at,10) &&
      d.reason?.[key] === 'estimated' && finite(d.seconds) && d.seconds>0 && d.seconds<=12 && watts(d[key])
      ? '≈ '+(d[key]<.005?'<0.01':d[key].toFixed(2))+' W' : null
  }
  const reasons = {missing:'No counter',stationary:'Counter unchanged',invalid:'Invalid interval',
    warming:'Measuring',unavailable:'Unavailable',unsupported:'Unsupported',stale:'Expired',disabled:'Off'}
  const headings = {gpu:'Graphics',cpu:'Processor',ane:'Neural Engine'}
  const chip = '<svg class="pi143-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m14 0h3M2 15h3m14 0h3"/></svg>'
  const plug = '<svg class="pi143-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M7 6h10a6 6 0 1 1 0 12H7A6 6 0 0 1 7 6zM7 12h10"/></svg>'
  function route(p,selected) {
    const profile = finite(p.volts) && finite(p.amps) ? p.volts+' V × '+p.amps+' A' : 'No profile'
    return '<div class="path148-port" data-selected="'+selected+'"><strong>'+plug+esc(p.name)+'</strong>'+
      '<span>'+esc(selected?'Selected':'Offered')+(p.display===true?' · display':'')+'</span>'+
      '<b>'+esc(rating(p.watts))+'</b><span>'+esc(profile)+'</span></div>'
  }
  function event(e) {
    const port = v => v ? String(v) : 'Unconfirmed'
    const step = (v,w) => port(v)+(watts(w)?' · '+rating(w):'')
    const title = {switch:'Switch',rating:'Rating change',lost:'Source uncertain',recovery:'Returned'}[e.kind]
    if (typeof title !== 'string' || !finite(e.at)) return ''
    const interval = e.kind==='recovery' && finite(e.seconds) && e.seconds>=0
      ? ' · ≈ '+e.seconds.toFixed(2)+' s away' : ''
    const label = step(e.from,e.before)+' → '+step(e.to,e.after)
    return '<li><time>'+esc(stamp(e.at))+'</time><strong>'+esc(title)+'</strong><span>'+esc(label+interval)+'</span></li>'
  }
  function ports(r) {
    const x = r.info.supply || {}, selected = current(), recent = live(x.at,12)
    const rows = recent ? list(x.ports).slice(0,8) : []
    const events = list(x.events).filter(e=>e.at<=Math.max(Date.now()/1000,s.ts)).slice(0,12)
    const switched = events.filter(e=>e.kind==='switch').length
    const mode = x.mode==='notifications' ? 'Port notifications' : 'Periodic checks'
    const headline = !recent ? 'Awaiting port data' : x.state==='conflict' ? 'Readings disagree' :
        selected ? selected.name+' selected' : r.b.ac===false ? 'On battery' : 'No confirmed source'
    return '<div class="path148-top"><h3>Power path</h3><strong>'+esc(headline)+'</strong></div>'+
      (rows.length ? '<div class="path148-grid">'+rows.map(p=>route(p,p===selected)).join('')+'</div>' : '')+
      '<small>'+esc(recent ? mode+' · '+stamp(x.at)+' · Ratings show available power. Actual input is measured separately.' :
        'No recent port reading. Open the counters below for adapter evidence.')+'</small>'+
      (events.length ? '<div class="path148-log"><strong>Recent supply changes</strong>'+
        '<ol>'+events.map(event).join('')+'</ol><small>Observed time away includes reselection. Brief switches may be missed.</small></div>' : '')+
      (switched>=2 && recent ? '<p class="path148-note">Repeated changes observed. When idle, compare one cable or supply at a time. A switch alone cannot identify a failed part.</p>':'')
  }
  let diagnostic = '', pending = false, deadline
  function receive(payload) {
    if (!pending) return
    clearTimeout(deadline)
    pending=false
    let d
    try { d=JSON.parse(payload?.reading || 'null') } catch {}
    const values = Object.keys(headings).filter(k=>watts(d?.[k]) && d.reason?.[k]==='estimated')
    diagnostic = payload?.state==='cancelled' ? 'Check canceled. No reading saved.' :
      d?.state==='live' && d.source==='powermetrics' && finite(d.at) && finite(d.seconds) && values.length ?
        'Apple sample · '+stamp(d.at)+' · '+d.seconds.toFixed(2)+' s · '+values.map(k=>headings[k]+' ≈ '+d[k].toFixed(2)+' W').join(' · ')+'. Historical estimate only.' :
        'No verified Apple reading. Check authorization and hardware support. Automatic monitoring continues.'
    update()
  }
  function update() {
    for (const box of document.querySelectorAll('.path148-check')) {
      box.querySelector('output').textContent=diagnostic
      box.querySelector('button').setAttribute('aria-disabled',String(pending))
    }
  }
  function run() {
    if(pending || s.frozen || compact || s.portable) return
    pending=true
    diagnostic='Waiting for approval and a two-second sample…'
    update()
    deadline=setTimeout(()=>receive({}),135000)
    send('powerDiagnostic')
  }
  function components() {
    const d=s.power?.domains || {}, recent=live(d.at,10)
    const period=recent && finite(d.seconds) ? ' · '+d.seconds.toFixed(2)+' s ending '+stamp(d.at) : ''
    const tiles=Object.entries(headings).map(([k,label])=>{
      const estimate=device(k)
      const state = !recent ? d.state==='warming' ? 'Measuring' : 'Unavailable' :
        reasons[d.reason?.[k]] || reasons[d.state] || 'Unavailable'
      return '<div class="path148-domain"><strong>'+chip+label+'</strong><b>'+esc(estimate || state)+'</b></div>'
    }).join('')
    return '<div class="path148-top"><h3>Component estimates</h3><span>'+esc('Energy counters'+period)+'</span></div>'+
      '<div class="path148-grid">'+tiles+'</div><small>Interval estimates can overlap. An unchanged counter does not establish zero use.</small>'+
      (!s.portable && !s.frozen && !compact ? '<div class="path148-check"><button type="button" aria-disabled="'+pending+
      '" onclick="powerPaths.run()">Check with Apple powermetrics</button><small>Optional · 2 seconds · Requires local administrator approval</small>'+
      '<output role="status">'+esc(diagnostic)+'</output></div>' : '')
  }
  return {current,device,run,receive,panel:r=>s.portable ? '' : '<div class="path148">'+ports(r)+components()+'</div>'}
})()
