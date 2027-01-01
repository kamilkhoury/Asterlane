function progress87(v, label, active, done, total, at, key, extra, asOf = s.ts) {
  const known = Number.isFinite(v) && v >= 0 && v <= 1
  const moving = grew(JSON.stringify([label, key]), done, total, at, active, asOf)
  const track = receivedMeter(known ? v * 100 : null, moving, label)
  return inspectMeter(track, label, key, done, total, at, extra)
}
function browser87(b, term, filter, stale, d) {
  const rows = orderedTransfers(
    b.filter(x => filter([x.name, x.app, x.location])),
    x => x.id113 || JSON.stringify([x.location, x.app, x.name]),
  )
  mount84(
    'browser85',
    '<div class="card unit85"><div class="spread"><h2>Browser downloads</h2><small>' +
      (Array.isArray(d.browser) ? rows.length + ' / ' + b.length : 'N/A') +
      '</small></div>' +
      (rows.length
        ? '<table><tbody>' +
          rows
            .map((x) => {
              const known = !x.ambiguous && !stale(d.ts) && Number.isFinite(x.fraction) && x.fraction >= 0 && x.fraction <= 1
              const growing = !stale(d.ts) && x.speed > 0
              const state = stale(d.ts)
                ? 'Stale sample'
                : growing
                  ? rate(x.speed)
                  : x.quiet112 >= x.threshold112
                    ? 'No observed growth for ' + x.quiet112 + 's · check original app'
                    : x.speed === 0
                      ? 'No growth'
                      : 'Sampling'
              return (
                '<tr data-key="' + esc(x.id113 || x.name) + '"><td><div class="spread"><b>' +
                esc(x.name) +
                '</b><strong>' +
                esc(
                  known
                    ? Number((x.fraction < 1 ? Math.min(99.99, x.fraction * 100) : 100).toFixed(2)) + '%'
                    : 'Total unknown',
                ) +
                '</strong></div>' +
                progress87(
                  known ? x.fraction : null,
                  x.name + ' download',
                  growing,
                  known ? x.received : x.size,
                  known ? x.total : null,
                  d.ts,
                  x.id113 || x.app,
                  state,
                ) +
                '<div class="spread"><small>' +
                esc([x.app, x.location, x.ambiguous ? 'Ambiguous publisher' : ''].filter(Boolean).join(' · ')) +
                ' · ' +
                esc(
                  known && x.total
                    ? (x.received / 1e9).toFixed(3) +
                        ' / ' +
                        (x.total / 1e9).toFixed(3) +
                        ' GB · macOS live counters'
                    : bytes(x.size) + ' on disk',
                ) +
                '</small><small>' +
                esc(state) +
                ' · ' +
                esc(when(x.seen)) +
                '</small></div></td></tr>'
              )
            })
            .join('') +
          '</tbody></table>'
        : '<p>' + esc(!Array.isArray(d.browser) ? 'Browser report unavailable.' : b.length ? 'No matches' : 'No supported partial files seen.') + '</p>') +
      (d.flags?.length ? '<p>' + esc(d.flags.join(' · ')) + '</p>' : '') +
      '<details><summary onclick="event.stopPropagation()">How browser progress is measured</summary><p>Percentages use matched macOS file progress counters. File size alone cannot establish a total. A moving segment means file growth with no known total. Quiet thresholds follow recent progress. Paused and stalled browser jobs can look alike. Check Native transfers for supported resume actions. Integrity checks start after completion and stability.</p></details></div>',
  )
}
const history88 = new Map(),
  transfers88 = new Map()
let past88 = null,
  requested88 = 0,
  loaded88 = false,
  lastFrame88 = null,
  retries88 = 3
const edge88 = () => past88 ?? s.ts
function pack116(row) {
  const v = [row.cpu,row.gpu,row.read,row.write,row.level,row.physicalRx,row.physicalTx,
    row.ram,row.ramUsed,row.ramGuard,row.pressure]
  v.band = checkedBand116(row.band)
  return v
}
function remember88() {
  // Covered windows can miss render frames while sampling continues in SQLite.
  if (lastFrame88 !== null && s.ts - lastFrame88 > 8) retries88 = 3
  if (lastFrame88 !== null && s.ts < lastFrame88) {
    requested88 = 0
    retries88 = 3
  }
  lastFrame88 = s.ts
  if (Array.isArray(s.archive88)) {
    loaded88 = true
    retries88 = 0
    const bands = new Map()
    if (Array.isArray(s.bands116)) for (const entry of s.bands116) {
      if (Array.isArray(entry) && Number.isSafeInteger(entry[0])) bands.set(entry[0], checkedBand116(entry[1]))
    }
    for (const [t, ...v] of s.archive88) {
      v.band = bands.get(t) || checkedBand116(buffer.get(t)?.band)
      history88.set(t, v)
    }
    for (const [t, v] of s.mirror88 || []) if (!transfers88.has(t)) transfers88.set(t, v)
    for (const [t, v] of s.transfers88 || []) {
      const old = transfers88.get(t)
      transfers88.set(t, old ? Array.from({ length: 9 }, (_, i) => v[i] ?? old[i]) : v)
    }
  } else if (retries88 && !s.portable && s.ts - requested88 > 12) {
    retries88--
    send('timeline88')
    requested88 = s.ts
  }
  if (s.transfer88) transfers88.set(...s.transfer88)
  for (const m of [history88, transfers88])
    for (const t of m.keys()) if (t < s.ts - 604800 || t > s.ts) m.delete(t)
  const o = buffer.get(s.ts)
  if (o) history88.set(s.ts, pack116(o))
  if (history88.size > 13500) {
    let bins = new Map()
    for (const t of history88.keys())
      if (t < s.ts - 3600) {
        let k = Math.floor(t / 60)
        bins.set(k, Math.max(t, bins.get(k) || 0))
      }
    for (const t of history88.keys())
      if (t < s.ts - 3600 && bins.get(Math.floor(t / 60)) !== t) history88.delete(t)
  }
}
function page88(direction) {
  const oldest = Math.min(s.ts, ...history88.keys(), ...buffer.keys())
  past88 = direction === 0 ? null : Math.min(s.ts, Math.max(oldest + 1, edge88() + direction * span83 * 60))
  if (past88 >= s.ts) past88 = null
  end84()
  render83()
}
function points88() {
  const end = edge88(), start = end - span83 * 60
  const oldest = Math.min(s.ts, ...history88.keys(), ...buffer.keys())
  $('earlier88').disabled = start <= oldest
  $('later88').disabled = $('now88').disabled = past88 == null
  $('period88').textContent =
    'Ends ' +
    new Date(end * 1000).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  return historyPoints(start, end)
}
function historyPoints(start, end) {
  const pairs = new Map()
  for (const [t, v] of history88) if (t >= start && t <= end) pairs.set(t, v)
  for (const [t, x] of buffer)
    if (t >= start && t <= end && !pairs.has(t))
      pairs.set(t, pack116(x))
  return [...pairs]
    .sort((a, b) => a[0] - b[0])
    .map(([t, [cpu, gpu, read, write, level, rx, tx, ram, used, guard, pressure]]) => {
      const m = memoryCapacity112({ram, continuity:{used,guard}})
      const io = Number.isFinite(read) && Number.isFinite(write) ? read + write : null
      const known = ['Normal','Elevated','Critical'].includes(pressure) ? pressure : 'Unknown'
      return [t, [cpu, gpu, io, level, rx, tx, m.percent], {m, pressure:known}]
    })
}
function downloadHistory88() {
  const pct106 = (v, t) =>
    t > 0 && v != null ? (v < t ? Math.min(99.99, (100 * v) / t) : 100).toFixed(2) + '%' : '—'
  const rows = [...transfers88].sort((a, b) => b[0] - a[0])
  const list = $('log88')
  if (!list.open) return
  const end = s.ts - $('day88').value * 86400
  const filter = rows.filter(([t]) => t <= end && t > end - 86400)
  const data = filter
    .map(
      ([t, [n, sz, v, total, speed, ds, dt, gp, dp]]) =>
        '<tr><td>' +
        esc(new Date(t * 1000).toLocaleString()) +
        '</td><td>' +
        esc(n) +
        '</td><td>' +
        esc(n ? bytes(sz) : '—') +
        '</td><td>' +
        esc(speed === null ? '—' : rate(speed)) +
        '</td><td>' +
        esc(pct106(v, total)) +
        '</td><td>' +
        esc(pct106(ds, dt)) +
        '</td><td>' +
        esc(gp == null ? '—' : bytes(gp)) +
        '</td><td>' +
        esc(dp == null ? '—' : bytes(dp)) +
        '</td></tr>',
    )
    .join('')
  const box = $('entries88')
  if (box.scrollTop > 0 && box.dataset.day === $('day88').value) return
  box.dataset.day = $('day88').value
  mount84(
    'entries88',
    data
      ? '<table><thead><tr><th>Time</th><th>Partials</th><th>On disk</th><th>Growth</th><th>GLM checked</th><th>DeepSeek checked</th><th>GLM partial</th><th>DeepSeek partial</th></tr></thead><tbody>' +
          data +
          '</tbody></table>'
      : '<p>No observations in this interval.</p>',
  )
}
