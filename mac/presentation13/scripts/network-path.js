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
function trail92(v) {
  lastView92 = v
  const end = v?.ts || 0,
    span = +$('scope92').value,
    series = (s.network90?.trend92 || []).filter((x) => x[0] <= end && x[0] >= end - span)
  const r = v?.router
  const current = [
    [r?.down, r?.up],
    v?.wired92 || [],
    ...[0, 1].map((i) => (r?.match && r.bands?.[i]?.[2] === r.counts?.[i + 1] ? r.bands[i] : [])),
  ]
  function chart(i) {
    const col = 1 + i * 2,
      hi = Math.max(1, ...series.flatMap((x) => [x[col], x[col + 1]]).filter(Number.isFinite))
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
          y = (37 - (34 * a[col + j]) / hi).toFixed(2)
        d += (!prior || a[0] <= prior || a[0] - prior > 20 ? 'M' : 'L') + x + ' ' + y
        const present = i === 1 && a[0] === end && a[col + j] === current[i][j] && Number.isFinite(v.wiredAt)
        const tone = present ? signal115(j ? 'lanTx' : 'lanRx', a[col + j] / 8, v.wiredAt).tone : base
        point = '<circle cx="' + x + '" cy="' + y + '" r="2.2" fill="' + tone + '"/>'
        prior = a[0]
      }
      return (
        '<g><path d="' +
        d +
        '" fill="none" style="stroke:' + base + '" stroke-dasharray="' + (j ? '4 2' : 'none') +
        '" stroke-width="1.7" vector-effect="non-scaling-stroke"/>' +
        point +
        '</g>'
      )
    }
    return (
      '<svg aria-hidden="true" viewBox="0 0 202 40" preserveAspectRatio="none"><path d="M0 19H202 M0 37H202" stroke="var(--edge)"/>' +
      line(0) +
      line(1) +
      '</svg>'
    )
  }
  const titles = ['Internet', 'Ethernet · Mac', 'Wi-Fi · 2.4 GHz', 'Wi-Fi · 5 GHz']
  $('trail92').innerHTML = titles
    .map(
      (name, i) =>
        '<button aria-expanded="' +
        (i === trace92) +
        '" aria-pressed="' +
        (i === trace92) +
        '" aria-controls="expand92" onclick="trace92=trace92===' +
        i +
        '?-1:' +
        i +
        ";trail92(lastView92);$('trail92').children[" +
        i +
        '].focus({preventScroll:true})"><b>' +
        name +
        '　' +
        (i === trace92 ? '−' : '+') +
        '</b>' +
        chart(i) +
        '<span class="down91">↓ ' +
        mb92(current[i][0]) +
        '</span><span class="up91">↑ ' +
        mb92(current[i][1]) +
        '</span></button>',
    )
    .join('')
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
        (r?.bands?.[j]?.[2] ?? 0) +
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
  box.innerHTML =
    '<button aria-label="Close trend details" onclick="trace92=-1;trail92(lastView92)">×</button><b>' +
    esc(i ? panels92[i] : 'Internet · provider link') +
    '</b><br>' +
    esc(desc) + ' Solid lines show incoming traffic. Dashed lines show outgoing traffic.' +
    '<br>' +
    summary.map(esc).join('<br>')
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
