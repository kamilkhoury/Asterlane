// Source time is independent of interface refresh and adapter negotiation.
const power143 = (() => {
  const finite = Number.isFinite
  const valid = n => finite(n) && n >= 0
  const rows = values => Array.isArray(values) ? values.filter(x => x && typeof x === 'object') : []
  const rated = n => valid(n) && n > 0 ? Number(n.toFixed(1)) + ' W' : 'Unknown'
  const ink = {
    input:'M8 2v5m8-5v5M5 7h14v3a7 7 0 0 1-14 0Zm7 10v5',
    load:'M3 4h18v13H3zM8 21h8m-4-4v4M6 11h3l2-4 2 7 2-4h3',
    net:'M2 6h17v12H2zm20 4v4M6 10v4m4-4v4m4-4v4',
    port:'M7 7h10a5 5 0 0 1 0 10H7A5 5 0 0 1 7 7Zm0 5h10',
  }
  const icon = key => '<svg viewBox="0 0 24 24" class="pi143-icon" aria-hidden="true"><path d="' + ink[key] + '"/></svg>'
  // A low battery can be charging. Evaluate reserve and signed flow separately.
  function signals(b, status, archived = false) {
    const neutral = {level:'neutral',input:'neutral',load:'neutral',net:'neutral'}
    if (status) return neutral
    const {low,urgent} = s.diagnosis?.limits || {}
    const configured = valid(urgent) && urgent < low && valid(low) && low <= 100
    const level = b.level <= (configured ? urgent : 10) ? 'bad' :
      b.level <= (configured ? low : 20) ? 'caution' : 'good'
    const net = b.net < 0 ? 'bad' : b.net > 0 ? 'good' : 'neutral'
    if (b.ac !== true) return {...neutral,level,net}
    const offer = archived ? null : powerPaths.current()?.watts
    const rating = valid(b.rated) && b.rated > 0 && b.rated <= 500 &&
      (!offer || Math.abs(offer - b.rated) <= 1) ? b.rated : null
    const input = b.net < 0 ? (b.input > 0 ? 'caution' : 'bad') : b.input > 0 ? 'good' : 'neutral'
    const load = rating && b.load > rating ? 'bad' :
      b.net < 0 || (rating && b.load >= .9 * rating) ? 'caution' : input
    return {level,input,load,net}
  }
  const metricKeys = ['input','load','net']
  function attrs(r,key) {
    return ' data-signal="'+key+'" data-tone="'+r.tones[key]+'"'
  }
  function metric(r,key,value) {
    return '<b'+attrs(r,key)+'>'+esc(value)+'</b>'
  }
  function flowCue(r) {
    const tone = r.tones.net
    const color = {good:'--action',bad:'--danger109',neutral:'--secondary'}[tone]
    return {state:tone==='bad' ? 'high' : tone==='good' ? 'normal' : 'unknown',
      tone:'var('+color+')',label:r.label}
  }
  function policy(plan) {
    if (!plan) return 'Policy unavailable'
    const why = String(plan.why || '').replace(/^Stage [0-9]+(?: retained)? · /,'')
    return ['Stage '+plan.stage,why].filter(Boolean).join(' · ')
  }
  function strip() {
    const r = read(), {b,status,when,held} = r
    const text = v => '<span>'+esc(v)+'</span>'
    if (status) return text(when ? when+' · '+status : status)+text(when ? r.values : r.summary)
    const plan = s.chargePlan
    const source = b.ac === true ? 'AC' : b.ac === false ? 'Battery' : 'Source unknown'
    const state = {in:'Charging',out:'Discharging',balanced:'Balanced'}[r.direction]
    const delta = b.change5
    const history = finite(delta) && Math.abs(delta) <= 100 ?
      text('5 min · '+(delta>0?'+':'')+delta+(Math.abs(delta)===1?' pt':' pts')) : ''
    return metric(r,'level',pc(b.level)) + text(source) + metric(r,'net',state+' '+r.signed) +
      metric(r,'input','Input '+r.input) + metric(r,'load','Demand '+r.load) +
      (held ? text(r.age) : '') + history +
      text(b.condition || b.maximum ? ['Health',b.condition,b.maximum].filter(Boolean).join(' ') : 'Health unknown') +
      text(plan?.stage ? 'Protection '+plan.stage+(finite(plan.target)?' · '+plan.target+'% goal':'') : 'Power ↗')
  }

  function read() {
    const b = s.power, info = b.intelligence || {}
    const now = Math.max(s.ts,Date.now()/1000)
    const recent = (t,limit) => finite(t) && t > 0 && t <= now && now-t <= limit && live13(s.ts,now)
    const changed = t => finite(t) && t > 0 && t >= b.stamp && t <= now
    const switched = changed(info.sourceChangedAt) || rows(info.events).some(e =>
      ['rating','source','attached','detached'].includes(e.kind) && changed(e.at))
    const partial = !valid(b.input) || b.input > 500 || !valid(b.load) || b.load > 500 ||
      !finite(b.net) || Math.abs(b.net) > 500 || info.diagnosis?.includes?.('unknown')
    const codes = new Set(Array.isArray(info.diagnosis) ? info.diagnosis : [])
    const conflict = batteryFlow109(b).conflict || codes.has('mismatch') ||
      (!partial && Math.abs(b.input-b.load-b.net) > Math.max(2,b.load*.05))
    const status = powerStatus() || (b.stamp > now ? 'Clock mismatch' : info.state === 'unknown' ? 'Unavailable'
      : info.state === 'stale' || !recent(b.stamp,90) ? 'Stale'
      : switched ? 'Source changed' : partial ? 'Incomplete' : conflict ? 'Conflicting readings' : '')
    const held = !status && (info.state === 'held' || now-b.stamp > 10)
    // Historical values are presentation only. Keep live values, arrows and advice gated.
    const usable = v => v && finite(v.stamp) && v.stamp > 0 && v.stamp <= Math.min(s.ts,now) &&
      now-v.stamp <= 180 && valid(v.input) && v.input <= 500 && valid(v.load) && v.load <= 500 &&
      finite(v.net) && Math.abs(v.net) <= 500 && Math.abs(v.input-v.load-v.net) <= Math.max(2,v.load*.05)
    const prior = status && status !== 'Clock mismatch' && !s.portable && !s.frozen
      ? (usable(b) ? b : usable(info.lastSample) ? info.lastSample : null) : null
    const when = prior ? 'Last sample · ' + stamp(prior.stamp) : ''
    const age = prior ? when + ' · ' + status : status || (held ? 'Held' : 'Sample') + ' · ' + ago(b.stamp)
    const flow = batteryFlow109(status ? {} : b)
    const a = info.average
    const average = !status && !conflict && a && recent(a.at,90) && valid(a.input) && valid(a.load) && finite(a.net) &&
      Number.isInteger(a.count) && a.count > 0 && finite(a.seconds) && a.seconds > 0 ? a : null
    const minutes = average && !average.mixed && average.net < 0 && !status && !conflict && flow.out &&
      valid(info.minutes) && b.level > 5 ? Math.floor(info.minutes) : null
    const reserve = minutes == null ? '' : (minutes < 1 ? '<1 min' :
      (minutes >= 60 ? Math.floor(minutes/60) + ' h ' : '') + (minutes%60) + ' min') + ' to 5%'
    const direction = status || conflict || !finite(b.net) ? 'unknown'
      : b.net < 0 ? 'out' : b.net > 0 ? 'in' : 'balanced'
    const label = status || flow.label
    const input = !status && valid(b.input) ? w(b.input) : 'N/A'
    const load = !status && valid(b.load) ? w(b.load) : 'N/A'
    const signed = conflict || status ? 'N/A' : flow.signed
    const display = prior ? {input:w(prior.input),load:w(prior.load),signed:batteryFlow109(prior).signed}
      : {input,load,signed}
    const values = 'Input ' + display.input + ' · Demand ' + display.load + ' · Flow ' + display.signed
    const summary = when ? when + ' · ' + values : powerLast()
    return {b,info,status,held,tones:signals(b,status),age,flow,codes,average,reserve,direction,label,input,load,signed,display,when,summary,values,
      portsFresh:recent(info.portAt,45)}
  }

  // Arrows show direction, never an inferred percentage of charger capacity.
  function diagram(r) {
    const {b,status,age,average,reserve,direction,when} = r
    const {input,load,signed} = r.display
    const ac = !status && b.ac === true ? 'AC input' : 'Input'
    const source = r.archived ? 'Recorded' : b.ac === true && direction === 'out' ? (b.input ? 'Partial supply' : 'No input') : powerPaths.current()?.name || (b.ac === false ? 'On battery' : valid(b.rated) && b.rated > 0 ? rated(b.rated) + ' rated' : 'From adapter')
    const battery = {in:'Gaining charge',out:'Supplying Mac',balanced:'Balanced',unknown:'Unconfirmed'}[direction]
    const cell = (key,title,value,sub) => '<span class="pi143-node"><span>' + icon(key) + esc(title) +
      '</span>' + metric(r,key,value) + '<span>' + esc(sub) + '</span></span>'
    const arrow = dir => '<span aria-hidden="true" class="pi143-arrow" data-dir="' + dir + '"></span>'
    const alert = r.codes.has('reconnections') || r.codes.has('source_changes')
    const summary = r.archived && status ? 'No usable reading' : status ? when || 'Awaiting sample' : alert ? 'Check connection' : reserve ? '≈ ' + reserve :
      average && !average.mixed ? 'Avg in ' + w(average.input) : r.label
    const note = status || age
    const limit = !status && b.ac === true && valid(b.rated) && b.rated <= 500 ? rated(b.rated) : 'Unknown'
    const label = [when || age, 'Adapter rating ' + limit, ac + ' ' + input, 'System demand ' + load,'Battery flow ' + signed,
      status && !when ? '' : r.label, when || summary === r.label ? '' : summary,'Inspect power sources and battery history'].filter(Boolean).join('. ')
    const html = '<span class="pi143-flow" data-state="' + direction + '">' +
      '<span class="limit150"><span>'+icon('port')+'Adapter rating</span><b>'+esc(limit)+'</b>' +
      '<span>'+esc(limit==='Unknown' ? 'Unconfirmed' : r.archived ? 'Recorded' : 'Reported limit')+'</span></span>' +
      cell('input',ac,input,when ? 'Last sample' : status ? 'Unconfirmed' : source) +
      arrow(direction !== 'unknown' && b.ac === true && b.input > 0 && valid(b.input) && valid(b.load) ? 'in' : 'unknown') +
      cell('load','Demand',load,when ? 'Last sample' : r.tones.load === 'bad' ? 'Over rating' :
        r.tones.load === 'caution' ? (direction === 'out' ? 'Battery assist' : 'Near rating') : 'System total') +
      arrow(!status && valid(b.load) ? direction : 'unknown') +
      cell('net','Battery flow',signed,when ? 'Last sample' : battery) +
      '<span class="pi143-meta"><span>' + esc(note) + '</span><strong>' + esc(summary) + '</strong>' +
      '<span>Power details ↗</span></span></span>'
    return {label,html}
  }

  // Do not project today's adapter, process or threshold onto a historical reading.
  function recorded(t) {
    const b = buffer.get(t) || {}
    const validRow = [b.input,b.load].every(n=>valid(n) && n<=500) &&
      finite(b.net) && Math.abs(b.net)<=500
    const invalidStamp = b.powerStamp!=null && (!finite(b.powerStamp) ||
      b.powerStamp > t || t-b.powerStamp > 10)
    const status = b.powerState || (invalidStamp ? 'Source delayed' : !validRow ? 'No paired watts' :
      Math.abs(b.input-b.load-b.net)>Math.max(2,b.load*.05) ? 'Conflicting readings' : '')
    const direction = status ? 'unknown' : b.net<0 ? 'out' : b.net>0 ? 'in' : 'balanced'
    const age = t < 0 ? 'No sample' : 'History · '+stamp(t)
    const display = status ? {input:'N/A',load:'N/A',signed:'N/A'} :
      {input:w(b.input),load:w(b.load),signed:(b.net>0?'+':'')+w(b.net)}
    return {b,archived:true,age,status,direction,display,tones:signals(b,status,true),
      codes:new Set(),label:status || 'Recorded values'}
  }

  // Compare simultaneous readings only. A rating is never a measured supply.
  function circuit({direction,display,status,b,held,archived}) {
    const charging = direction==='in'
    const total = charging ? b.input : b.load
    const first = charging ? b.load : b.input
    const second = Math.abs(b.net)
    const labels = charging ? ['System','Charging','Adapter input'] : ['Adapter','Battery','System demand']
    const values = charging ? [display.load,display.signed,display.input] : [display.input,display.signed,display.load]
    const summary = labels.map((label,i)=>label+' '+values[i]).join(' · ')
    if (status || !(total>0) || first>total || second>total || Math.abs(first+second-total)>.16)
      return '<div class="unpaired152">'+esc(status || 'No matched power split')+'<small>'+esc(summary)+'</small></div>'
    const share = second / total
    const pct = share===0 ? '0%' : share===1 ? '100%' : share<.01 ? '<1%' : share>.99 ? '>99%' : Math.round(100*share)+'%'
    const note = pct + (charging ? ' of input charging the battery' : ' of demand from battery')
    const accent = charging ? 'var(--action)' : 'var(--danger109)'
    const upper = charging ? 'var(--trace)' : 'var(--action)'
    const ribbon = (y,h,offset,color) => {
      if (!h) return ''
      const d = 'M100 '+y+' C150 '+y+' 135 '+offset+' 184 '+offset
      return '<path d="'+d+'" stroke="'+color+'" stroke-width="'+h+'" opacity=".24"/>' +
        '<path d="'+d+'" stroke="'+color+'" stroke-width="1.6"/>' +
        '<path d="M'+(charging ? '119 '+(y-5)+'l-6 5 6 5' : '110 '+(y-5)+'l6 5-6 5')+'" stroke="'+color+'" stroke-width="2"/>'
    }
    const node = (x,y,i,color) => '<text x="'+x+'" y="'+y+'">'+labels[i]+'</text>' +
      '<text x="'+x+'" y="'+(y+21)+'" font-size="16" font-weight="650" fill="'+color+'">'+esc(values[i])+'</text>'
    const h = share*42
    return '<button class="split152" onclick="open61(3)" aria-label="'+esc(summary+' · '+note+' · Inspect power')+'">' +
      '<svg viewBox="0 0 302 128" aria-hidden="true" font-size="12" fill="var(--secondary)">' +
      '<g fill="none">'+ribbon(31,42-h,64-h/2,upper)+ribbon(97,h,85-h/2,accent)+'</g>' +
      '<path d="M184 43v'+(42-h)+'" stroke="'+upper+'" stroke-width="5"/>' +
      '<path d="M184 85v-'+h+'" stroke="'+accent+'" stroke-width="5"/>' +
      node(0,25,0,upper)+node(0,91,1,h ? accent : 'var(--secondary)')+node(198,58,2,'var(--text)')+'</svg>' +
      '<span>'+esc(note)+(held || archived ? '' : ' ↗')+'</span></button>'
  }
  function eventLink() {
    const link = $('change150')
    const recent = rows(s.power.intelligence?.events).filter(e=>e.kind==='rating' && finite(e.at) &&
      valid(e.before) && valid(e.after) && e.before>0 && e.after>0 && e.before!==e.after &&
      e.at>=frames83[0]?.[0] && e.at<=frames83.at(-1)?.[0] && !inGap83(e.at))
      .reduce((newest, event) => !newest || event.at > newest.at ? event : newest, null)
    link.hidden = !recent
    if (!recent) return
    const label = 'Inspect '+rated(recent.before)+' → '+rated(recent.after)+' · '+stamp(recent.at)
    if (link.textContent!==label) link.textContent = label
    link.onclick = () => hold84(recent.at)
  }
  let at = null, lastKey
  function overview(selected = at) {
    at = selected
    const r = at==null ? read() : recorded(at)
    const key = [s.ts,at,r.status,r.age,r.direction,r.display.input,r.display.load,r.display.signed,r.b.rated,r.reserve,r.tones.input,r.tones.load].join('/')
    if (key===lastKey) return
    lastKey = key
    const el = $('balance109'), {label,html} = diagram(r)
    $('source150').textContent = r.archived ? r.age : r.when || r.age
    const svg = circuit(r)
    if ($('circuit150').dataset.render!==svg) {
      const host = $('circuit150')
      const template = document.createElement('template')
      template.innerHTML = svg
      const next = template.content.firstElementChild
      const button = host.querySelector('button')
      if (button && next.matches('button')) {
        button.setAttribute('aria-label',next.getAttribute('aria-label'))
        button.replaceChildren(...next.childNodes)
      } else host.replaceChildren(next)
      host.dataset.render = svg
    }
    eventLink()
    if (el.getAttribute('aria-label') !== label) el.setAttribute('aria-label',label)
    el.dataset.flow = r.direction === 'out' ? 'out' : r.direction === 'unknown' ? 'unknown' : 'known'
    if (el.dataset.render !== html) updateLiveRegion(el,html)
  }

  function diagnosis(r) {
    const {codes,status,reserve,direction} = r
    if (status) return (r.when ? 'These watts describe the last complete sample. ' : '') +
      (status === 'Source changed' ? 'The adapter changed. ' :
        status === 'Conflicting readings' ? 'The sensors disagree. ' : '') +
      'Waiting for a current reading before showing flow direction and runtime.'
    const notes = []
    if (codes.has('reconnections') || codes.has('source_changes'))
      notes.push('Power connection changed. When idle, test the charging cable and adapter separately.')
    if (codes.has('above_capacity'))
      notes.push('Demand exceeded the selected rating. Use a higher rated compatible supply or defer optional work.')
    else if (codes.has('deficit'))
      notes.push('Battery is supplementing the adapter. Check the power source before starting more work.')
    else if (codes.has('unplugged'))
      notes.push('On battery. Connect power for long jobs.')
    if (!notes.length) notes.push(r.label + '.')
    if (reserve) notes.push('About ' + reserve + ' if this deficit holds.')
    else if (direction === 'out') notes.push('No stable estimate to 5% yet.')
    return notes.join(' ')
  }

  function connections(r) {
    const {info,portsFresh} = r
    const port = p => {
      const type = p.active === false ? 'Inactive' : p.active !== true ? 'Unknown' :
        p.display === true ? 'Active · display' : 'Active'
      const n = Number.isInteger(p.connections) && p.connections >= 0 ? p.connections : null
      return '<div>' + icon('port') + '<strong>' + esc(p.name) + '</strong><span>' + type +
        '</span><span>' + (n == null ? 'No count' : n + (n === 1 ? ' connection' : ' connections')) + '</span></div>'
    }
    const adapters = rows(info.adapters).slice(0,8).map(a => {
      const profile = valid(a.volts) && valid(a.amps) ? a.volts + ' V × ' + a.amps + ' A' : ''
      return '<div>' + icon('input') + '<strong>' + esc(rated(a.watts)) + '</strong><span>' +
        (a.selected === true ? 'Selected' : 'Offered') + '</span><span>' + esc(profile) + '</span></div>'
    })
    const ports = portsFresh ? rows(info.ports).slice(0,12).map(port) : []
    return '<div class="pi143-sources"><div><strong>Power profiles</strong>' +
      (!r.status && adapters.length ? adapters.join('') : '<p>No current profile</p>') +
      '<small>Only one supply is selected. Ratings do not add up.</small></div>' +
      '<div><strong>Ports · ' + (portsFresh ? esc(ago(info.portAt)) : 'Awaiting data') + '</strong>' +
      (ports.length ? ports.join('') : '<p>No recent port observations</p>') +
      '<small>Connections since counter reset. A port count alone cannot identify the active charger.</small></div></div>'
  }

  function events(info) {
    const list = rows(info.events).filter(e => finite(e.at) && e.at > 0 && e.at <= s.ts).slice(0,4).map(e => {
      const label = e.kind === 'source' ? 'Selected profile changed · ' + rated(e.after) :
        e.kind === 'rating' ? rated(e.before) + ' → ' + rated(e.after) :
        e.kind === 'reconnect' ? String(e.port || 'Port') + ' · reconnect count increased' +
          (Number.isInteger(e.count) && e.count > 1 ? ' ×' + e.count : '') :
        e.kind === 'attached' ? 'Power connected' : e.kind === 'detached' ? 'Power disconnected' : ''
      return label ? '<li><time>' + esc(stamp(e.at)) + '</time> ' + esc(label) + '</li>' : ''
    }).join('')
    return list ? '<strong>Recent observed changes</strong><ul>' + list + '</ul>' :
      '<small>No recent changes recorded. Brief transitions between samples can be missed.</small>'
  }

  function detail() {
    const r = read(), a = r.average
    const amounts = (title, values, role = 'cell', snapshot = false) => '<div role="row"><strong role="rowheader">' + esc(title) + '</strong>' +
      values.map((v,i) => '<span role="' + role + '"' + (snapshot ? attrs(r,metricKeys[i]) : '') + '>' + esc(v) + '</span>').join('') + '</div>'
    return '<div class="pi143-details"><div class="pi143-title"><h2>Power intelligence</h2><small>' +
      esc(r.age) + '</small></div><div class="pi143-comparison" role="table" aria-label="Snapshot and interval power in watts">' +
      amounts('Power', ['Input','Demand','Battery flow'],'columnheader') +
      amounts(r.when ? 'Last sample' : 'Snapshot', [r.display.input,r.display.load,r.display.signed],'cell',true) +
      (a ? amounts((a.mixed ? 'Mixed · ' : 'Avg · ') + Math.round(a.seconds) + ' s',[w(a.input),w(a.load),(a.net > 0 ? '+' : '') + w(a.net)]) : '') +
      '</div><small>' + (a ? esc((a.mixed ? 'Historical interval spanning a source change. ' : '') + a.count + (a.count === 1 ? ' sample ending ' : ' samples ending ') + stamp(a.at)) + '. Average flow is input minus demand.' :
        'Waiting for paired energy counters.') + ' Held means the source has not refreshed.</small>' +
      '<p>Input comes from the adapter. Demand is the whole Mac. Positive flow charges the battery. Negative flow powers the Mac.</p>' +
      '<p class="pi143-advice" data-state="' + r.direction + '">' + esc(diagnosis(r)) + '</p>' +
      powerPaths.panel(r) + powerSignals(r) + '<details class="sourceRaw148"><summary>Port counters and adapter observations</summary>' + connections(r) + events(r.info) + '</details>' + '</div>'
  }
  return {read,overview,detail,diagnosis,strip,policy,attrs,metric,metricKeys,flowCue}
})()
