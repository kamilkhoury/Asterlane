function meter111(el, i, v, up, pair) {
  let meter = el.querySelector('.rail111')
  if (!meter) {
    meter = document.createElement('div')
    meter.className = 'rail111' + (i === 4 ? ' dual' : '')
    meter.setAttribute('aria-hidden', 'true')
    meter.innerHTML = i === 4 ? '<i></i><i></i>' : '<i></i>'
    el.append(meter)
  }
  const scale = el._scale84 || 100, notes = []
  const at = pair?.[0] ?? s.ts
  const inspecting = cursor83 != null || past88 != null
  for (const [j, bar] of Array.from(meter.children).entries()) {
    const x = j ? up : v, known = Number.isFinite(x)
    const key = channels115[seriesIndex115(i) + j]
    const signal = i === 5 ? memoryCue115(pair) : signal115(key,x,at)
    let pct = known ? cap84(100 * x / scale) : 0
    let detail = ''
    if (known && (i === 2 || i === 4)) {
      const cap = i === 4 && !inspecting && signal.state !== 'unknown' &&
        signal.state !== 'activity' && reading124('network')?.capacity
      if (cap > 0) pct = cap84(100 * x / cap)
      detail = ' · ' + Math.round(pct) + (cap ? '% of link rate' : '% of displayed peak')
    }
    const ram = pair?.[2]
    if (i === 5 && ram) detail = ' · ' + ram.m.amount + ' · ' + ram.pressure +
      (s.portable ? ' estimated pressure' : ' pressure') + ' · Reserve ' + memoryAmount112(ram.m.reserve)
    const name = i === 4 ? (j ? 'Sent ' : 'Received ') : ''
    notes.push(name + (known ? i === 5 ? num(x,1,'%') : fmt83(x,i) : 'No sample') + detail + ' · ' + signal.label +
      (inspecting && !j ? recordedNote116(key,x,at) : ''))
    bar.style.setProperty('--p',pct + '%')
    const tone = j && signal.state === 'activity' ? sendInk152 : signal.tone
    if (j) el.style.setProperty('--sendTone152', tone)
    bar.style.setProperty('--c',tone)
    bar.dataset.band = signal.state
    if (!j) {
      el.dataset.band = signal.state
      el.style.setProperty('--tone123',signal.tone)
      el.style.setProperty('--selected115',signal.tone)
    }
  }
  const directions = i === 4 ? ' · Receive above, send below, including LAN' : ''
  const msg = labels83[i] + ' · ' + notes.join(' · ') + ' · ' + $('at83').textContent +
    directions + ' · Plot scale ' + fmt83(scale,i)
  if (el.children[0].title !== msg) {
    el.setAttribute('aria-label', msg + ' · Enter for details, arrow keys to pin and step, Escape to release')
    el.children[0].title = msg
  }
}

// Track actual samples at ingestion even when another view is open.
function recordPressure116() {
  if (!Number.isFinite(s.ts)) return
  if (Array.isArray(s.recent116) || !trail111.length || trail111.at(-1).t > s.ts) {
    trail111.length = 0
    const samples = [...buffer].filter(([t, row]) => t < s.ts && row.pressure != null)
      .sort((a,b) => a[0] - b[0]).slice(-60)
    for (const [t,row] of samples) append(t,row.pressure,row.swapOut)
  }
  while (trail111.length && trail111[0].t < s.ts - 3600) trail111.shift()
  if (current85()) append(s.ts,s.pressure,s.swapOut)

  function append(t, pressure, out) {
    if (trail111.at(-1)?.t === t) trail111.pop()
    const p = ['Normal','Elevated','Critical'].includes(pressure) ? pressure : 'Unknown'
    const tone = {Critical:'var(--hot101)', Elevated:'var(--warm101)', Normal:'var(--ok101)',
      Unknown:'var(--note102)'}[p]
    trail111.push({t, p, tone, out})
    if (trail111.length > 60) trail111.shift()
  }
}
function memory111() {
  if (!trail111.length) return
  if (!$('pressure111'))
    $('memory').insertAdjacentHTML(
      'beforeend',
      '<details onclick="event.stopPropagation()"><summary onclick="event.stopPropagation()">Pressure history &amp; breakdown</summary><div id="pressure111"></div><p>The arc and dot show estimated RAM use. Amber means at least 80% used, reserve reached or pressure elevated. Green means below 80% with normal pressure and room above reserve. Red means critical pressure or no estimated headroom. Gray means incomplete or stale readings. The triangle marks the reserve target within RAM. Swap uses disk. Bar height tracks pressure by sample.</p><button onclick="open61(5)">Inspect memory use ↗</button></details>',
    )
  const cells = [
    ['Compressed', gb(s.compressed)],
    ['Wired', gb(s.wired)],
    ['Swap in', rate52(s.swapIn)],
    ['Swap out', rate52(s.swapOut)],
  ]
  const bars = trail111
    .map(
      (r) =>
        '<i title="' +
        esc(stamp(r.t) + ' · ' + r.p + ' · out ' + rate52(r.out)) +
        '" style="height:' +
        ({ Normal: 34, Elevated: 66, Critical: 100 }[r.p] || 10) +
        '%;background:' +
        r.tone +
        '"></i>',
    )
    .join('')
  if ($('pressure111').matches(':hover')) return
  $('pressure111').innerHTML =
    '<div class="pressureStrip111">' +
    bars +
    '</div>' +
    stamp(trail111[0].t) +
    ' → ' +
    stamp(s.ts) +
    ' · ' +
    trail111.length +
    ' samples<div class="cells111">' +
    cells.map(([k, v]) => '<div>' + k + '<b>' + esc(v) + '</b></div>').join('') +
    '</div>'
}

// The reserve is a boundary inside physical RAM. Swap has a separate backing store.
function memoryAmount112(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '—'
  return bytes > 0 && bytes < 0.05 * 2 ** 30 ? '<0.1 GiB' : gb(bytes)
}
function memoryCapacity112(frame) {
  const c = frame.continuity || {}
  const total = Number.isFinite(frame.ram) && frame.ram > 0 ? frame.ram : null
  const used = total != null && Number.isFinite(c.used) && c.used >= 0 && c.used <= total ? c.used : null
  const head = used == null ? null : total - used
  const reserve = total != null && Number.isFinite(c.guard) && c.guard >= 0 ? c.guard : null
  const boundary = reserve == null || reserve > total ? null : 100 * (total - reserve) / total
  const balance = head == null || boundary == null ? null : head - reserve
  const margin = balance == null ? 'Reserve margin' : balance === 0 ? 'At target'
    : balance < 0 ? 'Below target' : 'Above target'
  const percent = used == null ? null : 100 * used / total
  const amount = used == null ? 'Usage unavailable'
    : memoryAmount112(used).replace(' GiB', '') + ' / ' + memoryAmount112(total)
  return {total, used, head, reserve, boundary, balance, margin, percent, amount}
}

// The occupancy cue is visual only. Scheduling depends on the original pressure signal.
function memorySignal114(m, pressure, live) {
  let state = 'unknown', reason = 'Signal unavailable'
  if (!live) reason = 'Stale reading'
  else if (pressure === 'Critical' || m.head === 0) {
    state = 'critical'
    reason = pressure === 'Critical' ? 'Critical pressure' : 'No headroom'
  } else if (pressure === 'Elevated' || (m.balance != null && m.balance <= 0)) {
    state = 'watch'
    reason = pressure === 'Elevated' ? 'Elevated pressure' : m.balance === 0 ? 'At reserve' : 'Below reserve'
  } else if (m.percent >= 80 && m.balance != null && pressure === 'Normal') {
    state = 'watch'
    reason = 'High RAM use'
  } else if (pressure === 'Normal' && m.balance > 0) {
    state = 'normal'
    reason = 'Above reserve'
  }
  const token = {normal:'ok101', watch:'warm101', critical:'hot101', unknown:'note102'}[state]
  return {state, reason, tone:'var(--' + token + ')'}
}

function renderMemory112(m) {
  const live = current85()
  const pressure = ['Critical','Elevated','Normal'].includes(s.pressure) ? s.pressure : 'Unknown'
  const signal = memorySignal114(m, pressure, live)
  const tone = {Critical:'var(--hot101)', Elevated:'var(--warm101)', Normal:'var(--ok101)', Unknown:'var(--note102)'}[pressure]
  const percent = num(m.percent, 1, '%')
  const margin = m.balance == null
    ? (m.reserve > m.total ? 'Reserve exceeds capacity' : 'Margin unavailable')
    : m.balance === 0 ? 'At reserve target'
    : memoryAmount112(Math.abs(m.balance)) + (m.balance < 0 ? ' below target' : ' above target')
  const ring = $('dial')
  // Reuse the same SVG nodes so transitions can follow successive readings.
  if (!ring.querySelector('.arc114')) {
    ring.setAttribute('role','img')
    ring.innerHTML = `
      <g fill="none" stroke-width="11" transform="rotate(144 120 91)">
        <circle cx="120" cy="91" r="73" pathLength="100" stroke="var(--dial102)" stroke-dasharray="70 100"/>
        <circle class="arc114" cx="120" cy="91" r="73" pathLength="100" stroke="var(--memory114)"/>
      </g>
      <path class="target112" d="M116 3h8l-4 8z" fill="var(--name102)"/>
      <circle class="tip114" cx="120" cy="18" r="5.5" fill="var(--memory114)" stroke="var(--tile102)" stroke-width="2"/>
      <g text-anchor="middle">
        <text class="units102 label114" x="120" y="54"></text>
        <text class="reading102" x="120" y="95"></text>
        <text class="units102 amount114" x="120" y="121"></text>
        <text class="pressure102" x="120" y="152"></text>
      </g>`
  }
  const arc = ring.querySelector('.arc114'), tip = ring.querySelector('.tip114')
  const mark = ring.querySelector('.target112'), caption = ring.querySelector('.pressure102')
  const rotate = value => 'rotate(' + (-126 + 2.52 * value) + ' 120 91)'
  const measured = m.percent != null
  // Never animate from a gap, through a stale state or into critical pressure.
  const reliable = measured && signal.state !== 'unknown'
  ring.classList.toggle('follow114', reliable && ring.dataset.ready === 'yes')
  ring.dataset.ready = reliable ? 'yes' : 'no'
  ring.dataset.state = signal.state
  ring.style.setProperty('--memory114', signal.tone)
  ring.setAttribute('aria-label', 'Estimated RAM use ' + percent + ' · ' + m.amount + '. ' +
    (live ? pressure + ' pressure. ' : '') + signal.reason + '. ' + margin + '.')
  arc.style.visibility = tip.style.visibility = measured ? 'visible' : 'hidden'
  arc.setAttribute('stroke-dasharray', (measured ? 0.7 * m.percent : 0) + ' 100')
  if (measured) {
    tip.setAttribute('transform', rotate(m.percent))
    tip.style.transform = 'rotate(' + (-126 + 2.52 * m.percent) + 'deg)'
  } else {
    tip.removeAttribute('transform')
    tip.style.removeProperty('transform')
  }
  mark.style.visibility = m.boundary == null ? 'hidden' : 'visible'
  if (m.boundary != null) mark.setAttribute('transform', rotate(m.boundary))
  else mark.removeAttribute('transform')
  const boundaryWarning = signal.state !== 'normal' && !signal.reason.endsWith('pressure')
  ring.querySelector('.label114').textContent = boundaryWarning ? signal.reason : 'Estimated use'
  const reading = ring.querySelector('.reading102')
  reading.textContent = percent
  reading.style.fill = signal.state === 'normal' ? 'var(--name102)' : signal.tone
  ring.querySelector('.amount114').textContent = m.amount
  caption.setAttribute('fill', live ? tone : 'var(--note102)')
  caption.textContent = live ? pressure + ' pressure' : 'Last reading'
  ring.setAttribute('data-pressure', live ? pressure : 'Unknown')

  $('memtotal').textContent = memoryAmount112(m.total)
  const values = [['Headroom', m.head], ['Reserve', m.reserve], ['Swap used', s.swap]]
  $('memdata').innerHTML =
    '<div class="readouts112">' + values.map(([label, value]) =>
      '<div><span>' + label + '</span><b>' + esc(memoryAmount112(value)) + '</b></div>').join('') +
    '</div><div class="margin112" data-shortfall="' + (m.balance < 0) + '">' + esc(margin) + '</div>'
  if (live) memory111()
}
