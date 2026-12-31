let trace92 = -1,
  edge92 = -1,
  edgeIP92 = '',
  lastView92 = null
const panels92 = ['Internet · Starlink terminal', 'Ethernet · this Mac', '2.4 GHz · Wi-Fi', '5 GHz · Wi-Fi']
function mb92(v) {
  return !Number.isFinite(v)
    ? 'Unavailable'
    : v === 0
      ? '0 bps'
      : v < 1e3
        ? v + ' bps'
        : v < 1e6
          ? (v / 1e3).toFixed(1) + ' Kbps'
          : (v / 1e6).toFixed(2) + ' Mbps'
}
let heldTrend152 = null, trendRange152
function trail92(v) {
  lastView92 = v
  const end = v?.ts || 0,
    span = +$('scope92').value,
    series = (s.network90?.trend92 || []).filter((x) => x[0] <= end && x[0] >= end - span)
  const root = $('trail92'), range = span + '/' + (target90 || 0)
  const expired = heldTrend152 != null && !series.some(row => row[0] === heldTrend152)
  if (expired || trendRange152 !== range) heldTrend152 = null
  trendRange152 = range
  const r = v?.router
  const current = [
    [r?.down, r?.up],
    v?.wired92 || [],
    ...[0, 1].map((i) => (r?.match && r.bands?.[i]?.[2] > 0 && r.bands[i][2] === r.counts?.[i + 1] ? r.bands[i] : [])),
  ]
  const byTime = new Map(series.map(row => [row[0],row]))
  const peaks = []
  function chart(i) {
    const col = 1 + i * 2,
      values = series.flatMap(x => [x[col],x[col+1]]).filter(Number.isFinite),
      hi = Math.max(1, ...values)
    peaks[i] = values.length ? 'Peak ' + mb92(Math.max(...values)) : 'No readings'
    function line(j) {
      // Router and band throughput share no measured ceiling with the Mac's interface.
      const base = j ? 'var(--link102)' : 'var(--info102)'
      let d = '',
        prior = 0,
        point = ''
      for (const a of series) {
        if (!Number.isFinite(a[col + j])) {
          prior = 0
          continue
        }
        const x = (198 * (1 - (end - a[0]) / span) + 2).toFixed(2),
          y = (j ? 41 + 34 * a[col + j] / hi : 37 - 34 * a[col + j] / hi).toFixed(2)
        d += (!prior || a[0] <= prior || a[0] - prior > 20 ? 'M' : 'L') + x + ' ' + y + 'h.01'
        const present = i === 1 && a[0] === end && a[col + j] === current[i][j] && Number.isFinite(v.wiredAt)
        const tone = present ? signal115(j ? 'lanTx' : 'lanRx', a[col + j] / 8, v.wiredAt).tone : base
        point = '<circle cx="' + x + '" cy="' + y + '" r="2.2" fill="' + tone + '"/>'
        prior = a[0]
      }
      return (
        '<g><path d="' +
        d +
        '" fill="none" style="stroke:' + base + '" stroke-dasharray="' + (j ? '4 2' : 'none') +
        '" stroke-width="1.7" stroke-linecap="round" vector-effect="non-scaling-stroke"/>' +
        point +
        '</g>'
      )
    }
    return (
      '<svg aria-hidden="true" viewBox="0 0 202 78" preserveAspectRatio="none">' +
      '<path d="M2 4H200 M2 74H200" stroke="var(--edge)" stroke-dasharray="2 4"/>' +
      '<path d="M2 39H200" stroke="var(--edge)"/>' + line(0) + line(1) +
      '<path class="cursor152" d="M0 0V78" stroke="var(--text)" vector-effect="non-scaling-stroke" opacity="0"/></svg>'
    )
  }
  const titles = ['Internet', 'Ethernet · Mac', 'Wi-Fi · 2.4 GHz', 'Wi-Fi · 5 GHz']
  if (!$('review152')) {
    root.insertAdjacentHTML('beforebegin','<div id="review152"><span id="status152" role="status"></span>' +
      '<button type="button" id="latest152">Latest</button></div>')
    root.insertAdjacentHTML('afterend','<small id="guide152">Move over a trace to compare links. Select a point to hold it or use the arrow keys. Esc returns to the latest sample. Select a heading for details.</small>')
  }
  updateLiveRegion(root,titles.map((name, i) =>
    '<button type="button" aria-expanded="' + (i === trace92) + '" aria-pressed="' + (i === trace92) +
    '" aria-describedby="status152 guide152" aria-controls="expand92"><b>' + name +
    '</b><span class="down91"></span>' +
    chart(i) + '<span class="up91"></span><small>' + peaks[i] + '</small></button>').join(''))
  const cards = Array.from(root.children)
  const latest = $('latest152')
  let previous
  function show(t, preview = false) {
    const row = byTime.get(t)
    const state = t != null ? !row ? 'No sample' : preview ? 'Preview' : 'Held' :
      !end ? 'Waiting' : target90 ? 'Replay' : !current85() || !fresh95(end,30) ? 'Delayed' : 'Latest'
    const at = t ?? end
    if (previous?.at === at && previous.state === state) return
    previous = {at,state}
    const text = state + (at ? ' · ' + stamp(at) : '') +
      (expired && t == null ? ' · Previous selection expired' : '')
    if ($('status152').textContent !== text) $('status152').textContent = text
    latest.disabled = heldTrend152 == null
    cards.forEach((card,i) => {
      const values = t == null ? current[i] : row?.slice(1+i*2,3+i*2)
      card.querySelector('.down91').textContent = '↓ ' + mb92(values?.[0])
      card.querySelector('.up91').textContent = '↑ ' + mb92(values?.[1])
      const cursor = card.querySelector('.cursor152')
      cursor.setAttribute('opacity', t == null ? 0 : 1)
      if (t != null) cursor.setAttribute('transform','translate(' + (2 + 198 * (1 - (end - t)/span)) + ')')
    })
  }
  function release() {
    heldTrend152 = null
    show(null)
  }
  latest.onclick = () => { release(); cards[Math.max(trace92,0)].focus({preventScroll:true}) }
  show(heldTrend152)
  cards.forEach((card,i) => {
    function locate(e, hold) {
      const bounds = card.querySelector('svg').getBoundingClientRect()
      if (!bounds.width) return
      const f = Math.min(1, Math.max(0, ((e.clientX-bounds.left)*202/bounds.width-2)/198))
      const t = end - span*(1-f)
      const index = probeIndex152(series,t, (a,b) => b[0]-a[0] > 20, span/bounds.width)
      if (index < 0) {
        if (heldTrend152 == null) show(t,true)
        return
      }
      if (hold) heldTrend152 = series[index][0]
      show(series[index][0],!hold)
    }
    card.onpointermove = e => {
      if (heldTrend152 != null || e.pointerType === 'touch') return
      if (e.target.closest('svg')) locate(e,false)
      else show(null)
    }
    card.onpointercancel = card.onpointerleave = () => show(heldTrend152)
    card.onclick = e => {
      if (e.detail && e.target.closest('svg')) locate(e,true)
      else {
        trace92 = trace92 === i ? -1 : i
        trail92(lastView92)
      }
      card.focus({preventScroll:true})
    }
    card.onkeydown = e => {
      if (!['ArrowLeft','ArrowRight','Home','End','Escape'].includes(e.key)) return
      e.preventDefault()
      e.stopPropagation()
      if (e.key === 'Escape') return release()
      if (!series.length) return
      const n = series.length-1
      const at = heldTrend152 == null ? n : series.findIndex(a => a[0] === heldTrend152)
      const next = e.key === 'Home' ? 0 : e.key === 'End' ? n : at + (e.key === 'ArrowLeft' ? -1 : 1)
      heldTrend152 = series[Math.max(0,Math.min(n,next))][0]
      show(heldTrend152)
    }
  })
  const box = $('expand92')
  box.hidden = trace92 < 0
  if (trace92 < 0) return
  const i = trace92,
    k = 1 + i * 2
  const desc = [
    (r ? 'Starlink satellite terminal' : 'No terminal feed') +
      ' · ISP throughput across this connection. Includes every user of the link. The router and terminal are polled separately.',
    'Ethernet received and sent by this Mac, including LAN transfers. Other wired clients need managed port counters. Never subtract Wi-Fi from WAN.',
    ...[0, 1].map(
      (j) =>
        (r?.bands?.[j]?.[2] ?? 'unknown') +
        ' of ' +
        (r?.counts?.[j + 1] ?? 'unknown') +
        ' client counters available. Down is router transmit to clients. Up is router receive from clients. Includes local traffic.',
    ),
  ][i]
  const summary = [0, 1].map((j) => {
    const a = series.map((x) => x[k + j]).filter(Number.isFinite)
    return (
      (j ? '↑ Upstream' : '↓ Downstream') +
      ' · ' +
      (a.length
        ? 'sample mean ' +
          mb92(Math.round(a.reduce((x, y) => x + y, 0) / a.length)) +
          ' · peak ' +
          mb92(Math.max(...a)) +
          ' · ' +
          a.length +
          ' samples'
        : 'No samples')
    )
  })
  updateLiveRegion(box,
    '<button aria-label="Close trend details">×</button><b>' +
    esc(i ? panels92[i] : 'Internet · provider link') +
    '</b><br>' +
    esc(desc) + ' Solid lines show incoming traffic. Dashed lines show outgoing traffic.' +
    '<br>' +
    summary.map(esc).join('<br>'))
  box.firstChild.onclick = () => {
    trace92 = -1
    trail92(lastView92)
    cards[i].focus({preventScroll:true})
  }
}
function fit92(svg, pad = 48) {
  const ctx = document.createElement('canvas').getContext('2d')
  for (const el of svg.querySelectorAll('g[role] text')) {
    const max = +el.parentNode.querySelector('rect').getAttribute('width') - pad
    const style = getComputedStyle(el)
    ctx.font = style.fontWeight + ' ' + style.fontSize + ' ' + style.fontFamily
    const full = el.textContent
    if (ctx.measureText(full).width <= max - 3) continue
    let a = Array.from(full),
      lo = 0,
      hi = a.length
    // Preserve the distinguishing suffix for jobs, long hosts and device names.
    const crop = n => a.slice(0, Math.ceil(n * .6)).join('') + '…' + a.slice(a.length - Math.floor(n * .4)).join('')
    while (lo < hi) {
      let m = Math.ceil((lo + hi) / 2)
      if (ctx.measureText(crop(m)).width <= max - 3) lo = m
      else hi = m - 1
    }
    el.textContent = crop(lo)
  }
}
function edgeInfo92(n, j) {
  const side = ['Mac', 'NAS', 'Router', 'Inventory'][j]
  if (!side) return ''
  let msg =
    j === 2
      ? 'Association reported by router · ' +
        (n.radio91?.medium || 'Medium unknown') +
        '. No physical switch port implied.'
      : j === 3
        ? 'Cache or service log only. No live traffic established.'
        : ''
  if (j < 2) {
    const links = n.sessions.filter((x) => x[0] === side)
    const rate = (k) => {
      let list = links.map((x) => x[k]).filter(Number.isFinite)
      return list.length ? list.reduce((a, b) => a + b, 0).toLocaleString() + ' B/s' : 'Rate unknown'
    }
    msg = links.length
      ? 'Device → ' + side + '　' + rate(5) + '<br>' + side + ' → Device　' + rate(6)
      : 'NAS endpoint summary. Select a client to see direction.'
  }
  return '<div class="focus92"><b>' + side + ' observation</b>' + (j < 2 ? msg : esc(msg)) + '</div>'
}
function auditRow92(e, stamp) {
  const [t, op, user, file, size, id, state, svc, proof = {}] = e
  return (
    '<article><b>' +
    esc(op + ' · ' + svc) +
    '</b>' +
    esc(stamp(t)) +
    '<br>' +
    [
      user,
      file || (['upload', 'write'].includes(op) ? 'File identity unavailable' : ''),
      size == null ? '' : size.toLocaleString() + ' bytes',
      proof.issue,
      proof.device ? 'Device ID ' + proof.device : id || 'No event-time device match',
      proof.medium,
      proof.ap,
      proof.link ? proof.edge + ' · ' + proof.link + ' · ' + proof.source : 'Port unknown',
      proof.route ? proof.route + ' · ' + proof.routeSource : proof.routeIssue || 'Tunnel / proxy unknown',
      state,
    ]
      .filter(Boolean)
      .map(esc)
      .join(' · ') +
    '</article>'
  )
}
