// Keep the sensor clock separate from the faster workload samples.
// Unsupported probes never become a zero or inherit another probe's timestamp.
const thermal142 = (() => {
  const plots = $('plots142'), period = $('period142')
  const names = {cpu: 'CPU', gpu: 'GPU', board: 'Board', thermistor: 'SMC TB', other: 'Auxiliary', battery: 'Battery'}
  const fan = key => key.startsWith('fan')
  const label = key => fan(key) ? 'Fan ' + (+key.slice(3) + 1) : names[key]
  const fmt = (key, v) => fan(key) ? v + ' rpm' : deg81(v)
  const lifetime = key => key === 'battery' ? 100 : 20
  const at = (row, key) => key === 'battery' ? row?.batteryTs : row?.ts
  const valid = (v, rotation) => rotation
    ? Number.isInteger(v) && v >= 0 && v <= 30000
    : Number.isFinite(v) && v >= -30 && v <= 135
  function reading(row, key, now) {
    const time = at(row, key)
    if (!Number.isInteger(time) || time <= 0 || time > now || now - time > lifetime(key)) return null
    const v = fan(key) ? row?.fans?.[+key.slice(3)] : row?.[key]
    return valid(v, fan(key)) ? v : null
  }
  function fresh(time, limit) {
    return current85() && Number.isFinite(time) && time > 0 && time <= s.ts &&
      Math.max(s.ts, Date.now()/1000) - time <= limit
  }
  function current(key) {
    return fresh(at(s.thermal142,key),lifetime(key)) ? reading(s.thermal142,key,s.ts) : null
  }
  function timings() {
    return [fresh(s.thermal142?.ts,20),fresh(s.thermal142?.batteryTs,100)].join()
  }
  function summary() {
    const keys = ['cpu','gpu','board','thermistor','other','battery']
    return keys.filter(k => current(k) != null).map(k => label(k) + ' ' + deg81(current(k))).join(' · ') ||
      'No current temperature'
  }
  function compactSummary() {
    const fans = [0,1,2,3].map(i => current('fan'+i)).filter(Number.isFinite)
    const cpu = current('cpu'), gpu = current('gpu')
    freshness = timings()
    return [
      cpu == null ? null : 'CPU ' + Math.round(cpu) + '°',
      gpu == null ? null : 'GPU ' + Math.round(gpu) + '°',
      fans.length ? Math.max(...fans) + ' rpm' : null,
    ].filter(Boolean).join(' · ') || 'No readings'
  }
  let minutes = 15, lastKey = '', columns = [], selected = null, freshness = ''
  const x = time => 300 * (1 - (s.ts - time) / (minutes * 60))
  function collect() {
    const entries = [...buffer].filter(([time, row]) => time >= s.ts - minutes*60 &&
      time <= s.ts && row?.thermal142).sort((a,b) => a[0]-b[0])
    const keys = [...Object.keys(names), 'fan0','fan1','fan2','fan3']
    return keys.map(key => {
      const samples = []
      let missing = true, peak = null, low = null, seen = 0
      for (const [time, frame] of entries) {
        const row = frame.thermal142, t = at(row,key)
        const value = reading(row, key, time)
        if (value == null) {
          missing = true
          continue
        }
        if (t < s.ts - minutes*60 || t <= seen) continue
        samples.push({t, value, start:missing || t-seen > lifetime(key)})
        missing = false
        seen = t
        peak = peak == null ? value : Math.max(peak, value)
        low = low == null ? value : Math.min(low, value)
      }
      return {key, samples, peak, low}
    }).filter(c => c.samples.length || c.key === 'cpu' || c.key === 'gpu')
  }
  function draw(c, lo, hi) {
    const {samples,key} = c
    const y = v => 49 - 46 * (v-lo)/(hi-lo)
    let path = '', dots = ''
    samples.forEach(({t, value, start}, i) => {
      const point = x(t).toFixed(2) + ',' + y(value).toFixed(2)
      path += (start ? 'M' : 'L') + point
      // An isolated observation has no line segment.
      if (start && (samples[i+1]?.start ?? true)) dots += 'M' + point + 'h.01'
    })
    const svg = c.el.querySelector('svg')
    const ink = '<path class="grid142" d="M0 3H300M0 26H300M0 49H300M75 3V49M150 3V49M225 3V49"/>' +
      '<path class="line142" d="' + path + '"/><path class="dot142" d="' + dots + '"/>'
    if (svg._ink !== ink) {
      svg.innerHTML = ink
      svg._ink = ink
    }
    const last = samples.at(-1)
    const bead = c.el.querySelector('i')
    bead.hidden = !last || current(key) == null
    if (last) {
      bead.style.left = x(last.t)/3 + '%'
      bead.style.top = y(last.value)/52*100 + '%'
    }
  }
  function inspect() {
    for (const {el,key,samples,peak} of columns) {
      const latest = current(key)
      let nearest = null
      if (selected != null) {
        for (const point of samples) {
          if (!nearest || Math.abs(point.t-selected) < Math.abs(nearest.t-selected)) nearest = point
          if (point.t >= selected) break
        }
        if (nearest && Math.abs(nearest.t-selected) > lifetime(key)/2) nearest = null
      }
      const v = selected == null ? latest : nearest?.value
      const value = v != null ? fmt(key, v) : selected != null ? 'No sample' :
        !current85() || (samples.length && !fresh(samples.at(-1).t,lifetime(key))) ? 'Stale' : 'Unavailable'
      const detail = selected != null ? nearest ? stamp(nearest.t) : 'Gap' :
        peak != null ? 'Peak ' + fmt(key,peak) : 'No samples'
      el.classList.toggle('empty142', v == null)
      el.querySelector('b').textContent = value
      el.querySelector('small').textContent = detail
      const time = selected == null && latest != null ? stamp(at(s.thermal142,key)) : ''
      el.setAttribute('aria-label', [label(key), value, time, detail, 'Open hardware readings'].filter(Boolean).join(', '))
    }
    plots.classList.toggle('inspect142',selected != null)
    if (selected != null) plots.style.setProperty('--marker', x(selected)/3 + '%')
    $('when142').textContent = selected != null ? 'Inspecting ' + stamp(selected) : 'Last ' + minutes + ' min'
  }
  function open() {
    $('fab80').open = true
    choose80(6)
    const section = $('fab80').querySelector('summary')
    section.focus({preventScroll:true})
    section.scrollIntoView({block:'center'})
  }
  function plot(key) {
    const el = document.createElement('button')
    el.type = 'button'
    el.dataset.channel = key
    el.className = fan(key) ? 'fan142' : ''
    el.innerHTML = '<span>' + label(key) + '</span><b></b><div class="chart142" aria-hidden="true">' +
      '<svg viewBox="0 0 300 52" preserveAspectRatio="none"></svg><i hidden></i></div><small></small>'
    el.setAttribute('aria-describedby', 'help142')
    el.onclick = open
    el.onpointermove = e => {
      if (e.pointerType === 'touch') return
      const r = el.querySelector('.chart142').getBoundingClientRect()
      const time = r.width && e.clientX >= r.left && e.clientX <= r.right ?
        Math.round(s.ts - minutes * 60 * (r.right-e.clientX)/r.width) : null
      if (time === selected) return
      selected = time
      inspect()
    }
    el.onpointerleave = el.onblur = () => {
      if (selected != null) { selected = null; inspect() }
    }
    el.onkeydown = e => {
      const points = columns.find(c => c.key === key)?.samples
      if (!points?.length || !['ArrowLeft','ArrowRight','Home','End','Escape'].includes(e.key)) return
      e.preventDefault()
      e.stopPropagation()
      if (e.key === 'Escape') selected = null
      else if (e.key === 'Home') selected = points[0].t
      else if (e.key === 'End') selected = points.at(-1).t
      else if (e.key === 'ArrowLeft') selected = (points.findLast(p => p.t < (selected ?? Infinity)) || points[0]).t
      else selected = (points.find(p => p.t > (selected ?? 0)) || points.at(-1)).t
      inspect()
    }
    return el
  }
  function refresh() {
    const row = s.thermal142, live = current85()
    const state = live ? s.thermal || 'Unknown' : 'Stale'
    freshness = timings()
    const hash = JSON.stringify([row, state, minutes, s.ts, buffer.size, freshness])
    if (hash === lastKey) return
    lastKey = hash
    $('state142').textContent = 'OS · ' + state
    $('state142').dataset.state = state
    columns = collect()
    const keys = columns.map(c => c.key).join(',')
    if (plots.dataset.keys !== keys) {
      const existing = new Map([...plots.children].map(el => [el.dataset.channel, el]))
      const focus = plots.contains(document.activeElement) && document.activeElement.dataset.channel
      plots.replaceChildren(...columns.map(c => existing.get(c.key) || plot(c.key)))
      if (focus) (plots.querySelector('[data-channel="'+focus+'"]') || $('sensors142')).focus({preventScroll:true})
      plots.dataset.keys = keys
    }
    const thermal = columns.filter(c => !fan(c.key)), cooling = columns.filter(c => fan(c.key))
    const low = Math.floor(Math.min(0,...thermal.map(c=>c.low))/10)*10
    const high = Math.ceil(Math.max(100,...thermal.map(c=>c.peak))/10)*10
    const limits = (s.fabric?.sensors?.fans || []).map(f => f.max).filter(v => valid(v,true))
    const rpm = Math.ceil(Math.max(1000,...limits,...cooling.map(c=>c.peak))/1000)*1000
    columns.forEach((c,i) => {
      c.el = plots.children[i]
      draw(c, fan(c.key) ? 0 : low, fan(c.key) ? rpm : high)
    })
    if (selected != null && (selected > s.ts || x(selected)<0)) selected = null
    inspect()
    const hints = ['Scale ' + low + '–' + high + ' °C', cooling.length ? '0–' + rpm + ' rpm' : 'Fan speed unavailable']
    if (current('board') == null) hints.push('Board temperature unavailable')
    $('scale142').textContent = hints.join(' · ')
  }
  period.onclick = e => {
    if (!e.target.value) return
    minutes = Number(e.target.value)
    for (const b of period.children) b.setAttribute('aria-pressed', b === e.target)
    selected = null
    refresh()
  }
  $('sensors142').onclick = open
  return {refresh, current, summary, compactSummary, open, fresh,
    expired:() => {
      const changed = freshness && freshness !== timings()
      if (changed) freshness = timings()
      return changed
    }}
})()
