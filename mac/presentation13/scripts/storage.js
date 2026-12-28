const names95 = () => [
  'Local storage',
  ...Array.from(new Set([...Object.keys(s.nas || {}), ...Object.keys(s.share95 || {})])).sort((a, b) =>
    a.localeCompare(b, 'en', { numeric: true }),
  ),
]
const fresh95 = (t, n = 40) =>
  Number.isFinite(t) && s.ts - t >= -5 && s.ts - t <= n && Math.abs(Date.now() / 1000 - s.ts) < 45
const mountedCount95 = () =>
  (s.share95 || s.nas) && fresh95(s.nasStamp, 90) ? names95().length - 1 : 'Unknown'
const display95 = (n) => esc(n.replace(/^Drive(\d+)$/, 'Drive $1'))
const rate95 = (x) => (x < 0 ? '—' : rate(x, true))
// All split figures must come from one diskutil snapshot. Host disk_usage.used
// also includes the other APFS volumes and container overhead.
function apfs95() {
  const c = s.storageCheck
  if (s.portable || !c || !fresh95(c.at, 90) || c.match !== true || c.total !== s.local[0]) return null
  const { total, free, used, observed } = c
  if (
    ![total, free, used, observed].every(Number.isSafeInteger) ||
    total <= 0 || free < 0 || used < 0 || used > total - free ||
    observed < 0 || observed > total || Math.abs(free - observed) > 64 * 1024 ** 2
  ) return null
  return { at: c.at, free, used, other: total - free - used }
}
const points95 = new Map()
const seriesKey95 = (x) => x.m.identity || x.name
function paths95(m) {
  if (!m.paths?.length) return ''
  return (
    '<h2>' + (m.paths.length > 1 ? 'Mount paths · one share' : 'Mount path') + '</h2>' +
    details(m.paths.map((p, i) => [
      (i ? 'Alias · ' : 'Selected · ') + p.path,
      fresh95(p.at, 60) && Number.isFinite(p.free)
        ? spaceGB(p.free) + ' free · ' + stamp(p.at)
        : 'Reading unavailable',
    ]))
  )
}
function disk95(name) {
  const local = name === 'Local storage',
    a = local ? s.local : s.nas?.[name],
    m = local ? { at: s.ts } : s.share95?.[name] || { at: s.nasStamp }
  const q = s.fabric?.sensors?.devices?.find(
    (x) => m.host && m.volume && x.name === m.host && x.feed && !x.failed && fresh95(x.ts, 60),
  )
  const io = q?.volumeIO?.[m.volume],
    temp = Object.entries(q?.sensors || {}).find(([k]) => k.endsWith(' · ' + m.volume + ' · Composite'))?.[1]
  const [total, free] = a || [],
    ok =
      Number.isFinite(total) &&
      total > 0 &&
      Number.isFinite(free) &&
      free >= 0 &&
      free <= total &&
      fresh95(m.at, 60)
  const used = ok && Number.isFinite(m.used) && m.used >= 0 && m.used <= total - free ? m.used : null
  return {
    local,
    name,
    ok,
    total,
    free,
    used,
    m,
    temp,
    io,
    at: local ? s.ts : io ? q?.ts : null,
    r: local ? s.read : io?.read,
    w: local ? s.write : io?.write,
  }
}
function capacity115({local, total, free, ok}) {
  return local ? signal115('storage', ok ? free : null) : volume115(total, free, ok && current85())
}
function drives() {
  return names95()
    .map((name) => {
      const disk = disk95(name),
        { total, free, m, temp, ok, local, r, w, at, io } = disk,
        signal = capacity115(disk),
        v = ok ? 100 * (1 - free / total) : 0
      const pct = ok
        ? (v > 0 && v < 0.05 ? '&lt;0.1' : v < 100 && v >= 99.95 ? '&gt;99.9' : num(v, 1)) + '%'
        : '—'
      const arc =
        v === 0
          ? ''
          : '<circle fill="none" cx="56" cy="56" r="49" stroke="' + signal.tone + '" stroke-width="10" stroke-linecap="' +
            'butt' +
            '" transform="rotate(-90 56 56)" stroke-dasharray="' +
            v * Math.PI * 0.98 +
            ' 310"/>'
      const active = name === selectedVol && tab === 'storage'
      return (
        '<article data-volume="' +
        esc(name) +
        '" data-capacity="' + signal.state + '" title="' + esc(signal.label) +
        '" class="volume95' +
        (ok ? '' : ' unavailable101') +
        (local ? '' : ' remote97') +
        (active ? ' chosen95' : '') +
        '" aria-pressed="' +
        active +
        '"><div class="face95"><div><h2 data-art="' +
        (local ? 'storage' : 'network') +
        '">' +
        display95(name) +
        '</h2><strong class="free97">' +
        (ok ? spaceGB(free) + ' <small>free</small>' : 'Unavailable') +
        '</strong></div><div class="orb97"><svg class="dial84" aria-hidden="true" viewBox="0 0 112 112" fill="none"><circle fill="none" cx="56" cy="56" r="49" stroke="#d9dcd4" stroke-width="10"/>' +
        arc +
        '</svg><span>' +
        pct +
        '<em>' +
        (ok ? 'occupied' : 'no data') +
        '</em></span></div></div><div class="rail97"><i style="background:' + signal.tone + ';width:' +
        v +
        '%"></i></div><div class="base97"><span>' +
        (ok ? spaceGB(total) + ' total' : 'Check connection') +
        '</span><span>' +
        (ok && Number.isFinite(temp)
          ? num(temp, 1, ' °C')
          : local
            ? 'Local'
            : esc(m.kind?.toUpperCase() || 'Share')) +
        '</span><span>' +
        (ok ? stamp(m.at) : 'Stale or missing') +
        '</span></div><div class="io97" title="' +
        (local ? 'All host disks' : 'Volume I/O') +
        ' · ' +
        (at ? stamp(at) : 'Not reported') +
        '"><span><b>Read</b> ' +
        (ok ? rate95(r) : '—') +
        '</span><span><b>Write</b> ' +
        (ok ? rate95(w) : '—') +
        '</span></div><div class="scope101"><span>' +
        (local
          ? 'Host disks'
          : esc((m.kind || 'Network').toUpperCase()) + (m.volume ? ' · ' + esc(m.volume) : '') +
            (m.paths?.length > 1 ? ' · ' + m.paths.length + ' paths' : '')) +
        '</span><span>' +
        (ok && Number.isFinite(at) && Number.isFinite(r)
          ? (io?.interval ? io.interval + ' s · ' : 'I/O · ') + stamp(at)
          : io
            ? 'Awaiting counter pair'
            : 'No fresh I/O feed') +
        '</span></div></article>'
      )
    })
    .join('')
}
function volumePlan() {
  const x = disk95(selectedVol),
    { total, free, used, ok, m, r, w, io, at, local } = x
  const n = $('copy42').valueAsNumber,
    reserve = s.continuity?.config?.disk,
    planned = Math.round(n * 1e9),
    reserved = Math.round(reserve * 1e9),
    left = free - planned - reserved
  const valid = ok && Number.isSafeInteger(planned) && n >= 0 && Number.isFinite(reserve) &&
    reserve >= 0 && Number.isSafeInteger(reserved) && Number.isSafeInteger(left)
  $('space42').textContent = !ok
    ? 'Capacity unavailable'
    : !valid
      ? 'Enter a valid size and reserve'
      : (left < 0 ? 'Short by ' : 'Remaining ') +
        (Math.abs(left) < 1e7 ? Math.abs(left).toLocaleString() + ' B' : spaceGB(Math.abs(left))) +
        ' after ' +
        reserve +
        ' GB planning reserve'
  $('space42').classList.toggle('over95', valid && left < 0)
  if (valid && left < 0) $('space42').textContent += ' · ' + (-left).toLocaleString() + ' bytes short'
  const apfs = local && ok ? apfs95() : null
  const observed = points95.get(seriesKey95(x)) || [],
    start = observed[0],
    delta = start && start[1] - free,
    span = start && m.at - start[0]
  const trend =
    span >= 300 &&
    delta > 1e8 &&
    observed.every((a, i) => !i || (a[1] <= observed[i - 1][1] && a[0] - observed[i - 1][0] <= 45))
  const time =
    trend && free > reserve * 1e9
      ? durationText(((free - reserve * 1e9) * span) / delta) + ' at recent pace'
      : 'No sustained decline measured'
  // Only the host trace can replay anonymous rates. Capacity forecasts and
  // mounted shares still require their own uninterrupted live observations.
  const history = local ? [...buffer]
    .filter(([t]) => t >= s.ts - 600 && t <= s.ts)
    .sort((a,b) => a[0] - b[0])
    .map(([t,row]) => [t,null,row.read,row.write,t]) : observed
  const graph = (idx, color) => {
    const xAt = t => 600 + t - s.ts
    const ink = local
      ? paint115('diskTrend' + idx, idx === 2 ? 'read' : 'write', history.map(a => [a[4], a[idx]]), xAt)
      : {defs: '', stroke: color}
    let d = '',
      last = 0
    const peak = Math.max(1, ...history.flatMap((a) => [a[2] || 0, a[3] || 0]))
    for (const a of history) {
      if (!Number.isFinite(a[idx]) || a[idx] < 0 || !a[4]) {
        last = 0
        continue
      }
      d += (last && a[4] > last && a[4] - last < 40 ? 'L' : 'M') + xAt(a[4]) + ' ' + (66 - (60 * a[idx]) / peak)
      last = a[4]
    }
    return (
      ink.defs + '<path d="' +
      d +
      '" style="stroke:' +
      ink.stroke +
      '" stroke-width="2" vector-effect="non-scaling-stroke" fill="none"/>'
    )
  }
  $('detail95').innerHTML = !ok
    ? '<p>' + display95(selectedVol) + ' · Capacity unavailable for this path.</p>' + paths95(m)
    : '<div class="grid95"><div><h2>' +
      display95(selectedVol) +
      ' · Capacity</h2>' +
      details([
        ...(local
          ? apfs
            ? [
                ['APFS snapshot', stamp(apfs.at)],
                ['Home volume used', spaceGB(apfs.used)],
                ['Other volumes & overhead', spaceGB(apfs.other)],
                ['Container free at check', spaceGB(apfs.free)],
              ]
            : [
                ['Occupied incl. overhead', spaceGB(total - free)],
                ['Volume split', 'Unavailable'],
              ]
          : [
              ['Used', spaceGB95(used)],
              ['Other volumes / unavailable', used == null ? '—' : spaceGB(total - free - used)],
            ]),
        ['Available bytes', free.toLocaleString('en-US')],
        ['Capacity signal', capacity115(x).label],
        ['Time to reserve', time],
      ]) +
      (valid
        ? '<div class="plan95" title="Occupied, planned copy, reserve, remaining">' +
          [total - free, Math.min(planned, Math.max(0, free - reserved)), Math.min(free, reserved)]
            .map((z) => '<i style="flex:0 0 ' + Math.min(100, (100 * z) / total) + '%"></i>')
            .join('') +
          '</div><div class="planKey95"><span>Occupied</span><span>Copy that fits</span><span>Reserve held</span><span>Remaining</span></div>'
        : '') +
      '</div><div><h2>' +
      (local ? 'All host disks' : m.host ? esc(m.host) + ' · ' + esc(m.volume) : 'Unmapped volume') +
      '</h2><div class="pair95"><span>Read ' +
      rate95(r) +
      '</span><span>Write ' +
      rate95(w) +
      '</span></div><svg viewBox="0 0 600 72" preserveAspectRatio="none" class="trace95">' +
      graph(2, 'var(--link102)') +
      graph(3, 'var(--info102)') +
      '</svg><small>Read solid · Write dashed · 10 min · shared peak ' +
      rate95(Math.max(...history.flatMap((a) => [a[2], a[3]]).filter(Number.isFinite))) +
      ' · ' +
      (at ? stamp(at) : 'No mapped counters') +
      (io?.interval ? ' · ' + io.interval + ' s average' : '') +
      '</small>' + paths95(m) + '</div></div>'
}
const spaceGB95 = (x) => (Number.isFinite(x) ? spaceGB(x) : '—')
function track95() {
  const cutoff = s.ts - 600
  for (const [key, points] of points95) {
    if (points.at(-1)[0] < cutoff) points95.delete(key)
  }
  for (const name of names95()) {
    const x = disk95(name)
    if (!x.ok) continue
    const key = seriesKey95(x)
    const a = points95.get(key) || []
    if (a.length && a.at(-1)[0] >= x.m.at) continue
    a.push([x.m.at, x.free, x.r, x.w, x.at])
    points95.set(key, a.filter((p) => p[0] >= cutoff).slice(-601))
  }
}
function traffic95() {
  const v = s.network90?.live || {},
    router = v.router || {},
    ips = v.profiles92?.interfaces || {}
  const conns = (v.rows || [])
    .filter((n) => Object.hasOwn(ips, n.ip))
    .flatMap((n) => n.sessions || [])
    .filter((x) => x[0] === 'NAS')
  const sum = (i) =>
    conns.length && conns.every((x) => Number.isFinite(x[i])) ? conns.reduce((a, x) => a + x[i], 0) : null
  const lines = [
    ['Ethernet', s.lanRx, s.lanTx, s.ts],
    ['Wi-Fi', s.wifiRx, s.wifiTx, s.ts],
    ['Bluetooth PAN', s.btRx, s.btTx, s.ts],
    ['NAS ↔ this host · TCP', sum(6), sum(5), v.nas],
    [
      'WAN · terminal',
      router.down == null ? null : router.down / 8,
      router.up == null ? null : router.up / 8,
      router.ts,
    ],
  ]
  let rows = lines.map(([label, a, b, t]) => [
    label,
    fresh95(t) ? rate95(a) : '—',
    fresh95(t) ? rate95(b) : '—',
    t ? stamp(t) + (fresh95(t) ? '' : ' · stale') : '—',
  ])
  const apps = v.apps91 || {}
  const active = (apps.rows || [])
    .filter((x) => x[5] > 0 || x[6] > 0)
    .sort((a, b) => b[5] + b[6] - a[5] - a[6])
    .slice(0, 6)
  return (
    '<div class="grid95"><div><h2>Traffic by path</h2>' +
    table53(['Scope', '↓ Receive', '↑ Send', 'Sample'], rows) +
    '<p>WAN covers the whole site. Interface rates include local traffic. These measurements overlap. A dash means unavailable.</p><button onclick="go(\'network\')">Network map ↗</button></div><div><h2>Active flows · this host</h2>' +
    (fresh95(apps.ts, 18) && active.length
      ? table53(
          ['Application', 'Path', '↓ Receive', '↑ Send'],
          active.map((x) => [x[1], x[10], rate95(x[5]), rate95(x[6])]),
        )
      : '<p>No recent app traffic reported.</p>') +
    '<button onclick="go(\'downloads\')">Downloads ↗</button></div></div>'
  )
}
