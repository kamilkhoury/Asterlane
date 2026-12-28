// Alerts use the collector's severity. One finding can point to a destination
// and the Alerts index, but is counted only once in the global total.
let notices84 = [],
  prior84 = new Map(),
  clear84 = [],
  lastNotice84 = ''
document.body.insertAdjacentHTML(
  'beforeend',
  '<dialog id="inbox84" aria-labelledby="inboxTitle84"><div class="spread"><h2 id="inboxTitle84">Needs attention</h2><button onclick="$(\'inbox84\').close()">Close</button></div><p id="status84"></p><div role="status" id="queueAlert126"></div><div id="items84" class="issues85"></div><div id="cleared84"></div><button aria-haspopup="dialog" onclick="openLab122()">Test alerts</button> <button id="all84" onclick="$(\'inbox84\').close();$(\'severity\').value=\'\';go(\'signals\')">All alerts and thresholds ↗</button></dialog><div id="speak84" role="status" aria-live="polite"></div>',
)
$('clock').insertAdjacentHTML(
  'afterend',
  '<button id="bell84" title="Current issues" onclick="open84()"><svg width="16" height="16" viewBox="0 0 20 20" stroke="currentColor" stroke-width="1.7" fill="none" aria-hidden="true"><path d="M3 14Q5 12 5 8C5 1 15 1 15 8Q15 12 17 14ZM8 16Q10 19 12 16"/></svg><b></b></button>',
)
function open84() {
  drawInbox84()
  if (!$('inbox84').open) $('inbox84').showModal()
}
function drawInbox84() {
  $('status84').textContent = document.body.classList.contains('stale')
    ? 'Readings are stale. Showing the last known state.'
    : notices84.length
      ? notices84.length + ' active · critical first · ' + stamp(s.ts)
      : 'No critical or watch conditions reported.'
  renderIssues85($('items84'), notices84, 'inbox')
  $('cleared84').innerHTML = clear84.length
    ? '<h3>No longer reported · this session</h3>' +
      clear84
        .map(
          (x) =>
            '<div>' +
            esc(stamp(x.at)) +
            '　' +
            esc(x.title) +
            (x.verified ? ' · Verified ' + esc(stamp(x.verified)) : ' · Awaiting confirmation') +
            '</div>',
        )
        .join('')
    : ''
}
function noticeLabel109(f) {
  const episode = s.board121?.active?.[f.key]
  if (episode?.state === 'unknown') return 'Last known'
  if (episode?.state === 'recovering') return 'Recovering'
  return (f.level === 'red' ? 'Critical' : 'Watch') + (episode?.ack ? ' · Acknowledged' : '')
}
function notify84() {
  const now = new Map()
  const items = [
    ...(s.diagnosis?.findings || []).filter(
      (f) => !f.key.startsWith('device') && !f.key.startsWith('queue-'),
    ),
  ]
  downloads85()
  const sentinel = s.sentinel86
  if (sentinel?.error || (sentinel?.issues && !sentinel?.initialReview))
    items.push({
      key: 'integrity',
      page: 'downloads',
      level: 'red',
      title: sentinel.error ? 'Integrity records unavailable' : sentinel.issues === 1 ? '1 integrity finding' : sentinel.issues + ' integrity findings',
      why: 'An observed file or record requires review. This alone does not prove tampering.',
      action: 'Compare with a trusted source. Restore original bytes and recheck before copying.',
    })
  const mirror = s.downloads85?.mirror
  if (
    s.downloads85?.registered?.rows?.some(
      (r) => r.phase === 'failed' || (r.phase !== 'complete' && r.phase !== 'paused' && s.ts - r.ts > 120),
    )
  )
    items.push({
      key: 'modelReport',
      page: 'downloads',
      level: 'amber',
      title: 'Model report needs review',
      why: 'A transfer worker reported a failure or stopped updating.',
      action: 'Check the worker receipt in Downloads before restarting.',
    })
  for (const [key, title, x] of [
    ['mirror', 'GLM', mirror],
    ['deep10', 'DeepSeek', s.downloads85?.deep95],
  ])
    if (
      x &&
      !x.complete &&
      (x.stopped ||
        x.mismatch ||
        s.ts - x.ts > 120 ||
        /No progress|Invalid report|Report stale/.test(x.phase))
    )
      items.push({
        key,
        page: 'downloads',
        level: 'amber',
        title: title + ' · ' + (s.ts - x.ts > 120 ? 'Report stale' : x.phase),
        why: x.health
          ? 'No recent progress report from the managed worker.'
          : 'The mirror has no recent progress evidence. A large file may still be undergoing verification.',
        action: x.health
          ? 'Check the verification counter and heartbeat in Downloads. An active worker can resume automatically after 15 minutes of inactivity.'
          : 'Check the destination and the mirror report before restarting. Do not start a second writer.',
      })
  for (const d of s.field10?.devices || []) {
    const issues = (d.rows || []).filter((r) => !['In range', 'Observed'].includes(state10(d, r)))
    if (issues.length || d.blocked || d.online === false)
      items.push({
        key: 'device' + d.uid,
        page: 'iot',
        level: 'amber',
        title:
          d.id +
          ' · ' +
          (d.blocked
            ? 'Quarantined'
            : !d.online
              ? 'Feed unavailable'
              : issues.length + (issues.length === 1 ? ' sensor exception' : ' sensor exceptions')),
        why: 'An external device is offline, stale, outside its configured range or reporting inconsistent data.',
        action: 'Inspect the sensor history, connection and calibration before acting.',
      })
  }
  if (!s.portable)
    for (const row of s.queue || [])
      if (row.state === 'Error')
        items.push({
          key: 'queue-' + row.id,
          level: 'amber',
          page: 'queue',
          title: row.name || row.kind,
          why: row.error || 'Queue task failed.',
          action: 'Check the error before retrying.',
        })
  for (const f of items) {
    if (!['red', 'amber'].includes(f.level)) continue
    const key = String(f.key ?? f.title),
      prev = prior84.get(key)
    if (now.has(key) && (now.get(key).level === 'red' || f.level !== 'red')) continue
    let page = Object.hasOwn(pages, f.page) ? f.page : 'signals'
    if (s.portable && ['queue', 'priorities'].includes(page)) page = 'jobs'
    now.set(key, { ...f, key, page, at: prev?.at ?? s.ts })
  }
  // Retain a source's unresolved episode without claiming a new firing.
  for (const [key, episode] of Object.entries(s.board121?.active || {})) {
    if (!['red', 'amber'].includes(episode.level)) continue
    const prev = now.get(key) || prior84.get(key)
    if (episode.state === 'open' && now.has(key)) continue
    const unknown = episode.state === 'unknown'
    const recovering = episode.state === 'recovering'
    now.set(key, {
      key, title: prev?.title || episode.kind || key, page: prev?.page || 'signals',
      level: unknown ? 'gray' : recovering ? 'blue' : episode.level,
      why: unknown ? 'Source unavailable.' : recovering ? 'Awaiting a second clear observation.' : 'Tracked incident.',
      action: 'Review the latest evidence.', at: episode.start || prev?.at || s.ts,
    })
  }
  const stale = document.body.classList.contains('stale')
  if (!stale) {
    for (const [key, f] of prior84) if (!now.has(key)) clear84.unshift({ key, title: f.title, at: s.ts })
    clear84.length = Math.min(6, clear84.length)
  }
  if (!stale || !prior84.size) prior84 = now
  notices84 = [...prior84.values()].sort(
    (a, b) => ['red','amber','blue','gray'].indexOf(a.level) - ['red','amber','blue','gray'].indexOf(b.level) || a.at - b.at,
  )
  const count = notices84.length,
    urgent = notices84.filter((x) => x.level === 'red').length
  const summary = count
    ? urgent + ' critical, ' + count + ' tracked'
    : 'No critical or watch conditions'
  $('miniNote').toggleAttribute('data-urgent', compact && notices84.some(needsAttention))
  const mark = (el, list) => {
    el.toggleAttribute('data-urgent', list.some(needsAttention))
    const red = list.some((x) => x.level === 'red')
    el.dataset.severity = !list.length ? 'none' : red ? 'critical' : list.some(x => x.level === 'amber') ? 'watch' : 'pending'
    let text = list.length ? (red ? '! ' : '') + (list.length > 99 ? '99+' : list.length) : ''
    if (el.textContent !== text) el.textContent = text
    el.hidden = !list.length
  }
  for (const k of Object.keys(pages)) {
    const btn = $('nav' + k)
    let badge = btn.querySelector('.count84')
    const list = k === 'signals' ? notices84 : notices84.filter((x) => x.page === k)
    if (!badge && !list.length) continue
    if (!badge) {
      badge = document.createElement('b')
      badge.className = 'count84'
      badge.setAttribute('aria-hidden', 'true')
      btn.append(badge)
    }
    mark(badge, list)
    const label =
      titles[k] +
      (list.length
        ? ' · ' +
          list.length +
          ' active · ' +
          noticeLabel109(list[0]) +
          ' · ' +
          list[0].title
        : '')
    btn.title = label
    btn.setAttribute('aria-label', label)
  }
  const bell = $('bell84')
  mark(bell.querySelector('b'), notices84)
  bell.setAttribute('aria-label', 'Notifications · ' + summary)
  bell.title = summary
  if (compact && count) {
    $('miniNote').textContent = noticeLabel109(notices84[0]) + ' · ' + count + '  ' + notices84[0].title
    $('miniNote').onclick = open84
  } else $('miniNote').onclick = () => go('signals')
  const signature = notices84
    .map((f) => f.level + ':' + f.key)
    .sort()
    .join('|')
  if (signature !== lastNotice84) {
    $('speak84').textContent = summary + (count ? ' · ' + notices84[0].title : '')
    lastNotice84 = signature
  }
  tick85()
  board121()
  if ($('inbox84').open) drawInbox84()
}
