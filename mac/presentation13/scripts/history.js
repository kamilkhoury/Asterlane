let span83 = 15,
  cursor83 = null,
  frames83 = []
const labels83 = ['CPU', 'GPU', 'Disk I/O', 'Battery', 'Network', 'Memory']
const seriesIndex115 = i => i === 5 ? 6 : i
function memoryCue115(pair) {
  if (!pair?.[2]) return absent115
  const {m,pressure} = pair[2]
  const r = memorySignal114(m, pressure, pair[0] !== s.ts || current85())
  return cue115(r.state === 'critical' ? 'high' : r.state,r.reason)
}
const fmt83 = (v, i) => (!Number.isFinite(v) ? '—' : i === 2 || i === 4 ? rate52(v) : pc(v))
let gaps83 = []
function inGap83(t) {
  return gaps83.some(([a, b]) => t > a && t < b)
}
function coverage83() {
  let details = $('coverage83')
  if (!details) {
    details = document.createElement('details')
    details.id = 'coverage83'
    details.innerHTML = '<summary onclick="event.stopPropagation()"></summary><ul></ul>'
    $('ruler83').after(details)
  }
  const labels = [...labels83.slice(0, 4), 'Receive', 'Send', 'Memory']
  const rows = []
  let previous, missing
  gaps83 = []
  for (const [t, values] of frames83) {
    if (previous != null && traceGap85(previous, t)) {
      gaps83.push([previous, t])
      rows.push({start:previous, end:t, label:'No telemetry between samples'})
      missing = null
    }
    if (values.every(Number.isFinite)) missing = null
    else {
      const label = labels.filter((_, i) => !Number.isFinite(values[i])).join(', ') + ' unavailable'
      if (missing?.label === label) missing.end = t
      else {
        missing = {start:t, end:t, label}
        rows.push(missing)
      }
    }
    previous = t
  }
  const summary = rows.length
    ? 'Coverage · ' + gaps83.length + ' collection gap' + (gaps83.length === 1 ? '' : 's') +
      ' · ' + (rows.length - gaps83.length) + ' incomplete interval' + (rows.length - gaps83.length === 1 ? '' : 's')
    : frames83.length < 2 ? 'Coverage · awaiting samples' : 'Coverage · no breaks between samples'
  if (details.firstChild.textContent !== summary) details.firstChild.textContent = summary
  details.ontoggle = () => { if (details.open) coverage83() }
  if (details.open) {
    const list = rows.map(r => '<li><b>' + esc(r.label) + '</b> ' +
      esc(r.start === r.end ? new Date(r.start * 1000).toTimeString().slice(0, 8) : gapLabel85(r.start, r.end)) + '</li>').join('')
    updateLiveRegion(details.lastChild, list || '<li>' + frames83.length + ' samples in view</li>')
  }
  return gaps83.map(([a, b]) => {
    const x = 576 * (1 - (edge88() - a) / (span83 * 60))
    const width = 576 * (b - a) / (span83 * 60)
    return '<rect class="gap83" x="' + x.toFixed(3) + '" width="' + width.toFixed(3) +
      '" height="60" fill="currentColor" opacity=".12"/>'
  }).join('')
}
function inspect83() {
  if (held84 != null) {
    const held = nearest84(frames83, held84)
    if (held?.[0] !== held84 || held84 > edge88()) {
      end84()
      return
    }
    cursor83 = held84
    compare84(held)
  }

  const inspecting = cursor83 !== null || past88 != null
  if ($('sheet83').hasAttribute('data-inspecting') !== inspecting) {
    $('sheet83').toggleAttribute('data-inspecting', inspecting)
    syncAttention109()
  }
  color123(sensors115)
  const t = cursor83 === null ? edge88() : cursor83
  const pair = nearest84(frames83, cursor83)
  const ok = !!pair && !inGap83(t) && Math.abs(pair[0] - t) <= gap85(t)
  const mode = !ok ? 'missing' : held84 != null ? 'pinned' : cursor83 != null ? 'preview' :
    past88 != null ? 'history' : current85() ? 'live' : 'delayed'
  const state = {live:'Live', delayed:'Delayed', history:'History', pinned:'Pinned', preview:'Preview'}
  const caption = ok ? state[mode] + ' · ' + stamp(pair[0]) : 'No sample'
  if ($('sheet83').dataset.reading !== mode) $('sheet83').dataset.reading = mode
  if ($('at83').textContent !== caption) $('at83').textContent = caption
  $('hold84').disabled = held84 == null && !ok
  $('now88').disabled = !inspecting
  $('prior150').disabled = !frames83.length || t <= frames83[0][0]
  $('next150').disabled = !frames83.length || t >= frames83.at(-1)[0]
  power143.overview(inspecting ? (ok ? pair[0] : -1) : null)
  if (!ok && cursor83 != null) {
    $('sheet83').classList.remove('looking')
    $('at85').hidden = true
    const v = []
    ;sensors115.forEach((el, i) => {
      meter111(el, i, null, null)
      el.querySelector('.wave83')?.classList.remove('sample84')
      el.children[1].textContent = (i === 4 ? '↓ ' : '') + fmt83(v[i], i)
      if (i === 4) {
        el.children[2].textContent = '↑ ' + fmt83(v[5], 4)
        const mark = el.querySelector('.sentMarker152')
        if (mark) mark.hidden = true
      }
      if (i === 5) el.children[2].textContent = 'No sample'
    })
    return
  }
  $('sheet83').classList.toggle('looking', cursor83 !== null)
  const position = 100 - ((edge88() - (ok ? pair[0] : t)) * 100) / (60 * span83)
  $('sheet83').style.setProperty('--pos', cap84(position) + '%')
  $('at85').textContent = ok ? stamp(pair[0]) : 'No sample'
  if (cursor83 !== null) $('at85').style.bottom = ($('sheet83').clientHeight - $('ruler83').offsetTop - $('ruler83').offsetHeight + 4) + 'px'
  $('at85').hidden = cursor83 === null
  $('at85').style.left =
    'clamp(54px,calc(' +
    cap84(position) +
    '% + ' +
    (1 - cap84(position) / 100) +
    ' * var(--g) + ' +
    (1 - cap84(position) / 50) +
    ' * var(--in)),100% - 54px)'
  ;sensors115.forEach((el, i) => {
    const liveBattery = i === 3 && cursor83 === null && past88 === null
    const v = liveBattery ? (powerStatus() ? null : s.power.level) : ok ? pair[1][seriesIndex115(i)] : null
    meter111(el, i, v, ok ? pair[1][5] : null, ok ? pair : null)
    const mark = el.querySelector('.wave83')
    if (mark) {
      mark.classList.toggle('sample84', Number.isFinite(v))
      mark.style.setProperty(
        '--py',
        ((i === 4 ? 30 : 57) - ((i === 4 ? 27 : 53) * (v || 0)) / el._scale84) / 0.6 + '%',
      )
    }
    el.children[1].textContent = (i === 4 ? '↓ ' : '') + fmt83(v, i)
    if (i === 5) {
      const ram = ok && pair[2]
      const stale = ram && pair[0] === s.ts && !current85()
      el.children[1].textContent = ram && ram.m.used != null ? memoryAmount112(ram.m.used) : '—'
      el.children[2].textContent = !ram ? 'No sample' : stale ? 'Last reading' :
        ram.m.used == null ? 'No usage data' : num(v,1,'%') + ' · ' + (memoryCue115(pair).label === 'High RAM use' ? 'High use' : ram.pressure)
    }
    if (i === 4) {
      const sent = ok ? pair[1][5] : null
      el.children[2].textContent = '↑ ' + fmt83(sent, 4)
      const dot = mark?.querySelector('.sentMarker152')
      if (dot) {
        dot.hidden = cursor83 === null || !Number.isFinite(sent) || (sent === 0 && v === 0)
        if (!dot.hidden) mark.style.setProperty('--sendY152', (30 + 27 * sent / el._scale84) / .6 + '%')
      }
    }
  })
}
function render83() {
  frames83 = points88()
  const bands = coverage83()
  const bins = Array.from({ length: 7 }, (_, k) => frames83.map((r) => r[1][k]))
  ;[...$('range83').children].forEach((el, i) =>
    el.setAttribute('aria-pressed', [5, 10, 15, 60, 360, 1440][i] === span83),
  )
  // Align the label anchor to its actual time even when the last label is shorter.
  const clock = new Intl.DateTimeFormat([], {
    hour:'2-digit', minute:'2-digit', second:span83 <= 15 ? '2-digit' : undefined, hourCycle:'h23',
  })
  $('ruler83').innerHTML = [4, 3, 2, 1, 0].map(j => {
    const when = new Date((edge88() - span83 * j * 15) * 1000)
    const text = j === 0 && past88 == null && current85() ? 'Now' : clock.format(when)
    const shift = j === 4 ? 0 : j === 0 ? -100 : -50
    return '<span style="left:' + (100 - j * 25) + '%;transform:translateX(' + shift + '%)" title="' +
      esc(when.toLocaleString()) + '">' + esc(text) + '</span>'
  }).join('')
  ;sensors115.forEach((el, i) => {
    if (!el.querySelector('.wave83')) {
      el.removeAttribute('title')
      el.children[0].lastChild.textContent = labels83[i]
      el.insertAdjacentHTML(
        'beforeend',
        '<div class="wave83"><svg viewBox="0 0 576 60" preserveAspectRatio="none" aria-hidden="true"></svg>' +
        (i === 4 ? '<i class="sentMarker152" hidden aria-hidden="true"></i>' : '') + '</div>',
      )
      el.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') cursor83 = null
        else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault()
          if (!frames83.length || held84 != null) return
          const t = cursor83 ?? edge88()
          const match = e.key === 'ArrowLeft'
            ? frames83.findLast(([at]) => at < t) || frames83[0]
            : frames83.find(([at]) => at > t) || frames83.at(-1)
          hold84(match[0])
          return
        } else return
        inspect83()
      })
      el.addEventListener('blur', () => {
        if (held84 == null) {
          cursor83 = null
          inspect83()
        }
      })
    }
    const max = i === 2 ? Math.max(1, ...bins[i]) : i === 4 ? Math.max(1, ...bins[i], ...bins[5]) : 100
    const svg = el.querySelector('.wave83 svg')
    const html = bands + trace85(seriesIndex115(i), max) + (i === 4 ? trace85(5, max) : '')
    el._scale84 = max
    if (svg._trace !== html) {
      svg.innerHTML = html
      svg._trace = html
    }
  })
  window.syncExtremes152?.()
  inspect83()
  rank83()
}
// Share hit testing between preview and pinning. Sibling peak controls are not plots.
function sampleTime152(sensor, x) {
  if (x == null) return null
  const r = sensor.querySelector('.wave83')?.getBoundingClientRect()
  return !r?.width || x < r.left || x > r.right ? null :
    edge88() - (span83 * 60 * (r.right - x)) / r.width
}
for (const sensor of sensors115) track84(sensor, x => {
  if (held84 != null) return
  const next = sampleTime152(sensor, x)
  if (cursor83 === next) return
  cursor83 = next
  inspect83()
})
function rank83() {
  const box = $('jobs83')
  if (box.matches(':active,:focus-within')) return
  const i = +$('pick83').value,
    list = activity61(i).slice(0, 5)
  const title = $('pick83').parentElement.querySelector('b')
  const unit = ['100% = one core', 'GPU time per second', 'Reads + writes', 'Estimated watts', 'Sent + received', 'Footprint or RSS'][i]
  const fresh = current85()
  const titleText = fresh ? 'Live workloads' : 'Last workloads'
  if (title.dataset.unit !== unit || title.dataset.status !== titleText) {
    title.innerHTML = titleText + '<small>' + unit + ' · bars relative to leader</small>'
    title.dataset.unit = unit
    title.dataset.status = titleText
  }
  const previous = box._rank152
  const animate = fresh && document.hasFocus() && !document.hidden &&
    !$('sheet83').hasAttribute('data-inspecting') && previous?.metric === i &&
    s.ts > previous.at && !traceGap85(previous.at, s.ts) &&
    !matchMedia('(prefers-reduced-motion: reduce)').matches
  const rows = new Map()
  for (const item of list) {
    const birth = s.control?.ids?.[item.pid]
    if (birth) rows.set(item.pid, {birth, value:item.v, width:cap84(100 * item.v / list[0].v)})
  }
  box._rank152 = fresh ? {metric:i, at:s.ts, rows} : null
  box.innerHTML =
    list
      .map(
        (r, k) =>
          '<div class="job83" data-pid="' +
          r.pid +
          '"><div><strong>' +
          esc(r.name) +
          '</strong><b>' +
          esc(i === 2 || i === 4 ? rate52(r.v) : i === 5 ? bytes(r.v) : r.text.split(' · ')[0]) +
          '</b></div><div class="meter83"><i style="width:' +
          (list[0].v > 0 ? cap84(100 * r.v / list[0].v) : 0) +
          '%"></i></div><div><small>' +
          esc(r.pid + '  /  ' + r.state) +
          '</small>' +
          (r.pid > 0 && !s.portable ? act46([r.pid], 'Controls') : '') +
          '</div></div>',
      )
      .join('') || '<p>No attributed activity in this sample.</p>'
  if (animate)
    for (const row of box.querySelectorAll('.job83')) {
      const id = Number(row.dataset.pid)
      const before = previous.rows.get(id), after = rows.get(id)
      if (before && after && before.birth === after.birth && before.value !== after.value &&
          before.width !== after.width && after.width > 0)
        row.querySelector('.meter83 i').animate([
          {transform:'scaleX(' + before.width / after.width + ')'}, {transform:'scaleX(1)'},
        ], {duration:180, easing:'ease-out'})
    }
}
// Scope each visual to the current view. Use the same snapshots as the detail controls.
function add84(id, before, klass = 'print84') {
  const box = document.createElement('div')
  box.id = id
  box.className = klass
  before.before(box)
  return box
}
for (const [page, id] of Object.entries({
  signals: 'limits84',
  jobs: 'mix84',
  system: 'silicon84',
  inference: 'decode84',
  queue: 'queue84',
  continuity: 'capacity84',
  network: 'duplex84',
}))
  add84(id, $('bar' + page))
add84('record84', $('historyTrace'))
const ref84 = $('jobs').querySelector(':scope>p')
ref84.insertAdjacentHTML(
  'beforebegin',
  '<details id="legend84"><summary onclick="event.stopPropagation()">Reading the workload table</summary></details>',
)
$('legend84').append(ref84)
const named84 = (label, value, detail = '', power = null) =>
  '<div class="unit84"><small>' +
  esc(label) +
  '</small><strong' + (power?.tones ? power143.attrs(power,'net') : '') + '>' +
  esc(value) +
  '</strong>' +
  (detail ? '<span>' + esc(detail) + '</span>' : '') +
  '</div>'
// Keep native accessibility handles connected while telemetry changes.
// Never retarget an existing control to another job, action or incident.
function updateLiveRegion(el, html) {
  const template = document.createElement('template')
  template.innerHTML = html
  const keys = ['id', 'data-id', 'data-key', 'data-task', 'data-job85', 'data-do', 'data-pid', 'data-group', 'data-revision', 'data-desired', 'onclick']
  function patch(parent, source) {
    let current = parent.firstChild
    for (const next of [...source.childNodes]) {
      if (!current) {
        parent.append(next)
        continue
      }
      const old = current
      current = old.nextSibling
      if (
        old.nodeName !== next.nodeName ||
        (old.nodeType === 1 && keys.some((k) => old.getAttribute(k) !== next.getAttribute(k)))
      ) {
        old.replaceWith(next)
      } else if (old.nodeType === 3) {
        if (old.data !== next.data) old.data = next.data
      } else if (old.nodeType === 1) {
        for (const name of old.getAttributeNames()) {
          if (!next.hasAttribute(name) && !(name === 'open' && old.tagName === 'DETAILS'))
            old.removeAttribute(name)
        }
        for (const attr of next.attributes) {
          if (old.getAttribute(attr.name) !== attr.value) old.setAttribute(attr.name, attr.value)
        }
        patch(old, next)
      }
    }
    while (current) {
      const old = current
      current = old.nextSibling
      old.remove()
    }
  }
  patch(el, template.content)
  el.dataset.render = html
}
// Rebind by subject and action only. A neighboring item must never inherit focus.
function controlIdentity(el) {
  if (!el) return null
  const owner = el.closest('[data-job85],[data-pid],[data-id],[data-task],[data-key],[data-row]')
  return JSON.stringify([el.tagName, el.id, el.getAttribute('onclick'),
    ...['key','id','task','row','filter','group','do','pid','birth','revision','desired','label','volume','action','focus120']
      .map((k) => el.dataset[k]),
    owner?.dataset.job85, owner?.dataset.id, owner?.dataset.task, owner?.dataset.pid, owner?.dataset.birth,
    owner?.dataset.row, owner?.dataset.key])
}
function mount84(id, html) {
  const el = $(id)
  if (el.matches(':active') || el.dataset.render === html) return
  const focus = el.contains(document.activeElement) ? document.activeElement : null
  const identity = controlIdentity(focus)
  if (
    [
      'flows85', 'flows91', 'inboundRows', 'external91',
      'watch86',
      'mirror85',
      'past106',
      'rec113',
      'quick85',
      'native120',
      'browser85',
      'queueBody',
      'updateProgress',
      'bandwidth107',
    ].includes(id)
  )
    updateLiveRegion(el, html)
  else {
    el.innerHTML = html
    el.dataset.render = html
  }
  if (!focus || focus.isConnected) return
  const matches = [...el.querySelectorAll('button,summary,input,select,[tabindex]')]
    .filter((node) => controlIdentity(node) === identity && !node.disabled)
  const target = matches.length === 1 ? matches[0] : el
  if (target === el) el.tabIndex = -1
  target.focus({ preventScroll: true })
}
