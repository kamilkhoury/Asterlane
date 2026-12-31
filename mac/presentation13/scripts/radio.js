let windowRF = null,
  lastRF = '',
  inspectionRF = null,
  extentRF = null
const mhzRF = (x) => num(x / 1e6, 6, ' MHz')
function readRF(manual = true) {
  const b = windowRF
  if (!b) return
  previewRF = false
  const i = +$('binRF').value, t = +$('timeRF').value, row = b.rows[t]
  if (!row || !Number.isInteger(i) || i < 0 || i >= row[1].length) return
  const lo = b.lo + i * b.block * b.step, hi = Math.min(b.hi, lo + b.block * b.step)
  if (manual) inspectionRF = {time:row[0], hz:(lo+hi)/2, file:s.spectrum10?.file}
  $('followRF').setAttribute('aria-pressed', String(!inspectionRF))
  const label = mhzRF(lo) + ' – ' + mhzRF(hi)
  $('binRF').setAttribute('aria-valuetext', label)
  $('timeRF').setAttribute('aria-valuetext', row[0])
  $('readoutRF').textContent = (inspectionRF ? 'Pinned' : 'Following peak') + ' · ' + row[0] + ' · ' + label + ' · ' +
    (Number.isFinite(row[1][i]) ? row[1][i] + ' dB reported' : 'No measurement')
  const cross = $('cursorRF')
  cross.hidden = false
  cross.style.left = 100 * (i + .5) / row[1].length + '%'
  cross.style.top = 100 * (t + .5) / b.rows.length + '%'
}
function followRF() {
  inspectionRF = null
  lastRF = ''
  paintRF()
}
// Hover is transient and never changes the selected sweep or peak tracking.
let previewRF = false
function locateRF(event, pin) {
  const b = windowRF
  if (!b || (!pin && (inspectionRF || event.pointerType === 'touch'))) return
  const box = $('waterRF').getBoundingClientRect()
  if (!box.width || !box.height) return
  const cell = (value, n) => Math.max(0, Math.min(n - 1, Math.floor(value * n)))
  const i = cell((event.clientX - box.left) / box.width, b.rows[0][1].length)
  const t = cell((event.clientY - box.top) / box.height, b.rows.length)
  if (pin) {
    $('binRF').value = i
    $('timeRF').value = t
    readRF()
    return
  }
  if (previewRF && previewRF.i === i && previewRF.t === t) return
  previewRF = { i, t }
  const lo = b.lo + i * b.block * b.step
  const level = b.rows[t][1][i]
  $('readoutRF').textContent = 'Preview · ' + b.rows[t][0] + ' · ' + mhzRF(lo) + ' to ' +
    mhzRF(Math.min(b.hi, lo + b.block * b.step)) + ' · ' +
    (Number.isFinite(level) ? level + ' dB reported' : 'No measurement')
  $('cursorRF').style.left = 100 * (i + .5) / b.rows[t][1].length + '%'
  $('cursorRF').style.top = 100 * (t + .5) / b.rows.length + '%'
}
$('waterRF').onpointermove = event => locateRF(event, false)
$('waterRF').onclick = event => locateRF(event, true)
$('waterRF').onpointerleave = $('waterRF').onpointercancel = () => {
  if (previewRF) readRF(false)
}
$('plotRF').addEventListener('keydown', event => {
  if (!windowRF) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    followRF()
  } else if (event.key === 'Enter' && event.target.type === 'range') {
    event.preventDefault()
    if (!$('cursorRF').hidden) readRF()
  }
})
function validBandRF(b) {
  return b && [b.lo,b.hi,b.step,b.block].every(Number.isFinite) && b.lo < b.hi && b.step > 0 &&
    Number.isSafeInteger(b.block) && b.block > 0 && Array.isArray(b.rows) &&
    b.rows.length && b.rows.length <= 40 && b.rows.every(r => Array.isArray(r) && typeof r[0] === 'string' &&
      Array.isArray(r[1]) && r[1].length > 0 && r[1].length <= 240 && r[1].length === b.rows[0][1].length &&
      Number.isSafeInteger(r[2]) && r[2] >= 0 && Math.floor(r[2] / b.block) < r[1].length && Number.isFinite(r[3]))
}
function paintRF() {
  const rf = s.spectrum10 || {},
    bands = Array.isArray(rf.bands) ? rf.bands.filter(validBandRF) : [],
    radio = s.radio10 || {},
    items = radio.items || [],
    w = s.radio?.wifi || {},
    sel = $('rangeRF')
  $('scanRF').disabled = !!s.portable || !s.radio10
  $('fileRF').disabled = !!s.portable || !s.spectrum10
  $('clearRF').hidden = !rf.file && !rf.error
  sel.hidden = !bands.length
  const wifi = w.signal < 0 && fresh95(s.radio?.stamp, 120)
  set96(
    'sourcesRF',
    '<div class="gridRF">' +
      [
        [
          'Wi-Fi · connected link',
          wifi ? w.signal + ' dBm' : 'Unavailable',
          wifi
            ? 'Channel ' + w.channel + ' · Noise ' + (w.noise < 0 ? w.noise + ' dBm' : 'unknown')
            : 'No current link measurement',
        ],
        ['Bluetooth LE', Array.isArray(radio.items) ? items.length + ' observed' : 'Unavailable', radio.state || 'Native Mac required'],
        [
          'Spectrum receiver',
          rf.file && !rf.error ? bands.length + (bands.length === 1 ? ' window' : ' windows') : 'Unavailable',
          rf.error ? 'File unavailable' : rf.file || 'No export attached',
        ],
      ]
        .map(
          ([name, v, h]) =>
            '<div><span class="sub10">' +
            name +
            '</span><strong>' +
            esc(v) +
            '</strong><span class="sub10">' +
            esc(h) +
            '</span></div>',
        )
        .join('') +
      '</div>',
  )
  set96(
    'btRF',
    items.length
      ? table53(
          ['Advertised name', 'RSSI', 'Service IDs', 'Seen'],
          items.map((x) => [
            x.name,
            x.level === 127 ? '—' : x.level + ' dBm',
            (x.services || []).join(', ') || 'Unknown',
            stamp(x.ts),
          ]),
        )
      : '<p>No recent Bluetooth advertisements. Start a short scan to check for nearby devices.</p>',
  )
  const options = bands
    .map(
      (b) =>
        '<option value="' +
        [b.lo, b.hi, b.step].join('/') +
        '">' +
        mhzRF(b.lo) +
        ' – ' +
        mhzRF(b.hi) +
        '</option>',
    )
    .join('')
  if (sel._options !== options) {
    let old = sel.value
    sel.innerHTML = options
    sel._options = options
    if ([...sel.options].some((o) => o.value === old)) sel.value = old
  }
  const b = (windowRF = bands[sel.selectedIndex])
  $('plotRF').hidden = !b
  if (!b) {
    previewRF = false
    lastRF = ''
    $('infoRF').textContent = rf.error
      ? 'Cannot read that file.'
      : rf.file
        ? 'No valid sweeps in the latest 2 MiB.'
        : 'The built-in radios do not provide a broadband spectrum. Connect a receiver through its CSV export.'
    return
  }
  const row = b.rows.at(-1),
    c = $('waterRF'),
    density = Math.min(2, devicePixelRatio || 1),
    width = Math.max(240, Math.min(2400, Math.round(c.clientWidth * density))),
    height = Math.max(80, Math.min(640, Math.round(c.clientHeight * density))),
    key = JSON.stringify([b,rf.file,width,height,$('lockRF').checked])
  $('infoRF').textContent =
    'File updated ' +
    new Date(rf.at * 1000).toLocaleString() +
    ' · ' +
    (fresh95(rf.at, 45) ? 'Recent file' : 'Historical file') +
    ' · Last sweep ' +
    row[0] +
    ' · Peak near ' +
    mhzRF(b.lo + row[2] * b.step) +
    ' · ' +
    row[3] +
    ' dB · ' +
    rf.bad +
    ' skipped rows'
  if (key === lastRF) return
  lastRF = key
  previewRF = false
  c.width = width
  c.height = height
  const ctx = c.getContext('2d'),
    values = b.rows.flatMap((a) => a[1]).filter(Number.isFinite)
  if (!extentRF || !$('lockRF').checked) extentRF = values.length ? [Math.min(...values), Math.max(...values)] : null
  const [lo,hi] = extentRF || [0, 0],

    n = row[1].length
  const dx = c.width / n,
    dy = c.height / b.rows.length
  b.rows.forEach((a, y) =>
    a[1].forEach((v, x) => {
      ctx.fillStyle =
        !Number.isFinite(v) ? '#808080' : 'rgb(' +
        [27, 37, 41]
          .map((start, i) =>
            Math.round(start + (([131, 226, 210][i] - start) * Math.min(1,Math.max(0,(v - lo) / Math.max(0.01, hi - lo))))),
          )
          .join(',') +
        ')'
      ctx.fillRect(x * dx, y * dy, Math.ceil(dx), Math.ceil(dy))
    }),
  )
  $('lowRF').textContent = mhzRF(b.lo)
  $('highRF').textContent = mhzRF(b.hi)
  $('scaleRF').textContent = !values.length ? 'No measured bins' : ($('lockRF').checked ? 'Locked' : 'Relative') + ' · ' + lo + ' to ' + hi + ' dB · ' + b.rows.length + ' sweeps'
  $('binRF').max = n - 1
  $('timeRF').max = b.rows.length - 1
  if (inspectionRF) {
    const {time, hz, file} = inspectionRF
    const t = b.rows.findIndex((r) => r[0] === time)
    const i = Math.floor((hz - b.lo) / (b.block * b.step))
    if (t < 0 || i < 0 || i >= n || file !== rf.file || b.rows.findLastIndex((r) => r[0] === time) !== t) {
      $('cursorRF').hidden = true
      $('readoutRF').textContent = 'Selection expired or ambiguous · ' + time + ' · ' + mhzRF(hz) + ' · Choose a new point or follow peak.'
      return
    }
    $('timeRF').value = t
    $('binRF').value = i
  } else {
    $('timeRF').value = b.rows.length - 1
    $('binRF').value = Math.floor(row[2] / b.block)
  }
  readRF(false)
}

new ResizeObserver(() => {
  if (windowRF && tab === 'radio' && $('waterRF').clientWidth)
    requestAnimationFrame(() => { if (tab === 'radio') paintRF() })
}).observe($('waterRF'))
