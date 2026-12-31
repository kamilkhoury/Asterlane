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

function balance109() { power143.overview() }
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


// A peak belongs to an observed sample, independent of plot decimation and cursor position.
const extremes152 = document.createElement('div')
extremes152.id = 'extremes152'
extremes152.setAttribute('role','group')
extremes152.setAttribute('aria-label','Inspect extremes in this interval')
$('sensors').append(extremes152)
$('periodBar88').insertAdjacentHTML('beforeend',
  '<button id="reveal152" aria-controls="extremes152" aria-expanded="false">Peaks</button>')
$('reveal152').onclick = () => {
  const show = extremes152.classList.toggle('expanded')
  $('reveal152').setAttribute('aria-expanded', String(show))
  if (show) extremes152.querySelector('button:enabled')?.focus()
}
const jumps152 = [0,1,6,2,3,4].map(slot => {
  const el = document.createElement('button')
  el.innerHTML = '<span><svg aria-hidden="true" viewBox="0 0 18 12" width="18" height="12">' +
    '<path d="M1 10h3l4-8 4 8 2-4 3 4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>' +
    '<span></span></span><b></b><small></small>'
  el.onclick = () => {
    if (el.at == null) return
    hold84(el.at)
    if ($('reveal152').offsetWidth) {
      $('reveal152').click()
      $('hold84').focus()
      $('bar83').scrollIntoView({block:'center'})
    }
  }
  extremes152.append(el)
  return {slot, el}
})
function syncExtremes152() {
  const picks = Array(7).fill(null)
  for (const pair of frames83) {
    for (let k=0; k<7; k++) {
      const n = pair[1][k]
      if (!Number.isFinite(n) || n<0 || ((k<2 || k===3 || k===6) && n>100)) continue
      if (!picks[k] || (k===3 ? n<=picks[k][1][k] : n>=picks[k][1][k])) picks[k] = pair
    }
  }
  for (const {slot,el} of jumps152) {
    const k = slot===4 && (picks[5]?.[1][5] ?? -1) > (picks[4]?.[1][4] ?? -1) ? 5 : slot
    const pair = picks[k], t = pair?.[0] ?? null
    const label = ['CPU peak','GPU peak','I/O peak','Battery low','Rx peak','Tx peak','RAM peak'][k]
    const value = pair ? (k===6 ? num(pair[1][6],1,'%') : fmt83(pair[1][k], k===5 ? 4 : k)) : 'N/A'
    const key = [k,t,value].join('/')
    if (el.dataset.key===key) continue
    el.dataset.key = key
    el.at = t
    el.disabled = !pair
    el.firstChild.lastChild.textContent = label
    el.children[1].textContent = value
    el.lastChild.textContent = pair ? stamp(t) : 'No sample'
    const hint = k===4 || k===5 ? 'Highest one-way rate · ' : ''
    el.title = hint + label + ' · ' + value + (pair ? ' · ' + new Date(t*1000).toLocaleString() + ' · Pin this sample' : '')
    el.setAttribute('aria-label',el.title)
  }
}
