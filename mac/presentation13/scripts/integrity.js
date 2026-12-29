// Switching workspaces only changes visibility. Transfer workers and the integrity journal run independently.
function showWorkspace123(integrity) {
  $('integrity123').hidden = !integrity
  $('transfers123').hidden = $('transferTools123').hidden = integrity
  $('integrity123Button').setAttribute('aria-pressed', String(integrity))
  $('transfers123Button').setAttribute('aria-pressed', String(!integrity))
}
function selectWorkspace123(integrity) {
  showWorkspace123(integrity)
  if (s) paint()
}
$('transfers123Button').insertAdjacentHTML('afterbegin', icon('downloads'))
$('integrity123Button').insertAdjacentHTML('afterbegin', icon('continuity'))

const review105 = { mode: 'deleteConfirmed', ids: new Set(), preview: false, until: 0 }
function open105() {
  const el = $('desk105')
  el.open = true
  const w = s.sentinel86
  $('kind105').value = w.rows?.some((x) => x[1] === 'Missing')
    ? 'deleteConfirmed'
    : w.issues
      ? 'acknowledge'
      : 'reopen'
  reset105()
  draw105()
  el.scrollIntoView({ block: 'start' })
}
function reset105() {
  review105.ids.clear()
  review105.preview = false
  review105.mode = $('kind105').value
  draw105()
}
function draw105() {
  const panel = $('desk105'),
    r = review105,
    w = s?.sentinel86,
    d = w?.desk105
  if (!panel.open || tab !== 'downloads' || $('integrity123').hidden) {
    if (r.until) {
      send('desk105', 'close')
      r.until = 0
      r.ids.clear()
      r.preview = false
      $('rows105').innerHTML = ''
      r.last = null
    }
    return
  }
  if (Date.now() > r.until) {
    send('desk105', 'open')
    r.until = Date.now() + 60000
  }
  const q = $('filter105').value.toLowerCase().trim(),
    history = r.mode === 'history'
  const rows = (d?.rows || []).filter(
    (x) =>
      (x[4] ? 'reopen' : x[2] === 'Missing' ? 'deleteConfirmed' : 'acknowledge') === r.mode &&
      [scopedPath130(w, x[1]), x[1], x[2], x[4], x[7]].join(' ').toLowerCase().includes(q),
  )
  const available = new Set(rows.map((x) => x[0]))
  if ([...r.ids].some((id) => !available.has(id))) {
    r.ids.clear()
    r.preview = false
    r.note = 'List changed. Select again.'
  }
  const selected = r.ids.size
  const visible = r.preview ? rows.filter((x) => r.ids.has(x[0])) : rows.slice(0, 500)
  r.available = visible.map((x) => x[0])
  const events = (d?.history || []).filter((a) => [...a, scopedPath130(w, a[2])].join(' ').toLowerCase().includes(q))
  const label = {
    deleteConfirmed: 'Confirm intentional deletion',
    acknowledge: 'Acknowledge change',
    reopen: 'Reopen review',
    generated: 'Verified publication',
  }
  const total = history ? events.length : rows.length
  $('count105').textContent = !d
    ? 'Loading signed records…'
    : history
      ? total + ' recent decisions · latest 500'
      : selected + ' selected · ' + total + ' matching' + (total > 500 ? ' · first 500 shown' : '')
  $('notice105').textContent = w?.error ? 'Integrity checks unavailable.' :
    !current85() ? 'Showing the last report. Wait for fresh readings to submit a decision.' : r.note || d?.status || ''
  $('all105').hidden = history || r.preview
  $('all105').disabled = !visible.length
  $('all105').textContent = selected && selected === visible.length ? 'Clear selection' : 'Select shown'
  $('next105').hidden = history
  $('next105').disabled = !selected || !d || d.status === 'Checking the selection…' || (r.preview && !current85())
  $('next105').textContent = r.preview ? label[r.mode] + ' (' + selected + ')' : 'Preview selection'
  $('back105').hidden = !r.preview
  $('kind105').disabled = $('filter105').disabled = r.preview
  $('hint105').textContent = history
    ? 'Signed decisions from this menu. Earlier reviews appear under Resolved.'
    : r.preview
      ? 'Check each path below. A single signed entry will record your selection. No source files or original fingerprints will change.'
      : {
          deleteConfirmed:
            'Confirm only files you intentionally removed. Asterlane will check them again if they return.',
          acknowledge:
            'Acknowledge reviewed differences. Copy restrictions stay in effect. Special files without a readable reference require investigation.',
          reopen: 'Return a decision to the open list. Its earlier evidence stays in history.',
        }[r.mode]
  const key = JSON.stringify([history ? events : visible, r.preview, r.mode, !!d])
  if (key === r.last) {
    for (const input of $('rows105').querySelectorAll('input')) input.checked = r.ids.has(input.value)
    return
  }
  r.last = key
  const body = $('rows105'),
    pos = body.scrollTop
  body.innerHTML = history
    ? events
        .map(
          ([n, t, k, a, reason]) =>
            '<article><strong>' +
            esc(label[a]) +
            ' · #' +
            esc(n) +
            '</strong><small>' +
            esc(when(t)) +
            ' · ' +
            esc(reason) +
            '</small><div>' +
            esc(scopedPath130(w, k)) +
            '</div></article>',
        )
        .join('')
    : visible
        .map(
          ([id, k, state, t, closed, hash, observed, link]) =>
            '<article><label>' +
            (r.preview
              ? ''
              : '<input type="checkbox" value="' + esc(id) + '" ' + (r.ids.has(id) ? 'checked' : '') + '>') +
            '<strong>' +
            esc(scopedPath130(w, k)) +
            '</strong></label><small>' +
            esc(closed || state) +
            ' · ' +
            esc(when(t)) +
            '</small>' +
            (link ? '<div>Reference → ' + esc(link) + '</div>' : '') +
            (hash
              ? '<details><summary onclick="event.stopPropagation()">SHA-256</summary><code>Original · ' +
                esc(hash) +
                (observed ? '<br>Observed · ' + esc(observed) : '') +
                '</code></details>'
              : '') +
            '</article>',
        )
        .join('')
  if (!body.children.length) body.textContent = d ? 'No matching entries.' : ''
  body.scrollTop = r.preview ? 0 : pos
}
function submit105() {
  const r = review105
  if (!r.ids.size) return
  if (!r.preview) {
    r.preview = true
    draw105()
    return
  }
  if (!current85()) return draw105()
  r.note = ''
  send('resolve105', JSON.stringify({ action: r.mode, ids: [...r.ids] }))
  r.preview = false
  r.ids.clear()
  draw105()
}
$('rows105').onchange = (e) => {
  const r = review105,
    id = e.target.value
  if (!r.available?.includes(id)) return
  r.note = ''
  if (e.target.checked) r.ids.add(id)
  else r.ids.delete(id)
  draw105()
}
$('all105').onclick = () => {
  const r = review105
  r.note = ''
  r.ids = new Set(r.ids.size === r.available.length ? [] : r.available)
  draw105()
}
$('desk105').ontoggle = draw105

// Reuse the host freshness clock to expire motion even if the collector stops.
let integrityExpiry123 = Infinity
function watch86() {
  integrityExpiry123 = Infinity
  draw105()
  const w = s.sentinel86
  if ($('integrity123').hidden) return
  $('noCoverage123').hidden = !!w
  $('desk105').hidden = !w || !!s.portable
  $('watch86').hidden = !w
  if (!w) return
  if (currentIntegrity123(w)) {
    integrityExpiry123 = w.ts + 10
    for (const lane of w.lanes || []) {
      if (freshRead(w, lane)) integrityExpiry123 = Math.min(integrityExpiry123, lane.tick + (lane.accounting ? 5 : 10))
    }
  }
  const rows = w.rows || []
  const saved87 = $('watch86').querySelector('.scroll')?.scrollTop || 0
  const all = (w.lanes || []).map(x => x.accounting)
  const covered = currentIntegrity123(w) && !w.error && !w.off?.length && all.length && all.every(validCounts123)
  const sum = key => all.reduce((total, row) => total + row[key], 0)
  mount84(
    'watch86',
    '<div class="spread"><h2>Automatic integrity</h2>' +
      (s.portable ? '' : '<button onclick="open105()">Review notices</button><button onclick="send(&quot;audit86&quot;)">Schedule full rehash</button>') +
      '</div><p>' +
      esc(!currentIntegrity123(w) ? 'Last reported status · awaiting fresh data'
        : w.initialReview ? 'Reconciling signed decisions' : w.state) +
      '　·　' +
      esc(w.ts ? when(w.ts) : 'Waiting for first sample') +
      (w.rehash ? ' · Full rehash active · Recorded files persist across restarts' : ' · New and changed files automatically · Full rereads on demand') +
      (w.off?.length ? ' · Partial coverage · Totals may be incomplete' : '') +
      '</p><div class="tally86 totals123">' +
      [
        ['Catalog files', covered ? sum('total') : null],
        ['Signed files', covered ? sum('verified') : null],
        ['Awaiting check', covered ? sum('remaining') : null],
        ['Left to read', covered ? sum('remainingBytes') : null],
        ['Excluded', w.excluded],
        ['Review', w.issues],
      ]
        .map(
          ([l, n]) =>
            '<div class="' +
            (l === 'Review' && n ? 'alert86' : '') +
            '">' +
            l +
            '<strong>' +
            (Number.isSafeInteger(n) && n >= 0 ? (l === 'Left to read' ? integrityBytes123(n) : n.toLocaleString()) : '—') +
            '</strong></div>',
        )
        .join('') +
      '</div>' +
      verificationScope126(w) + cardEvidence124(w) +
      '<p>Local SHA-256 checks cover files already stored. An ID renewal confirms the same content after a file identifier changed. A first read establishes a local baseline.</p>' +
      '<small>Reading time covers the listed bytes. Last-file forecasts include scheduled work ahead, excluding pauses and review. Folder totals include all listed models. Select a bar for exact bytes.</small>' +
      lanes87(w) +
      (w.recheck86
        ? '<p>Catalog · ' +
          esc(w.recheck86.status) +
          ' · ' +
          esc(w.recheck86.completed) +
          ' completed · ' +
          esc(Math.max(w.recheck86.clean, w.recheck86.noticeClean || 0)) +
          ' of 2 notice checks · ' +
          esc(w.recheck86.at ? when(w.recheck86.at) : 'No completed cycle') +
          '</p><small>Next check · automatic folder scan. Two clear catalog checks confirm findings separately from initial file checks. A full rehash also rereads unchanged files.</small>'
        : '') +
      (Object.keys(w.reviewed || {}).length
        ? '<div class="tally86">' +
          Object.entries(w.reviewed)
            .map(([label, n]) => '<div>' + esc(label) + '<strong>' + esc(n) + '</strong></div>')
            .join('') +
          '</div><p>Confirmed deletions retain their original hashes. Returning files are checked again. Reviewed links describe references only. Missing paths with matching copies stay in signed history. Recheck reads the copies again.</p>'
        : '') +
      (rows.length
        ? '<p>' +
          Object.entries(
            rows.reduce((a, [path, state]) => {
              const key = state + ' · ' + path.split('/').slice(0, 3).join('/')
              a[key] = (a[key] || 0) + 1
              return a
            }, Object.create(null)),
          )
            .slice(0, 6)
            .map(([k, n]) => esc(n + ' × ' + k))
            .join('<br>') +
          '</p>'
        : '') +
      (w.metadata
        ? '<p>' +
          esc(w.metadata) +
          ' file metadata differences awaiting confirmation. Check progress after the next pass.</p>'
        : '') +
      (w.error
        ? '<p>Integrity check stopped. Preserve the journal and compare the public fingerprint against an independent copy before recovery.</p>'
        : '') +
      (w.off?.length ? '<p>Waiting for full coverage · ' + esc(w.off.map(key => scopedPath130(w, key)).join(', ')) + '</p>' : '') +
      (rows.length
        ? '<div class="scroll"><table><thead><tr><th>Review · ' +
          rows.length +
          ' shown</th><th>Reason</th><th>Detected</th></tr></thead><tbody>' +
          rows
            .map(
              ([k, state, t]) =>
                '<tr><td>' + esc(scopedPath130(w, k)) + '</td><td>' + esc(state) + '</td><td>' + esc(when(t)) + '</td></tr>',
            )
            .join('') +
          '</tbody></table></div><p>Restore the original from a trusted copy and recheck. Keep intentional revisions under new names. No automatic deletion.</p>'
        : '') +
      '<details><summary onclick="event.stopPropagation()">Signed history　·　' +
      esc(w.seq) +
      ' commits　·　' +
      esc(
        w.anchor && currentIntegrity123(w) && Date.now() / 1000 - w.anchor < 360
          ? 'External checkpoint · commit ' + (w.tip || '—') + ' checked ' + stamp(w.anchor)
          : 'No current external checkpoint',
      ) +
      '</summary><p>Only folders listed under Verification scope are monitored. A first observation records current bytes and cannot establish publisher authenticity. Asterlane holds its own verified copies for unrecorded or mismatching sources.</p><p>Public key SHA-256<br><code>' +
      esc(w.pin) +
      '</code></p><p>Journal head<br><code>' +
      esc(w.head) +
      '</code></p></details>',
  )
  const list87 = $('watch86').querySelector('.scroll')
  if (list87 && saved87) list87.scrollTop = saved87
}
function polish86() {
  if (compact || !s || !$(tab)) return
  const root = $(tab)
  if (tab === 'downloads') watch86()
  else if (review105.until) draw105()
  const headers = [...root.querySelectorAll('h2,h3')].filter(
    (h) => !h.closest('dialog,button,[hidden],details:not([open])'),
  )
  for (const h of headers) {
    const k = glyph86(h.textContent)
    if (h.dataset.art !== k) h.dataset.art = k
  }
  for (const row of root.querySelectorAll('.card .detail:not(.metric86)')) {
    if (
      row.children.length !== 2 ||
      !row.lastElementChild.matches('b') ||
      !row.firstElementChild.matches('span')
    )
      continue
    row.classList.add('metric86')
    row.dataset.art = glyph86(row.firstElementChild.textContent)
    const v = row.lastElementChild.textContent.trim()
    if (/^\d+(\.\d+)?%$/.test(v) && parseFloat(v) <= 100) {
      row.dataset.percent = ''
      row.style.setProperty('--pc86', v)
    }
  }
  const jump = $('jump86')
  jump.hidden = headers.length < 3
  jump.onchange = () => {
    const h = headers[Number(jump.value)]
    if (h) {
      h.scrollIntoView({ block: 'start' })
      h.tabIndex = -1
      h.focus({ preventScroll: true })
    }
    jump.selectedIndex = 0
  }
  if (!jump.matches(':focus,:active')) {
    const names = headers.map((h) => h.textContent.trim().split(' · ')[0].slice(0, 44))
    const content =
      '<option value="" disabled selected>Sections　' +
      names.length +
      '</option>' +
      names
        .map(
          (n, i) =>
            '<option value="' + i + '">' + String(i + 1).padStart(2, '0') + '　' + esc(n) + '</option>',
        )
        .join('')
    if (jump.dataset.source !== content) {
      jump.innerHTML = content
      jump.dataset.source = content
    }
  }
}

// Elapsed incident time and per-file read time have different clocks.
function readDuration(seconds) {
  const n = Math.max(0, Math.floor(seconds))
  return (n >= 3600 ? Math.floor(n / 3600) + 'h ' : '') +
    (n >= 60 ? Math.floor(n / 60) % 60 + 'm ' : '') + n % 60 + 's'
}
// Worker snapshots can follow the host sample. Validate both against the same wall clock.
function currentIntegrity123(w, at = w.ts) {
  const now = Date.now() / 1000
  return current85() && [w.ts, at].every(t => Number.isFinite(t) && t <= now && now - t < 10)
}
function freshRead(w, lane) {
  return currentIntegrity123(w, lane.tick) && !w.error && w.state !== 'Deferred' && !lane.off &&
    lane.state === 'Reading' && Number.isFinite(lane.tick) && lane.tick > 0 &&
    (!lane.accounting || (lane.accounting.live === true && Date.now() / 1000 - lane.tick < 5)) &&
    Number.isSafeInteger(lane.size) && lane.size > 0 &&
    Number.isSafeInteger(lane.reading) && lane.reading > 0 && lane.reading <= lane.size
}
function readTiming(w, lane) {
  if (w.state === 'Deferred') return 'Paused to protect active work'
  if (!freshRead(w, lane)) {
    const last = lane.tick || lane.readAt
    const age = Date.now() / 1000 - last
    return Number.isFinite(last) && age >= 10
      ? 'No progress reported for ' + readDuration(age)
      : 'Waiting for a fresh reading'
  }
  if (lane.reading === lane.size) return 'Bytes read · awaiting verification'
  const adaptive = remoteLane130(lane) && Number.isFinite(lane.paceMiB) && lane.paceMiB > 0
  const reason = typeof lane.paceReason === 'string' ? lane.paceReason.trim().slice(0, 100) : ''
  const policy = adaptive && !Object.hasOwn(w, 'pacing125') ? ' · Target ' + lane.paceMiB + ' MiB/s' + (reason ? ' · ' + reason : '') : ''
  if (!(Number.isFinite(lane.readSeconds) && lane.readSeconds >= 0)) return 'Measuring speed' + policy
  const elapsed = readDuration(lane.readSeconds) + ' elapsed'
  if (lane.readSeconds < 3 || !Number.isFinite(lane.speed) || lane.speed <= 0)
    return elapsed + ' · measuring speed' + policy
  const remaining = Math.ceil((lane.size - lane.reading) / lane.speed)
  const average = adaptive ? (lane.speed / 1048576).toFixed(2) + ' MiB/s' : rate(lane.speed)
  return elapsed + ' · File average ' + average + ' · ~' + readDuration(remaining) + ' left on this file' + policy
}
// Show the last applied file limit alongside the controller's next decision.
// Battery evidence comes from distinct sensor updates, never from redraws.
function pacing125(w, lane, interactive) {
  if (!lane || !remoteLane130(lane) || !Object.hasOwn(w, 'pacing125')) return ''
  const p = w.pacing125
  const title = '<div class="pacing125" role="group" aria-label="Verification pacing" data-key="pacing-' + esc(lane.name) + '">' +
    '<div class="spread"><b>' + icon('signals') + 'Verification pacing' + (interactive ? '' : ' · ' + esc(laneLabel(lane))) + '</b>'
  const status = text => title + '</div><small>' + text + '</small></div>'
  if (w.error || !currentIntegrity123(w) || lane.off) return status('Awaiting current reader data')
  if (w.state === 'Deferred') return status('Verification paused to protect active work')
  if (lane.state !== 'Reading' || lane.reading === lane.size) return ''
  if (p?.target === 0) return status('Waiting for spare link capacity · file progress retained')
  if (!freshRead(w, lane)) return status('Waiting for fresh file progress')
  const bounded = (x, max) => Number.isFinite(x) && x >= 0 && x <= max
  const text = x => typeof x === 'string' ? x.trim().slice(0, 220) : ''
  const limit = n => Number.isFinite(n) && n > 0 && n <= 256
  const display = n => Number(n.toPrecision(3)).toString()
  if (!p || !text(p.reason) || !limit(p.target)) return status('Waiting for a pacing decision')
  if (p.fresh !== true || !Number.isInteger(p.stage) || !bounded(p.stage, 3) ||
      !Number.isFinite(p.stamp) || p.stamp <= 0 || !bounded(Date.now() / 1000 - p.stamp, 100))
    return status(p.fresh === false ? esc([text(p.reason),text(p.release)].join(' · ')) : 'Awaiting fresh charging measurements')
  const applied = limit(lane.paceMiB) && lane.paceMiB <= p.target
  const lower = applied && lane.paceMiB < p.target
  const reason = lower ? text(lane.paceReason) || 'File limit' : text(p.reason)
  const next = lower ? 'The reader checks storage speed again as file blocks arrive.'
    : text(p.release) || 'Waiting for the next controller update.'
  const rateLabel = applied ? 'Target ' + display(lane.paceMiB) : 'Policy limit ' + display(p.target)
  const head = title + '<span>Stage ' + p.stage + ' of 3</span></div>' +
    '<div class="limit125"><strong>' + rateLabel + ' MiB/s</strong> ' + esc(reason) + '</div>'
  const flow = Number.isFinite(p.net) && Math.abs(p.net) <= 10000
    ? (p.net > 0 ? '+' : '') + p.net.toFixed(2) + ' W' : 'Unknown'
  const span = bounded(p.span, 3600) ? readDuration(p.span) : 'Unknown'
  const count = Number.isInteger(p.count) && bounded(p.count, 100) ? p.count : 'Unknown'
  const gain = bounded(p.gain, 1e6) ? p.gain + ' mAh' : 'Unknown'
  const goal = bounded(p.goal, 1e6) && p.goal > 0 ? ' / ' + p.goal + ' mAh' : ''
  const figures = '<dl>' + [['Net battery', flow], ['Readings', count], ['Window', span],
    ['Stored gain', gain + goal]].map(([k,v]) => '<div><dt>' + k + '</dt><dd>' + v + '</dd></div>').join('') +
    '</dl><small>Battery sample · ' + esc(when(p.stamp)) + '</small>'
  const wait = !lower && text(p.clock) && bounded(p.next, 3600) && p.next > 0
    ? ' ' + text(p.clock) + ' · ' + readDuration(Math.ceil(p.next)) + ' remaining.' : ''
  const trial = p.probe === true ? 'Charge gain qualifies for a limited trial. ' : ''
  const pending = applied ? '' : 'Awaiting the file target. '
  const events = Array.isArray(p.history?.events) ? p.history.events.slice(-3).reverse() : []
  const recent = events.filter(e => e && Number.isSafeInteger(e.at) && bounded(Date.now()/1000-e.at,604800)
    && bounded(e.target,256) && text(e.reason)).map(e => {
      const applied = limit(e.applied) ? ' · applied ' + display(e.applied) : ' · application unconfirmed'
      return '<small>' + esc(when(e.at) + ' · ' + text(e.reason) + ' · policy ' +
        display(e.target) + ' MiB/s' + applied + (limit(e.applied) ? ' MiB/s' : '')) + '</small>'
    }).join('')
  const trail = (recent ? '<p>Recent decisions</p>' + recent : '') +
    (p.history?.error ? '<small>Local decision history unavailable</small>' : '')
  const detail = interactive
    ? '<details data-key="chargeEvidence"><summary>Charge evidence</summary>' + figures + trail + '</details>'
    : figures
  return head + '<small>' + esc(pending + trial + next + wait) + '</small>' + detail + '</div>'
}
function scanContext(w, x) {
  if (!freshRead(w, x)) return ''
  const reason = x.reason === 'File ID changed'
    ? 'File ID changed. Previous fingerprint retained for comparison' : x.reason
  const task = x.downloadCheck
    ? x.comparing ? 'Compare SHA-256 with signed record and download' : 'First local baseline · compare downloaded bytes with expected SHA-256 and sign the result'
    : x.comparing ? 'Compare SHA-256 with the signed record' : 'Calculate SHA-256'
  const history = !x.accounting && x.historical > 0 && Number.isSafeInteger(x.matched)
    ? ' · ' + x.matched + ' of ' + x.historical + ' download hashes matched in the last lane catalog' : ''
  const filename = [x.modelName, x.leaf].filter(Boolean).map(n => '<bdi>' + esc(n) + '</bdi>').join(' / ')
  const counts = !x.accounting && Number.isSafeInteger(x.total) && Number.isSafeInteger(x.done) && x.done <= x.total
    ? ' · ' + x.done.toLocaleString() + ' of ' + x.total.toLocaleString() + ' files verified in this scan lane' : ''
  return '<div class="scanContext">' + filename + '<small>' +
    esc([reason, task].filter(Boolean).join(' · ') + counts + history) + '</small></div>'
}
function integrityStatus() {
  const w = s.sentinel86
  if (!w) return ''
  const episode = s.board121?.active?.integrity
  const start = episode?.start ?? cases85.get('integrity')?.at
  const fresh = currentIntegrity123(w)
  const check = catalog85()
  const clock = Number.isFinite(start) && start <= s.ts
    ? (episode ? 'Opened ' : 'Observed ') + readDuration(s.ts - start) + ' ago'
    : 'Start unavailable'
  const reason = w.error ? 'Integrity records unavailable'
    : !fresh ? 'Waiting for fresh integrity data'
    : w.initialReview ? 'Reconciling saved decisions'
    : w.off?.length ? 'Some monitored folders are unavailable'
    : w.state === 'Deferred' ? 'Paused to protect active work'
    : cases85.get('integrity')?.pending85 ? 'Waiting for recheck receipt'
    : w.issues === 0 ? 'Clear checks · ' + Math.max(check?.clean || 0, check?.noticeClean || 0) + ' of 2'
    : check?.status === 'Refreshing monitored folders' ? 'Rechecking folder inventory'
    : 'Review needed · no automatic clearance time'
  const review = fresh && !s.portable && w.issues > 0 && !w.error
    ? action85('reviewIntegrity', 'Review notices ↗') : ''
  const states = new Map()
  for (const [, state] of w.rows || []) states.set(state, (states.get(state) || 0) + 1)
  const causes = w.rows?.length === w.issues
    ? [...states].map(([state, count]) => count + ' ' + state).join(' · ') : ''
  const pending = fresh && !w.error && w.issues > 0
    ? '<small>' + Number(w.issues) + (w.issues === 1 ? ' open notice' : ' open notices') +
      (causes ? ' · ' + esc(causes) : '') +
      '</small>' : ''
  const last = check?.at > 0 && check.at <= s.ts ? ' · Last catalog check ' + stamp(check.at) : ''
  return '<div class="integrityStatus"><div class="spread"><strong>' + esc(reason) + '</strong>' +
    review + '</div>' + pending + '<small>' + esc(clock + last) + '</small></div>'
}

// A signed identity is counted only after the journal commit. The ETA can credit
// bytes of a partial read without promoting that file to verified.
function validCounts123(a) {
  if (!a?.valid) return false
  const categories = ['verified', 'first', 'renew', 'other', 'review']
  const valid = n => Number.isSafeInteger(n) && n >= 0
  return ['total','bytes','remaining','remainingBytes','inFlightBytes', ...categories,
    ...categories.map(k => k + 'Bytes')].every(k => valid(a[k])) &&
    a.remaining === a.first + a.renew + a.other &&
    a.total === a.verified + a.remaining + a.review &&
    a.remainingBytes + a.inFlightBytes === a.firstBytes + a.renewBytes + a.otherBytes &&
    a.bytes === a.verifiedBytes + a.reviewBytes + a.remainingBytes + a.inFlightBytes
}
const integrityBytes123 = n => n < 1000 ? n.toLocaleString() + ' B' : bytes(n)
function forecast126(seconds, range, queue) {
  const label = n => n >= 86400 ? Math.round(n / 3600) + 'h'
    : queue && n < 3600 ? readDuration(n) : Math.ceil(n / 60) + 'm'
  if (Array.isArray(range) && range.length === 2 && range.every(n => Number.isSafeInteger(n) && n > 0)
      && range[0] <= seconds && seconds <= range[1] && label(range[0]) !== label(range[1]))
    return label(range[0]) + ' – ' + label(range[1])
  return label(seconds)
}
function estimate123(a, live) {
  if (!a.remaining) return a.review
    ? a.resolved === a.review ? 'Differences reviewed' : 'Review needed'
    : a.total ? 'All recorded' : 'Empty'
  const seconds = a.etaSeconds
  if (!live || !Number.isFinite(seconds) || seconds <= 0) return 'Estimate pending'
  return '~' + forecast126(seconds, a.etaRange, false) +
    (a.rateBasis === 'Completed batches' ? ' at recent batch pace' : ' of reading')
}
// Card evidence is independent of weight hashes. Matches can include pending review.
function cardEvidence124(w) {
  const c = w.cards124
  if (!Object.hasOwn(w, 'cards124')) return ''
  const valid = c && currentIntegrity123(w) && !w.error && !w.off?.includes('Drive 1') &&
    Number.isFinite(c.at) && c.at <= w.ts && w.ts - c.at < 120 &&
    [c.candidates, c.matched, c.automatic, c.pending].every(count124) &&
    c.automatic + c.pending <= c.candidates && c.matched <= c.candidates
  const info = valid ? c.candidates
    ? c.candidates + ' changed · ' + c.matched + ' match receipts · ' + c.automatic + ' automatic · ' + c.pending + ' pending'
    : 'No changed model cards observed'
    : 'Waiting for current generation evidence'
  return '<div class="cards124" data-key="cards124"><b>' + icon('continuity') +
    'Model cards</b><div>' + esc(info) + (valid && c.candidates
      ? '<small>Current matches alone cannot establish authorship. Open Decisions to review the evidence.</small>' : '') + '</div></div>'
}

const count124 = n => Number.isSafeInteger(n) && n >= 0
const mib124 = n => n === 0 ? '0 MiB/s' : n < 10486 ? '<0.01 MiB/s' : (n / 1048576).toFixed(2) + ' MiB/s'
function pace124(w, a, live) {
  const points = a.rateHistory
  const valid = Array.isArray(points) && points.length > 0 && points.length <= 12 &&
    points.every((p, i) => Array.isArray(p) && p.length === 2 &&
      Number.isFinite(p[0]) && p[0] > 0 && p[0] <= w.ts && (!i || p[0] > points[i - 1][0]) &&
      Number.isFinite(p[1]) && p[1] >= 0 && p[1] <= Number.MAX_SAFE_INTEGER)
  const current = valid && live && w.ts - points.at(-1)[0] < 10 &&
    Number.isFinite(a.sustainedBps) && a.sustainedBps > 0 && points.some(p => p[1] > 0)
  const label = current ? mib124(a.sustainedBps) : valid ? 'Last samples' : 'Measuring'
  const top = valid ? Math.max(...points.map(p => p[1])) : 0
  const bars = valid ? [...points].reverse().map(([t, n]) => {
    const tip = when(t) + ' · ' + (mib124(n))
    return '<i title="' + esc(tip) + '" style="height:' + (100*n/(top || 1)).toFixed(2) + '%"></i>'
  }).join('') : ''
  const rows = valid ? points.map(([t, n]) =>
    '<li>' + esc(when(t)) + ' <b>' + esc(Math.round(n).toLocaleString()) + ' B/s</b></li>').join('') : ''
  const chart = '<div class="pace124"><div><small>Recent pace</small> <b>' + esc(label) + '</b></div>' +
    '<div class="ticks124" aria-hidden="true">' + bars + '</div></div>'
  return {
    current,
    html: '<details class="trace124" data-key="pace"><summary>' + chart + '</summary>' +
      (valid ? '<small>Read samples · oldest first · scaled to peak ' + esc(mib124(top)) +
        '</small><ol>' + rows + '</ol>' : '<small>Waiting for measured bytes.</small>') + '</details>',
  }
}

function reuse124(a) {
  if (!count124(a.reused) || a.reused > a.verified) return ''
  const aliases = count124(a.aliases) && a.aliases <= a.reused && a.aliases ?
    ' · ' + a.aliases.toLocaleString() + ' via signed ID history' : ''
  return '<small>' + a.reused.toLocaleString() +
    (a.reused === 1 ? ' signature reused' : ' signatures reused') + ' this inventory' + aliases + '</small>'
}

function horizon124(w, lane, row, live, active) {
  const depth = lane.accounting.queueDepth
  if (!row.remaining || !Object.hasOwn(lane.accounting, 'queueDepth')) return ''
  const fresh = currentIntegrity123(w) && !w.error && !lane.off && w.state !== 'Deferred'
  const scheduled = fresh && count124(depth) && depth <= lane.accounting.remaining &&
    count124(row.nextPosition) && row.nextPosition > 0 && row.nextPosition <= depth
  const reason = scheduled && typeof row.nextReason === 'string' ? row.nextReason.slice(0, 120) : ''
  const label = !fresh ? 'Queue paused or stale' : !scheduled ? 'Queue pending' :
    (active ? 'Reading' : 'Next file') + ' · ' + row.nextPosition.toLocaleString() + ' of ' + depth.toLocaleString()
  const eta = scheduled && live && depth === lane.accounting.remaining && count124(row.finishSeconds) && row.finishSeconds > 0 &&
    row.finishSeconds < 31536000 ? 'Last file in ~' + forecast126(row.finishSeconds, row.finishRange, true) : 'Forecast pending'
  return '<div class="horizon124"><b>' + icon('queue') + esc(label) + '</b><div>' +
    esc(reason) + '</div><b>' + esc(eta) + '</b></div>'
}

function countLine123(a) {
  return [
    a.first.toLocaleString() + (a.first === 1 ? ' first read' : ' first reads'),
    a.renew.toLocaleString() + (a.renew === 1 ? ' ID renewal' : ' ID renewals'),
    a.other.toLocaleString() + (a.other === 1 ? ' other check' : ' other checks'),
    count124(a.resolved) && a.resolved <= a.review && a.resolved
      ? (a.review - a.resolved).toLocaleString() + ' for review · ' + a.resolved.toLocaleString() + ' reviewed'
      : a.review.toLocaleString() + ' for review',
  ].join(' · ')
}
function verification123(w, x, a, live, model = false) {
  const label = model ? laneLabel(x) + ' / ' + a.name : laneLabel(x)
  const receipt = Number.isSafeInteger(a.receipts) && Number.isSafeInteger(a.matched) &&
    a.receipts > 0 && a.matched >= 0 && a.matched <= a.receipts
      ? '<small>Download receipts · ' + a.matched + ' of ' + a.receipts + ' match signed records</small>' : ''
  const meter = a.bytes > 0 ? progress87(
    a.verifiedBytes / a.bytes, label + ' signed bytes', live, a.verifiedBytes, a.bytes, w.ts, label,
    'Bytes awaiting signatures include partial reads and files for review.', Date.now() / 1000) : ''
  const depth = a.queueDepth
  const queue = !model && a.remaining && count124(depth) && depth <= a.remaining && currentIntegrity123(w)
    ? '<small>Queue · ' + depth.toLocaleString() + ' scheduled' +
      (depth < a.remaining ? ' · ' + (a.remaining-depth).toLocaleString() + ' awaiting admission' : '') +
      (depth && typeof a.nextReason === 'string' ? ' · ' + esc(a.nextReason.slice(0,120)) : '') + '</small>'
    : ''
  const pct = a.bytes > 0 ? meterPercent(a.verifiedBytes * 100 / a.bytes) + '% by size · ' : ''
  return '<div class="signed123"><div class="spread"><b>' + pct + a.verified.toLocaleString() + ' / ' +
    a.total.toLocaleString() + (model ? ' shards' : ' files') + ' signed</b><b>' +
    esc(estimate123(a, live)) + '</b></div>' + meter +
    '<div class="spread"><small>' + esc(integrityBytes123(a.verifiedBytes) + ' of ' + integrityBytes123(a.bytes)) +
    ' signed</small><small>' + a.remaining.toLocaleString() + ' to check · ' +
    esc(integrityBytes123(a.remainingBytes)) + ' left to read</small></div>' +
    (a.inFlightBytes > 0 && !freshRead(w, x) ? '<small>' + esc(integrityBytes123(a.inFlightBytes)) +
      (w.state === 'Deferred' ? ' retained during pause' : ' last observed in the open file') + '</small>' : '') +
    '<small>' + countLine123(a) + '</small>' + receipt + sourceStatus126(w, x, a, model) + reuse124(a) + queue + '</div>'
}
function models123(w, x, live, growing, timed) {
  const a = x.accounting
  if (!a?.models?.length) return ''
  return '<div class="shards123"><b>Model weights · safetensors</b>' + a.models.map(model => {
    const current = live && x.modelName === model.name
    return '<div class="model123" data-key="' + esc(model.name) + '"><bdi>' + esc(model.name) + '</bdi>' +
      (current ? ' · Reading now' : '') +
      (validCounts123(model)
        ? horizon124(w, x, model, growing, current) + verification123(w, x, model, timed, true)
        : '<small>Counts unavailable</small>') +
      '</div>'
  }).join('') + (a.omitted > 0 ? '<small>' + esc(a.omitted) + ' more groups included in folder totals</small>' : '') +
    '</div>'
}
function lanes87(w) {
  const now = Date.now() / 1000
  return (w.lanes || []).map(x => {
    const a = x.accounting
    const covered = !w.error && !x.off && validCounts123(a)
    const active = x.state === 'Reading'
    const fresh = freshRead(w, x)
    const live = fresh && covered && Number.isFinite(a.rateBps) && a.rateBps > 0
    // Require independent growth across received ticks for a live queue prediction.
    const advancing = live && x.reading < x.size && grew(JSON.stringify(['queue124', x.name, x.readID]),
      x.reading, x.size, x.tick, true, now)
    const trend = covered && Array.isArray(a.rateHistory) && (a.remaining || a.rateHistory.length)
      ? pace124(w, a, advancing) : null
    const timed = trend ? advancing : live
    const state = w.error || x.off ? 'Coverage incomplete'
      : !currentIntegrity123(w) ? 'Last reading'
      : w.state === 'Deferred' ? 'Paused to protect active work'
      : active ? fresh ? 'Hashing' : 'Awaiting progress'
      : x.discovering ? 'Inventory' : x.state
    const readable = Number.isSafeInteger(x.size) && x.size > 0 &&
      Number.isSafeInteger(x.reading) && x.reading >= 0 && x.reading <= x.size
    const current = active && !x.off && !w.error && w.state !== 'Deferred'
      ? '<div class="reading87"><b>' + (x.focused ? 'Priority recheck' : x.checkingMove ? 'Possible match' : 'Background scan') +
        '</b>' + scanContext(w, x) +
        (readable ? progress87(x.reading / x.size, laneLabel(x) + ' current file', fresh, x.reading,
          x.size, x.tick, x.name + ':' + x.readID, 'Current file only', now) : '') +
        '<small>' + esc((readable ? integrityBytes123(x.reading) + ' / ' + integrityBytes123(x.size) +
          ' · ' : 'Size unavailable · ') + readTiming(w, x)) + '</small></div>'
      : ''
    return '<div class="lane87" data-key="' + esc(x.name) + '"><div class="spread"><b>' +
      esc(laneLabel(x)) + '</b><span>' + esc(state) + '</span></div>' +
      (covered ? verification123(w, x, a, timed)
        : '<small>Waiting for a complete inventory' + (Number.isSafeInteger(x.discovered) ? ' · ' + x.discovered + ' entries seen' : '') + '</small>') +
      pacing125(w, x, true) + (trend ? trend.html : '') +
      current + (covered ? models123(w, x, live, trend?.current, timed) : '') + '</div>'
  }).join('')
}
