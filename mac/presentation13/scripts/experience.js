// Attach one cue to a visible instrument. A frame update never restarts the same pulse.
const attention109 = new Set()
let primary109 = null
const visible109 = new Set()
function chooseAttention109() {
  const next = document.hidden ? null : [...attention109].find(el => visible109.has(el)) || null
  if (next === primary109) return
  primary109?.removeAttribute('data-pulse')
  primary109 = next
  next?.setAttribute('data-pulse', '')
}
const cueObserver109 = new IntersectionObserver(entries => {
  for (const e of entries) {
    if (!attention109.has(e.target)) continue
    if (e.isIntersecting && e.intersectionRect.height >= 8) visible109.add(e.target)
    else visible109.delete(e.target)
  }
  chooseAttention109()
}, {threshold:[0, .05, .25]})
document.addEventListener('visibilitychange', chooseAttention109)
function syncAttention109() {
  const list = []
  const live = !document.body.classList.contains('stale')
  if (live && compact) {
    if ($('miniNote').hasAttribute('data-urgent')) list.push($('miniNote'))
  } else if (live) {
    const dialog = document.querySelector('dialog[open]')
    if (dialog) list.push(...dialog.querySelectorAll('article[data-urgent]'))
    else {
      const view = $(tab)
      const inspecting = cursor83 != null || past88 != null
      if (tab === 'overview' && !inspecting)
        list.push(...$('sensors').querySelectorAll('.sensor[data-urgent]'))
      if (tab === 'overview' && !$('emergency121').hidden && $('overview').hasAttribute('data-urgent'))
        list.push($('emergency121'))
      if (tab === 'signals') list.push(...view.querySelectorAll('.entry121[data-urgent]'))
      for (const el of view.querySelectorAll('[data-urgent]')) {
        if (el.matches('.sensor, .issues85 article') || el.id === 'scope' && inspecting) continue
        list.push(el)
      }
      if (notices84.some(needsAttention)) list.push($('notice'))
    }
  }
  for (const el of attention109) {
    if (list.includes(el)) continue
    cueObserver109.unobserve(el)
    visible109.delete(el)
  }
  for (const el of list) if (!attention109.has(el)) cueObserver109.observe(el)
  attention109.clear()
  list.forEach(el => attention109.add(el))
  chooseAttention109()
}
$('inbox84').addEventListener('close', syncAttention109)
new MutationObserver(syncAttention109).observe($('inbox84'), { attributes:true, attributeFilter:['open'] })

// Measured power balance uses the same observation for the bar and the text.
function balance109() {
  const b = s.power, status = powerStatus()
  const flow = status ? null : batteryFlow109(b)
  const valid = !status && !flow.conflict && [b.load, b.input].every(x => Number.isFinite(x) && x >= 0)
  const columns = [
    [b.ac === true ? 'AC input' : 'Input', status ? '—' : w(b.input)],
    ['Demand', status ? '—' : w(b.load)],
    ['Battery flow', status || flow.signed],
  ]
  const scale = valid && Number.isFinite(b.net) ? Math.max(b.input, b.load) : 0
  const proportion = scale > 0 ? Math.min(b.load, b.input) * 100 / scale : 0
  const note = status ? powerLast() : flow.label + ' · ' + ago(b.stamp)
  const signal = scale ? signal115('net', b.net) : null
  const label = columns.map(([name,value]) => name + ' ' + value).join(', ') + '. ' + note +
    (signal ? ' · ' + signal.label : '')
  const el = $('balance109')
  if (el.getAttribute('aria-label') === label) return
  el.setAttribute('aria-label', label)
  el.dataset.flow = valid && Number.isFinite(b.net) ? (flow.out ? 'out' : 'known') : 'unknown'
  el.innerHTML = columns.map(([name,value]) => '<span>' + name + '<b>' + esc(value) + '</b></span>').join('') +
    '<span class="flowNote">' + esc(note) + ' ↗</span>' +
    (scale ? '<i aria-hidden="true"><i style="width:' + proportion + '%;background:' + signal.tone + '"></i></i>' : '')
}
function coverage109(a) {
  if (a.summary) return historyCoverage130(a)
  if (s.history130?.status === 'loading') return 'Reading local history…'
  if (s.history130?.status === 'unavailable') return 'History unavailable. Retrying automatically.'
  if (s.history130?.status === 'recovering') return 'Restoring history from the collector…'
  if (!a.length) return 'No readings for this metric in the selected interval'
  if (a.length === 1) return 'One reading · no measurable interval'
  const deltas = []
  let breaks = 0
  for (let i = 1; i < a.length; i++) {
    const [t,,idx] = a[i], [last,,previous] = a[i - 1]
    if (idx !== previous + 1 || t <= last || historyBreak115(last,t)) breaks++
    else deltas.push(t - last)
  }
  const mean = deltas.length ? (deltas.reduce((x,y) => x+y,0) / deltas.length).toFixed(1) + ' s mean spacing' : 'Spacing unknown'
  return a.length + ' measured samples · ' + mean + ' · ' + breaks + (breaks === 1 ? ' break' : ' breaks')
}
function alignHistory109() {
  const current = $('metric').value, a = series(current)
  $('historyTrace').setAttribute('aria-label', metrics[current][0] + ' · ' + coverage109(a))
  $('follow109').disabled = inspectedTime == null
}
$('follow109').onclick = () => {
  inspectedTime = null
  $('scrub').value = $('scrub').max
  pointHistory(false)
  $('scrub').focus({ preventScroll:true })
  $('follow109').disabled = true
}
function compactCoverage109(series) {
  const valid = series.filter(Number.isFinite).length
  return valid + ' of 64 intervals with readings · last 5 minutes'
}

