function restore80(key, value) {
  if (!['side80', 'overview80', 'trace80'].includes(key)) return
  const v = Number(value)
  document.documentElement.style.setProperty('--' + key, v > 0 && v <= 10000 ? v + 'px' : '')
}
function grip80(key, label) {
  const el = document.createElement('div')
  el.id = key
  el.className = 'split80'
  el.tabIndex = 0
  el.setAttribute('role', 'separator')
  el.setAttribute('aria-label', label)
  el.setAttribute('aria-orientation', 'vertical')
  el.title = label + ' · Drag or use arrow keys · Double-click to reset'
  const side = key === 'side80',
    overview = key === 'overview80'
  function bounds() {
    const r = el.parentElement.getBoundingClientRect()
    return side
      ? [0, 158, Math.min(340, innerWidth - 820)]
      : [r.left, overview ? 390 : 265, r.width - (overview ? 244 : 238)]
  }
  function sync() {
    if (!el.offsetWidth) return
    const [left, min, max] = bounds()
    for (const [k, v] of Object.entries({ min, max, now: el.getBoundingClientRect().left + 6 - left }))
      el.setAttribute('aria-value' + k, Math.round(v))
  }
  function adjust(x, save) {
    const [left, min, max] = bounds(),
      v = x === null ? 0 : Math.round(Math.min(max, Math.max(min, x - left)))
    restore80(key, v)
    sync()
    if (save) {
      if (key === 'side80') send('side80', v)
      if (key === 'overview80') send('overview80', v)
      if (key === 'trace80') send('trace80', v)
      try {
        localStorage.setItem(key, String(v))
      } catch {}
    }
  }
  el.onpointerdown = (e) => {
    if (e.button !== 0) return
    e.preventDefault()
    if (
      key === 'trace80' &&
      el.lastTap &&
      performance.now() - el.lastTap < 350 &&
      Math.abs(el.lastX - e.clientX) < 4
    ) {
      el.lastTap = 0
      adjust(null, true)
      return
    }
    el.lastTap = performance.now()
    el.lastX = e.clientX
    const host = key === 'trace80' ? document.documentElement : el
    host.setPointerCapture(e.pointerId)
    el.classList.add('drag')
    const move = (ev) => {
      if (ev.pointerId === e.pointerId) adjust(ev.clientX, false)
    }
    const finish = (ev) => {
      if (ev.pointerId !== e.pointerId) return
      if (ev.type === 'pointerup') adjust(ev.clientX, true)
      el.classList.remove('drag')
      host.removeEventListener('pointermove', move)
      host.removeEventListener('pointerup', finish)
      host.removeEventListener('lostpointercapture', finish)
    }
    host.addEventListener('pointermove', move)
    host.addEventListener('pointerup', finish)
    host.addEventListener('lostpointercapture', finish)
  }
  el.ondblclick = () => adjust(null, true)
  el.onfocus = sync
  el.onkeydown = (e) => {
    const x = el.getBoundingClientRect().left + 6,
      step = e.shiftKey ? 32 : 8
    const keys = { ArrowRight: x + step, ArrowLeft: x - step, Home: -1, End: 100000, Enter: null }
    if (Object.hasOwn(keys, e.key)) {
      e.preventDefault()
      e.stopPropagation()
      adjust(keys[e.key], true)
    }
  }
  requestAnimationFrame(sync)
  return el
}
for (const key of ['side80', 'overview80', 'trace80'])
  try {
    restore80(key, localStorage.getItem(key))
  } catch {}
document.body.append(grip80('side80', 'Menu width'))
$('instrument').append(grip80('overview80', 'Activity and memory widths'))
const panel82 = $('instrument')
$('intro').after($('sensors'))
const glanceRow = $('heat81').parentElement
glanceRow.id = 'glance82'
glanceRow.append(
  Object.assign(document.createElement('button'), {
    id: 'route82',
    onclick: () => go('network'),
    textContent: 'Network paths',
  }),
)
const strip82 = document.createElement('div')
strip82.id = 'coreBox82'
strip82.innerHTML = '<span>CPU cores</span><div id="cores82"></div>'
glanceRow.after(strip82, panel82)
panel82.after($('quick46'))
// A live update is a single layout transaction. Never defer scroll writes past input.
function locator83(e) {
  if (e.dataset.volume) {
    const parent = e.parentElement,
      name = e.dataset.volume
    return () => [...parent.children].find((v) => v.dataset.volume === name)
  }
  const path = []
  while (e && !e.id) {
    path.unshift([...e.parentElement.children].indexOf(e))
    e = e.parentElement
  }
  return () => path.reduce((p, i) => p?.children[i], e && $(e.id))
}
function receive(data, pin, mini) {
  if (!s || mini !== compact) return ingest83(data, pin, mini)
  const root = document.scrollingElement,
    y = root.scrollTop,
    end = y > 0 && root.scrollHeight - root.clientHeight - y <= 1
  const area = mini ? $('mini') : $(tab),
    top = $('head').getBoundingClientRect().bottom
  const anchors =
    y && !end
      ? [...area.querySelectorAll('[id]')]
          .map((e) => [e.id, e.getBoundingClientRect()])
          .filter(([, r]) => r.height && r.top >= top - 25 && r.top < innerHeight)
          .sort((a, b) => a[1].top - b[1].top)
      : []
  const saved = []
  for (const e of document.querySelectorAll(
    '.scroll,dialog[open],#nav,details[open],section.show [style*="overflow"]',
  )) {
    if (e.scrollTop || e.scrollLeft) saved.push([locator83(e), e.scrollLeft, e.scrollTop])
  }
  const f = document.activeElement,
    focus = f && f !== document.body ? locator83(f) : null
  const before = focus && controlIdentity(f)
  // Follow a visible keyboard target inside its list. Preserve any manual scroll away.
  const scroll = f?.dataset.focus120 && f.closest('tr')?.closest('.scroll')
  const within =
    scroll &&
    f.getBoundingClientRect().top >= scroll.getBoundingClientRect().top &&
    f.getBoundingClientRect().bottom <= scroll.getBoundingClientRect().bottom
  ingest83(data, pin, mini)
  if (
    focus &&
    !f.dataset.focus120 &&
    !f.dataset.row &&
    !f.dataset.task &&
    !f.isConnected &&
    document.activeElement === document.body &&
    before === controlIdentity(focus())
  )
    focus()?.focus({ preventScroll: true })
  if (mini && focus && !f.isConnected && document.activeElement === document.body)
    $('miniTabs').children[miniPage]?.focus({ preventScroll: true })
  for (const [find, x, v] of saved) {
    const e = find()
    if (e) {
      if (e.scrollTop !== v) e.scrollTop = v
      if (e.scrollLeft !== x) e.scrollLeft = x
    }
  }
  const current = document.activeElement
  if (within && f.dataset.focus120 === current.dataset.focus120) {
    const list = current.closest('.scroll')
    if (list) {
      const r = current.getBoundingClientRect(),
        bounds = list.getBoundingClientRect()
      list.scrollTop += Math.min(0, r.top - bounds.top) + Math.max(0, r.bottom - bounds.bottom)
    }
  }
  let target = end ? root.scrollHeight - root.clientHeight : y
  for (const [id, r] of anchors) {
    const rect = $(id)?.getBoundingClientRect()
    if (rect?.height) {
      target = root.scrollTop + rect.top - r.top
      break
    }
  }
  if (Math.abs(target - root.scrollTop) > 0.5) root.scrollTop = Math.round(target)
  location83()
}
$('clock').insertAdjacentHTML(
  'afterend',
  '<button id="where83" title="Back to top" onclick="window.scrollTo(0,0)" hidden></button>',
)
function location83() {
  const w = $('where83')
  w.hidden = compact || scrollY < 40
  if (w.hidden) return
  let text = $(tab).querySelector('h1')?.textContent || tab
  for (const e of $(tab).querySelectorAll('h2,summary,#score83,#space,#quick46,#intro')) {
    const r = e.getBoundingClientRect()
    if (r.height && r.top < innerHeight * 0.57 && r.top > 0) {
      text =
        { score83: 'Activity', space: 'Storage', quick46: 'Controls', intro: 'Overview' }[e.id] ||
        e.textContent.trim().slice(0, 24)
      break
    }
  }
  w.textContent =
    '↑  ' +
    text +
    '   ' +
    Math.min(
      100,
      Math.round((100 * scrollY) / Math.max(1, document.scrollingElement.scrollHeight - innerHeight)),
    ) +
    '%'
}
addEventListener('scroll', location83, { passive: true })
$('intro').insertAdjacentHTML(
  'afterend',
  `<button id="balance109" title="Inspect current power and battery history" onclick="open61(3)"></button>
<div id="powerTop143" hidden></div>
<div id="score83">
<div id="sheet83"><div id="bar83"><b>Resource history</b><output id="at83"></output><div id="range83">${[5, 10, 15, 60, 360, 1440].map((v) => '<button onclick="span83=' + v + ';end84();render83()">' + (v >= 60 ? v / 60 + 'h' : v + 'm') + '</button>').join('')}</div></div>
<div id="periodBar88"><button id="earlier88" onclick="page88(-1)" aria-label="Earlier interval">← Earlier</button><span id="period88"></span><button id="later88" onclick="page88(1)" aria-label="Later interval">Later →</button><button id="now88" onclick="page88(0)">Live</button></div><div id="ruler83"></div><details class="foot111" id="scales124" ontoggle="if(s)baselineView123()"><summary onclick="event.stopPropagation()">Meter scales · calibration and thresholds</summary>
<output id="route123"></output><label for="pick124">Resource or device</label>
<select id="pick124" onchange="baselineView123()"></select><div id="base123"></div>
<p>Green is within range. Amber marks elevated demand or low reserves. Red marks high load or a critical condition. Blue shows activity without a known limit. Gray means insufficient evidence. High use alone does not trigger an alert. Historical colors require evidence from that sample.</p>
<p>Median, 95th percentile and peak use prior observations from the last hour. Watch and high marks are reference levels. A dash means unavailable. Disk and traffic bars scale to the displayed peak. Receive is left and above the axis. Send is right and below. The memory line shows estimated use. Its dashed guide marks the reserve boundary. The pressure label is independent of reserve. Earlier samples without usage stay blank.</p></details><span id="at85" hidden></span></div>
<aside id="rank83"><div class="top83"><b>Live workloads</b><select id="pick83" aria-label="Rank live workloads" onchange="rank83()">${['CPU', 'GPU', 'Disk I/O', 'Power', 'Network', 'Memory'].map((v, i) => '<option value="' + i + '">' + v + '</option>').join('')}</select></div>
<div id="jobs83"></div><button id="more83" onclick="go('jobs')">All processes　↗</button></aside></div>`,
)
$('ruler83').before($('sensors'))
// Keep the synchronized rows near the top. The header retains power data.
const short115 = matchMedia('(max-width:720px), (max-height:740px)')
function placeBalance115() {
  const sheet = $('score83'), balance = $('balance109')
  if (short115.matches) sheet.after(balance)
  else sheet.before(balance)
  balance.after($('powerTop143'))
}
short115.addEventListener('change',placeBalance115)
$('score83').after($('thermal142'), glanceRow, strip82)
placeBalance115()
