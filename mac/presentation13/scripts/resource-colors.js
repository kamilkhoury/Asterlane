// A utilization band is a display hint. Only the calibrated incident engine
// decides whether a sustained condition needs intervention.
const channels115 = ['cpu','gpu','disk','level','physicalRx','physicalTx','memory']
const tones115 = {
  normal: 'var(--ok101)', watch: 'var(--warm101)', high: 'var(--hot101)',
  activity: 'var(--info102)', unknown: 'var(--note102)',
}
const cue115 = (state, label) => ({ state, label, tone: tones115[state] })
const absent115 = cue115('unknown', 'No assessment')
const activity115 = cue115('activity', 'Activity only')
const directions115 = /^(physical|lan|wifi)(Rx|Tx)$/
const compute115 = /^(cpu|gpu|core\d+|gpu\d+|engine)$/

function volume115(total, free, fresh) {
  if (!fresh || !current85() || !Number.isFinite(total) || total <= 0 ||
      !Number.isFinite(free) || free < 0 || free > total) return absent115
  // Follow the default capacity policy per share, never the host's custom reserve.
  const watch = Math.min(total, Math.max(5e9, Math.min(50e9, .1 * total), .05 * total))
  return free < watch / 2 ? cue115('high', 'Very low free space')
    : free < watch ? cue115('watch', 'Low free space') : cue115('normal', 'Space available')
}

function load115(v, watch, high, max) {
  if (![v,watch,high,max].every(Number.isFinite) || v < 0 || watch <= 0 ||
      high <= watch || max < high || v > max) return absent115
  return v >= high ? cue115('high', 'High load')
    : v >= watch ? cue115('watch', 'Elevated load') : cue115('normal', 'Below watch')
}

function link115(key, v, c) {
  const [,band,direction] = key.match(directions115)
  if (s[key] !== v || v < 0) return absent115
  const names = band === 'physical' ? [...new Set([...(s.radio?.groups?.lan || []),
    ...(s.radio?.groups?.wifi || [])])] : s.radio?.groups?.[band] || []
  const active = names.filter(n => ['up','active'].includes(s.radio?.adapters?.[n]?.[1]))
  const name = active[0]
  const r = band === 'physical' ? c.resources?.network : c.devices?.find(d => d.id === 'link:' + name)
  const age = Date.now() / 1000 - s.radio?.stamp
  if (!r || !(age >= -2 && age <= 120) || r.unit !== 'B/s' || r.state === 'unknown' ||
      !Number.isFinite(r.value) || r.basis === 'Rate disagreement') return absent115
  if (active.length === 0) return absent115
  if (active.length !== 1 || band === 'wifi' || !r.capacity) return activity115
  const cap = s.radio.adapters[name][2] * 125000
  const rates = s.links?.[name]
  if (!Array.isArray(rates) || rates.length !== 2 || r.capacity !== cap || !(s.radio.groups.lan || []).includes(name) ||
      rates?.[direction === 'Rx' ? 0 : 1] !== v || Math.max(...rates) !== r.value ||
      v > cap * 1.05) return absent115
  return load115(Math.min(v, cap), cap * .8, cap * .9, cap)
}

function liveSignal115(key, v) {
  if (!current85()) return absent115
  if (key === 'memory') {
    const m = memorySignal114(memoryCapacity112(s), s.pressure, true)
    return cue115(m.state === 'critical' ? 'high' : m.state, m.reason)
  }
  if (!Number.isFinite(v) && key !== 'thermal') return absent115
  const c = s.calibration124
  if (!c || c.ts !== s.ts || (c.schema != null && c.schema !== 1)) return absent115
  if (directions115.test(key)) return link115(key, v, c)
  const id = ({level:'battery', net:'battery', ssd:'storage', engine:'gpu',
    read:'disk', write:'disk'})[key] || key
  const r = c.resources?.[id] || c.devices?.find(d => d.id === id)
  if (!r) return compute115.test(key) || keys124.includes(id) || id === 'storage' ||
    id === 'thermal' ? absent115 : activity115
  const age = Date.now() / 1000 - r.at
  const ttl = id === 'battery' ? 100 : id.startsWith('gpu') ? 20
    : r.group === 'NAS' ? 90 : 17
  if (r.id !== id || !Object.hasOwn(colors124,r.state) || r.state === 'unknown' ||
      r.value == null || !Number.isFinite(r.at) || age < -2 || age > ttl ||
      r.basis === 'Rate disagreement') return absent115
  if (compute115.test(key)) {
    if (r.unit !== '%' || r.capacity !== 100 || !Number.isFinite(r.value) ||
        (key !== 'engine' && Math.abs(v - r.value) > .51)) return absent115
    const band = load115(v, r.watch, r.high, 100)
    if (key === 'engine' || band.state === 'unknown') return band
    return r.state === 'critical' ? cue115('high', 'Critical contention')
      : r.state === 'warning' && band.state !== 'high' ? cue115('watch','Contention') : band
  }
  if (id === 'battery') {
    if (r.unit !== '%' || r.value !== s.power?.level || r.value < 0 || r.value > 100 ||
        (key === 'net' ? v !== s.power.net : v !== r.value)) return absent115
    if (key === 'net' && batteryFlow109(s.power).conflict) return absent115
    if (key === 'net' && r.state === 'normal' && v < -1)
      return s.power.ac === true ? cue115('watch','Drawing from battery on AC') : activity115
  } else if (id === 'storage') {
    if (r.unit !== 'B' || v !== r.value || !(r.capacity > 0) || v < 0 || v > r.capacity) return absent115
  } else if (id === 'thermal') {
    if (v !== r.value) return absent115
  } else if (r.unit === 'B/s') {
    if (v < 0 || (key === 'read' || key === 'write' ? s[key] !== v : r.value !== v)) return absent115
    if (r.state === 'normal' || r.state === 'productive') {
      if (r.capacity) return load115(v, r.watch, r.high, r.capacity)
      return r.state === 'productive' ? cue115('activity','Elevated activity') : activity115
    }
  } else return activity115
  const state = {normal:'normal',productive:'activity',warning:'watch',critical:'high'}[r.state]
  return cue115(state, {normal:'Normal',activity:'Active',watch:'Watch',high:'Critical'}[state])
}

// Only identifiers cross the archive boundary. Colors and labels belong to this renderer.
const recordedKeys116 = ['cpu','gpu','read','write','disk','level','net','ssd',
  'physicalRx','physicalTx','lanRx','lanTx','wifiRx','wifiTx']
const recordedCues116 = [
  absent115, cue115('normal','Below watch'), cue115('watch','Elevated load'),
  cue115('high','High load'), cue115('watch','Contention'), cue115('high','Critical contention'),
  activity115, cue115('activity','Elevated activity'), cue115('normal','Normal'),
  cue115('activity','Active'), cue115('watch','Watch'), cue115('high','Critical'),
  cue115('watch','Drawing from battery on AC'),
]
function checkedBand116(band) {
  if (!Array.isArray(band) || band.length !== 3 || band[0] !== 1 ||
      typeof band[1] !== 'string' || !/^[0-9abc]{14}$/.test(band[1]) ||
      !Array.isArray(band[2]) || band[2].length !== 12 ||
      !band[2].every(v => v === null || (Number.isFinite(v) && v >= 0))) return null
  return band
}

let series116, seriesSource116, overlap116 = null
function seriesRow116(at) {
  // History can change range independently of the latest live sample.
  if (seriesSource116 !== s.history) {
    seriesSource116 = s.history
    series116 = new Map(s.history)
    for (const points of Object.values(s.history130?.points || {}))
      for (const [t, row] of points) if (!series116.has(t)) series116.set(t, row)
  }
  return series116?.get(at)
}
function restoreRecent116() {
  // The history selector is decimated. Its resolution must not dictate compact charts.
  // The first post-update sample may have measured historical rates but no
  // fresh worker deltas. Keep overlap measurements out of live controls.
  if (overlap116 && overlap116[0] !== s.ts) {
    const [t,row] = overlap116
    if (t < s.ts && t >= s.ts - 3600) {
      buffer.set(t,row)
      history88.set(t,pack116(row))
    }
    overlap116 = null
  }
  if (!Array.isArray(s.recent116)) return
  for (const pair of s.recent116.slice(-3601)) {
    if (!Array.isArray(pair)) continue
    const [t, row] = pair
    if (!Number.isSafeInteger(t) || t > s.ts || t < s.ts - 3600 ||
        !row || typeof row !== 'object' || Array.isArray(row)) continue
    if (t < s.ts) {
      buffer.set(t, row)
      // A late overlap repair can arrive after the initial archive snapshot.
      if (!Array.isArray(s.archive88)) history88.set(t,pack116(row))
    } else if (row.overlap === true) overlap116 = pair
  }
}

const diskValue116 = (read, write) =>
  Number.isFinite(read) && Number.isFinite(write) ? read + write : null

function rememberSignals115() {
  const row = buffer.get(s.ts)
  if (!row) return
  // Older collectors supply no codes. Keep their in-session grades without guessing
  // anything about past sessions or replacing the current freshness checks.
  row.band = checkedBand116(s.band)
  if (s.band == null) {
    const codes = recordedKeys116.map(key => {
      const v = key === 'disk' ? diskValue116(row.read, row.write) : row[key]
      if (!Number.isFinite(v)) return '0'
      const cue = liveSignal115(key, v)
      const i = recordedCues116.findIndex(c => c.state === cue.state && c.label === cue.label)
      return Math.max(0,i).toString(16)
    })
    row.band = [1,codes.join(''),Array(12).fill(null)]
  }
  const packed = history88.get(s.ts)
  if (packed) packed.band = row.band
  recordPressure116()
}

const packedKeys116 = ['cpu','gpu','read','write','level','physicalRx','physicalTx']
function recordedBand116(key, value, at) {
  const row = buffer.get(at) || seriesRow116(at)
  const ref = key === 'disk' ? diskValue116(row?.read, row?.write) : row?.[key]
  if (Number.isFinite(ref)) return ref === value ? checkedBand116(row.band) : null
  const packed = history88.get(at)
  if (!packed) return null
  const v = key === 'disk' ? diskValue116(packed[2], packed[3]) : packed[packedKeys116.indexOf(key)]
  return v === value ? packed.band : null
}

function recordedNote116(key, value, at) {
  if (at === s.ts || !Number.isFinite(value)) return ''
  const row = buffer.get(at) || seriesRow116(at)
  const source = row?.passive ? ' · Delayed cycle · CPU and RAM only' : row?.handoff ? ' · Update sampler' : row?.overlap ? ' · Update overlap' : ''
  const band = recordedBand116(key, value, at)
  if (!band || !['cpu','gpu'].includes(key)) return source
  const i = key === 'cpu' ? 0 : 2
  const watch = band[2][i], high = band[2][i+1]
  return source + (watch > 0 && high > watch && high <= 100
    ? ' · Recorded watch ' + watch + '%, high ' + high + '%' : '')
}

function signal115(key, value, at = s.ts) {
  if (key === 'ramUsed') {
    const recent = buffer.get(at)
    const row = recent?.ramUsed === value || at === s.ts ? recent : seriesRow116(at)
    if (!row || !Number.isFinite(value) || row.ramUsed !== value) return absent115
    const m = memoryCapacity112({ram:row.ram,continuity:{used:value,guard:row.ramGuard}})
    return memoryCue115([at,null,{m,pressure:row.pressure}])
  }
  if (at === s.ts) return liveSignal115(key, value)
  if (!Number.isFinite(value) || !Number.isSafeInteger(at) || at > s.ts || at < s.ts - 604800) return absent115
  const index = recordedKeys116.indexOf(key)
  if (index < 0) return activity115
  const band = recordedBand116(key, value, at)
  return band ? recordedCues116[parseInt(band[1][index],16)] : absent115
}

// Encode changes in one horizontal paint server. Bound complexity by the
// available columns, retaining the highest measured band within each pixel.
function paint115(id, key, points, x, assess) {
  const priority = {unknown:0,activity:1,normal:2,watch:3,high:4}
  const changes = []
  let column, state
  function commit() {
    if (state && state !== changes.at(-1)?.state) changes.push({column, state})
  }
  for (const point of points) {
    const [t,v] = point
    if (!Number.isFinite(v)) continue
    const pos = Math.round(x(t))
    if (!Number.isFinite(pos)) continue
    const next = (assess ? assess(point) : signal115(key,v,t)).state
    if (column !== pos) {
      commit()
      column = pos
      state = next
    } else if (priority[next] > priority[state]) state = next
  }
  commit()
  const end = Math.max(1, column || 0)
  const stop = (pos, band) => '<stop offset="' + Math.max(0,Math.min(1,pos / end)).toFixed(6) +
    '" stop-color="' + tones115[band] + '"/>'
  let stops = stop(0,changes[0]?.state || 'unknown')
  for (let i=1; i<changes.length; i++) {
    const at = changes[i].column
    stops += stop(at - 1, changes[i-1].state) + stop(at, changes[i].state)
  }
  stops += stop(end, state || 'unknown')
  return {defs:'<defs><linearGradient id="' + esc(id) + '" gradientUnits="userSpaceOnUse" x1="0" x2="' +
    end + '" y1="0" y2="0">' + stops + '</linearGradient></defs>', stroke:'url(#' + esc(id) + ')'}
}

