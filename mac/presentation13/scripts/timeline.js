let pinned111 = null,
  rows111 = [],
  last111 = ''
function timeline111(b) {
  const root = $('timeline111'),
    plot = $('plot111')
  if (!plot.onpointermove) {
    const point = (e) => {
      const col = e.target.closest('[data-t]')
      return col ? +col.dataset.t : null
    }
    plot.onpointermove = (e) => {
      if (pinned111 == null) read111(point(e))
    }
    plot.onpointerleave = () => {
      read111(pinned111)
      timeline111(s.bandwidth107)
    }
    plot.onclick = (e) => {
      const t = point(e)
      pinned111 = t === pinned111 ? null : t
      read111(pinned111)
    }
    plot.onkeydown = (e) => {
      if (!['ArrowLeft', 'ArrowRight', 'Escape', 'End', 'Home'].includes(e.key)) return
      e.preventDefault()
      const i = pinned111 == null ? rows111.length - 1 : rows111.findIndex((r) => r[0] === pinned111)
      pinned111 = ['Escape', 'End'].includes(e.key)
        ? null
        : (rows111[
            Math.max(
              0,
              Math.min(rows111.length - 1, e.key === 'Home' ? 0 : i + (e.key === 'ArrowRight' ? 1 : -1)),
            )
          ]?.[0] ?? null)
      read111(pinned111)
    }
  }
  if (pinned111 != null) return
  if (plot.matches(':hover') && rows111.length) {
    $('release111').textContent = 'Inspecting'
    return
  }
  const data = (b.history || []).slice(-90)
  if (!data.length || last111 === data.at(-1)[0]) return
  rows111 = data
  last111 = data.at(-1)[0]
  const peak = Math.max(1, ...data.map((r) => r[1]))
  $('scale111').textContent = stamp(data[0][0]) + ' → ' + stamp(last111) + ' · scale ' + rate52(peak)
  plot.innerHTML = data
    .map(
      ([t, n, rx, tx, ssh, count, limit]) =>
        '<i data-t="' +
        t +
        '" style="--v:' +
        (n ? Math.max(2, (100 * n) / peak) : 0) +
        '%;--bar:var(--info102);' +
        (n ? '' : 'border-bottom:2px solid var(--note102)') +
        '"></i>',
    )
    .join('')
  read111(null)
}
function read111(t) {
  const row = rows111.find((r) => r[0] === t) || rows111.at(-1)
  if (!row) return
  const [at, n, rx, tx, ssh, count, limit] = row
  for (const el of $('plot111').children) el.classList.toggle('on', +el.dataset.t === at)
  $('release111').textContent = pinned111 != null ? 'Resume live' : t != null ? 'Inspecting' : 'Live'
  $('read111').innerHTML =
    '<b>' +
    stamp(at) +
    '　' +
    rate52(n) +
    ' HTTP</b>　' +
    count +
    ' open · ' +
    limit +
    ' slots per pool<br>Link including LAN ↓ ' +
    rate52(rx) +
    '　↑ ' +
    rate52(tx) +
    '　SSH ' +
    rate52(ssh)
}
