const trail111 = [],
  keys124 = ['cpu', 'gpu', 'disk', 'battery', 'network']
const colors124 = {
  normal: ['#14675e', 'var(--ok101)', 'mint'],
  productive: ['#225ca1', 'var(--info102)', 'blue'],
  warning: ['#90510a', 'var(--warm101)', 'amber'],
  critical: ['#ab2f2c', 'var(--hot101)', 'red'],
  unknown: ['#506569', 'var(--note102)', 'mut'],
}
function calibration124() {
  return calibrationFrame13(s, !!s && current85())
}
function reading124(key) {
  const c = calibration124()
  return c?.resources?.[key] || c?.devices?.find((d) => d.id === key)
}
function state124(key) {
  const r = reading124(key)
  return r && Object.hasOwn(colors124, r.state) ? r.state : 'unknown'
}
const tone124 = (key, index = 1) => colors124[state124(key)][index]
const distress124 = (k) => ['warning', 'critical'].includes(state124(k))
function format124(x, unit) {
  if (typeof x === 'string') return x
  if (!Number.isFinite(x)) return '—'
  return unit === 'B/s'
    ? rate52(x)
    : unit === 'B'
      ? spaceGB(x)
      : x.toLocaleString(undefined, { maximumFractionDigits: 1 }) +
        (unit === '%' ? '%' : unit ? ' ' + unit : '')
}
function baselineView123() {
  const c = calibration124(),
    box = $('base123'),
    sel = $('pick124')
  if (!$('scales124').open) return
  $('route123').textContent = c
    ? 'Live calibration · ' +
      c.profile +
      ' · ' +
      stamp(c.ts) +
      (c.persisted === false ? ' · Session only' : '')
    : 'Calibration unavailable · waiting for a fresh sample'
  const rows = c ? [...Object.values(c.resources || {}), ...(c.devices || [])] : []
  const key = JSON.stringify(rows.map((r) => [r.id, r.label, r.group]))
  if (sel.dataset.key !== key) {
    const before = sel.value
    sel.replaceChildren(
      ...rows.map((r) => new Option((r.group ? r.group + ' · ' : '') + (r.label || r.id), r.id)),
    )
    sel.dataset.key = key
    if (rows.some((r) => r.id === before)) sel.value = before
  }
  sel.disabled = !rows.length
  const r = rows.find((r) => r.id === sel.value)
  if (!r) {
    box.replaceChildren()
    delete box.dataset.render
    return
  }
  const fmt = (v) => esc(format124(v, r.unit)),
    state = state124(r.id)
  const band = signal115(r.id, r.value)
  const effective = r.id === 'storage' ? '&lt; ' : r.id === 'battery' ? '≤ ' : '≥ '
  const data = [
    ['Median', r.baseline],
    ['95th percentile', r.p95],
    ['Peak', r.peak],
    ['Watch', r.watch],
    ['High', r.high],
    ['Capacity', r.capacity],
  ]
  const metrics = data
    .map(
      ([k, v], i) =>
        '<div>' +
        k +
        '<b>' +
        ((i === 3 || i === 4) && Number.isFinite(v) ? effective : '') +
        fmt(v) +
        '</b></div>',
    )
    .join('')
  const latency = ['read', 'write']
    .map((k) =>
      Number.isFinite(r[k + 'Ms'])
        ? '<div>' +
          k.charAt(0).toUpperCase() +
          k.slice(1) +
          ' delay<b>' +
          esc(format124(r[k + 'Ms'], 'ms')) +
          '</b></div><div>Watch delay<b>' +
          esc(format124(r[k + 'WatchMs'], 'ms')) +
          '</b></div>'
        : '',
    )
    .join('')
  const hi = Math.max(...[r.value, r.peak, r.high, r.watch, r.p95, r.capacity].filter(Number.isFinite))
  const gauge =
    Number.isFinite(r.value) && hi > 0
      ? '<div class="gauge124" aria-hidden="true"><i style="width:' +
        cap84((100 * r.value) / hi) +
        '%"></i>' +
        [r.watch, r.high]
          .filter(Number.isFinite)
          .map((v) => '<em style="left:' + cap84((100 * v) / hi) + '%"></em>')
          .join('') +
        '</div>'
      : ''
  mount84(
    'base123',
    '<div style="--ink124:' +
      band.tone +
      '"><div class="spread"><strong>' +
      fmt(r.value) +
      '</strong><b>' +
      esc(band.label + ' · ' + state) +
      ' · ' +
      esc(r.confidence || 'unknown') +
      ' confidence</b></div>' +
      gauge +
      '<p>' +
      esc(r.reason || 'No current assessment') +
      '</p><div class="cells124">' +
      metrics +
      latency +
      '</div><p>' +
      esc(r.source || 'Source unavailable') +
      ' · ' +
      esc(r.count ?? '—') +
      ' prior samples' +
      (r.at ? ' · ' + esc(stamp(r.at)) : '') +
      '</p>' +
      esc(r.basis || '') +
      '</div>',
  )
}
function color123(rows) {
  if (!s) return
  const live = current85() && past88 == null && cursor83 === null
  rows.forEach((row, i) => {
    const n = live ? state124(keys124[i] || 'memory') : 'unknown'
    if (n === 'unknown') {
      delete row.dataset.load123
      return
    }
    row.dataset.load123 = n

  })
}
