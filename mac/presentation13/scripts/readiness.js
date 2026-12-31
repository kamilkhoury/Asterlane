const durationText = (v) =>
  v == null
    ? 'No trend'
    : v < 60
      ? Math.round(v) + ' sec'
      : v < 3600
        ? Math.round(v / 60) + ' min'
        : num(v / 3600, 1, ' h')
function readiness() {
  const c = s.continuity
  if (!c) return
  const urgent = c.stage === 'Emergency',
    tone = urgent
      ? 'red'
      : c.block
        ? 'amber'
        : c.stage === 'Caution'
          ? 'violet'
          : c.stage === 'Busy'
            ? 'blue'
            : 'green'
  const reason = c.reason.join(' · ') || (s.portable ? 'Advisory only' : 'No active safety holds')
  const sub = c.profile + ' · ' + (c.budget == null ? 'RAM unavailable' : gb(c.budget) + ' beyond reserve')
  $('ribbon').className = 'spread ribbon ' + tone
  $('ribbon').innerHTML =
    '<div class="row"><b>' +
    esc(c.stage) +
    '</b><span>' +
    esc(sub) +
    '</span></div><button onclick="go(&quot;continuity&quot;)">Continuity →</button>'
  if (tab !== 'continuity') return
  $('guardian').textContent = s.portable
    ? 'Advisory'
    : s.control.errors.length
      ? 'Check watchdog'
      : (live13(s.ts, Date.now()/1000) ? 'Collector live · ' : 'Last report · ') + stamp(s.ts)
  $('safety').className = 'hero stack ' + tone
  $('safety').innerHTML =
    '<div class="spread"><h2>' +
    esc(c.stage) +
    ' · ' +
    esc(c.profile) +
    '</h2><small>' +
    esc(c.config.profile === 'Auto' ? 'Automatic profile' : 'Pinned profile') +
    '</small></div><p>' +
    esc(reason) +
    '</p><b>' +
    esc(
      s.portable
        ? 'Read-only recommendation'
        : c.block
          ? 'New managed requests and file work deferred'
          : 'Managed queue open · file safety checks still apply',
    ) +
    '</b><p>' +
    (c.recovery
      ? 'Recovery hold · ' + c.recovery + ' s remaining'
      : 'CPU contention threshold ' + c.threshold + '% · file pacing ×' + c.delay) +
    '</p>'
  const runway = (label, value, hint) =>
    '<div class="card"><small>' +
    label +
    '</small><div class="stat">' +
    esc(value) +
    '</div><small>' +
    esc(hint) +
    '</small></div>'
  const level = Number.isFinite(c.urgentLevel) ? c.urgentLevel : null
  const spread = bounds => !bounds ? '' :
    ' · ' + durationText(bounds[0]) + ' to ' + durationText(bounds[1])
  const hint = (x) =>
    x ? 'Trend fit ' + pc(x.fit * 100) + ' · ' + rate(x.rate) + spread(x.bounds) : 'Needs steady growth ≥75 s'
  $('runway').innerHTML =
    runway('Estimated RAM headroom', gb(c.head), 'Target reserve ' + gb(c.guard)) +
    runway(
      'Until RAM reserve',
      c.head != null && c.head <= c.guard ? 'Reached' : durationText(c.mem?.seconds),
      hint(c.mem),
    ) +
    runway(
      'Until disk reserve',
      !Number.isFinite(s.local[1]) ? 'Unknown' : s.local[1] <= c.config.disk * 1e9 ? 'Reached' : durationText(c.storage?.seconds),
      hint(c.storage),
    ) +
    runway(
      level == null ? 'Battery threshold' : 'Until ' + level + '% charge',
      powerStatus() || (level == null || !Number.isFinite(s.power.level) ? 'Unknown' :
        s.power.level <= level ? 'Reached' : durationText(c.battery)),
      c.batteryBounds ? 'Rounding sensitivity' + spread(c.batteryBounds) : 'Requires ≥2% loss over ≥2 min',
    )
  if (!$('choices').children.length) {
    $('choices').innerHTML =
      '<label>Operating profile<select id="operating">' +
      ['Auto', ...c.profiles].map((k) => '<option>' + k + '</option>').join('') +
      '</select></label>' +
      [
        ['reserve', 'RAM reserve · GiB', 1, 512],
        ['planned', 'Per request · GiB', 0, 2048],
        ['disk', 'Disk reserve · GB', 1, 5000],
        ['burst', 'Swap out · MB/s', 5, 300],
      ]
        .map(
          ([k, label, a, b]) =>
            '<label>' +
            label +
            '<input id="cfg' +
            k +
            '" type="number" min="' +
            a +
            '" max="' +
            b +
            '" required value="' +
            c.config[k] +
            '"></label>',
        )
        .join('')
    $('operating').value = c.config.profile
    $('budgets').onsubmit = (e) => {
      e.preventDefault()
      let x = { profile: $('operating').value }
      for (let k of ['reserve', 'planned', 'disk', 'burst']) x[k] = +$('cfg' + k).value
      window.policyRequest = x
      send('profile', JSON.stringify(x))
      $('savedPolicy').innerText = 'Applying…'
    }
    $('choices').oninput = () => estimate()
    if (s.portable) {
      $('applyPolicy').hidden = true
      for (let id of ['operating', 'cfgreserve', 'cfgdisk', 'cfgburst']) $(id).disabled = true
    }
  }
  if (window.policyRequest && Object.keys(c.config).every((k) => c.config[k] === window.policyRequest[k])) {
    $('savedPolicy').innerText = 'Saved'
    window.policyRequest = null
  }
  estimate()
  $('groups').innerHTML =
    Object.entries(c.groups)
      .filter(([, v]) => Number.isFinite(v) && v > 0)
      .map(([k, v]) => detail(k, gb(v)) +
        (Number.isFinite(s.ram) && s.ram > 0 ? meter((100 * v) / s.ram, 'blue') : ''))
      .join('') || '<p>Footprints unavailable</p>'
  $('protection').innerHTML =
    '<div class="pair">' +
    card(
      'Recovery coverage',
      details([
        ['Queue journal', s.portable ? 'Unavailable' : c.journalOK ? 'Ready' : 'Check storage'],
        ['Last save', c.saved ? when(c.saved) : 'No queued work'],
        ['Unfinished', s.queue.filter((j) => !['Done', 'Canceled', 'Error'].includes(j.state)).length],
        ['Missing mounts', c.lost.join(', ') || 'None observed'],
        ['External projects', 'App-specific saves required'],
      ]) + (s.portable ? '' : '<button onclick="go(&quot;queue&quot;)">Manage checkpoints →</button>'),
    ) +
    card(
      'Forecast assumptions',
      '<p>RAM is an estimate from physical memory categories. Reclaimable caches, allocations and swap vary. Disk and RAM forecasts use rolling 15-second medians over up to ten minutes. Only consistent growth is projected. Battery trends restart on a power-source change.</p><p>Holds protect new managed work. They cannot save arbitrary documents or stop every crash.</p>',
    ) +
    '</div>'
  $('effects').innerHTML =
    c.effects
      .map(
        ([t, a, b]) =>
          '<div class="well"><b>' +
          when(t) +
          '</b>' +
          details([
            ['Samples', a.n + ' → ' + b.n],
            ['CPU', pc(a.cpu) + ' → ' + pc(b.cpu)],
            ['GPU', pc(a.gpu) + ' → ' + pc(b.gpu)],
            ['RAM headroom', gb(a.head) + ' → ' + gb(b.head)],
            ['Output', speed(a.rate) + ' → ' + speed(b.rate)],
            ['Client silence', num(a.wait, 1, 's') + ' → ' + num(b.wait, 1, 's')],
          ]) +
          '</div>',
      )
      .join('') || '<p>No completed observation windows. Changes in workload can affect both sides.</p>'
  $('timeline').innerHTML = c.journal
    .map(
      ([t, stage, why, x]) =>
        '<details class="well"><summary onclick="event.stopPropagation()">' +
        esc(when(t) + ' · ' + stage + ' · ' + why) +
        '</summary>' +
        details([
          ['RAM headroom', gb(x.head)],
          ['Pressure', x.pressure],
          ['Disk free', spaceGB(x.disk)],
          ['Swap out', rate(x.swap)],
          ['Battery', pc(x.charge)],
          ['CPU / GPU', pc(x.cpu) + ' / ' + pc(x.gpu)],
        ]) +
        '</details>',
    )
    .join('')
  $('askmodel').hidden = !s.broker?.online
  if (s.advice?.id === window.pendingAdvice && window.pendingAdvice) {
    $('answer').textContent = s.advice.text
  }
}
function estimate() {
  const v = $('cfgplanned').valueAsNumber
  const reserve = $('cfgreserve').valueAsNumber
  const c = s.continuity
  const target = $('budget150')
  if (!Number.isFinite(v) || !Number.isFinite(reserve) || !$('cfgplanned').validity.valid || !$('cfgreserve').validity.valid) {
    target.textContent = ''
    $('admit').textContent = 'Enter a valid request and reserve.'
    return
  }
  const limit = Math.min(reserve * 2 ** 30, 0.35 * s.ram)
  const space = Number.isFinite(c.head) && c.head >= 0 && Number.isFinite(s.ram) && s.ram > 0 && c.head <= s.ram
    ? Math.max(0, c.head - limit) : null
  const fit = space == null ? null : Math.min(v * 2 ** 30, space)
  target.innerHTML = space == null ? '' : '<div class="budgetRail150" aria-hidden="true">' +
    [s.ram - c.head, Math.min(limit, c.head), fit].map(n => '<i style="flex-basis:' +
      (100 * n / s.ram) + '%"></i>').join('') + '</div><small>RAM ' + esc(gb(s.ram)) +
    ' · Occupied ' + esc(gb(s.ram - c.head)) + ' · Reserve target ' + esc(gb(limit)) +
    ' · Fits ' + esc(gb(fit)) + '</small>'
  $('admit').textContent = c.block
    ? 'Hold · ' + c.reason.join(' · ')
    : space == null
      ? 'Insufficient sensor data'
      : v * 1073741824 <= space
        ? 'Within estimated budget · ' + gb(space - v * 1073741824) + ' left beyond reserve'
        : 'Defer · ' + gb(v * 1073741824 - space) + ' above budget'
}
function askLocal() {
  if (!$('question').value.trim()) return
  window.pendingAdvice = String(Date.now())
  $('answer').innerText = 'Waiting for the local model…'
  send('advice', JSON.stringify({ id: window.pendingAdvice, text: $('question').value }))
}
function ask(q) {
  const c = s.continuity,
    b = s.power,
    rows = aggregate(s.jobs)
  window.pendingAdvice = null
  let a =
    c.stage + ' · ' + (c.reason.join(', ') || 'No admission holds') + '. ' + assessment().lead.action
  let m = q.match(/(\d+(?:\.\d+)?)\s*(gib|gb)\b/i)
  if (m) {
    const n = +m[1] * (m[2].toLowerCase() === 'gb' ? 1e9 : 1073741824)
    a =
      (c.block || c.budget == null || n > c.budget ? 'Defer' : 'Within estimated budget') +
      ' · ' +
      gb(n) +
      ' requested, ' +
      gb(c.budget) +
      ' beyond reserve. Include cache and runtime costs.'
  } else if (/power|charg|batt|watt/i.test(q) && power143.read().direction === 'unknown') {
    const reading = power143.read()
    a = 'Power · ' + reading.label + '. ' + reading.summary
  }
  else if (/power|charg|batt|watt/i.test(q))
    a =
      'Battery ' +
      pc(b.level) +
      ' · input ' +
      w(b.input) +
      ' · demand ' +
      w(b.load) +
      ' · battery flow ' +
      w(b.net) +
      ' · sensor ' +
      ago(b.stamp) +
      '. ' +
      (batteryFlow109(b).out
        ? 'Battery is supplying power. Check the adapter and reduce new starts.'
        : 'Check current and flow together before judging charge.')
  else if (/hermes|model|token|qwen|infer|queue/i.test(q))
    a =
      'Output ' +
      speed(inferenceDisplay(s).rate) +
      ' · observed client silence ' +
      num(s.wait, 0, ' s') +
      ' · ' +
      (s.clients?.length ?? 'unknown') +
      ' local connections. ' +
      (s.wait ? 'Check competing requests under Models.' : 'Counters cannot prove queue order.')
  else if (/ram|memory|footprint/i.test(q))
    a =
      'Memory ' +
      s.pressure +
      ' · headroom ' +
      gb(c.head) +
      ' · reserve ' +
      gb(c.guard) +
      ' · largest footprint ' +
      (order(rows, 6)[0]?.[0] || 'unavailable') +
      '.'
  else if (/disk|space|storage|drive/i.test(q))
    a =
      spaceGB(s.local[1]) +
      ' free. ' +
      c.config.disk +
      ' GB reserve. Missing shares · ' +
      (c.lost.join(', ') || 'none observed')
  else if (/slow|cpu|process|gpu/i.test(q))
    a =
      'CPU ' +
      pc(s.cpu) +
      ' · GPU ' +
      pc(s.gpu) +
      ' · leading CPU group ' +
      (order(rows, 4)[0]?.[0] || 'unknown') +
      '. ' +
      a
  else if (/recover|checkpoint|fail/i.test(q))
    a =
      'Journal ' +
      (c.journalOK ? 'ready' : 'unavailable') +
      '. Verified copies recheck partial files. Save external applications separately.'
  $('answer').textContent = stamp(s.ts) + ' · ' + a
}
$('ask').onsubmit = (e) => {
  e.preventDefault()
  ask($('question').value)
}
for (let q of ['Why is it slow?', 'Can I fit 8 GiB?', 'Is inference waiting?', 'Why is power dropping?']) {
  let b = document.createElement('button')
  b.innerText = q
  b.onclick = () => {
    $('question').value = q
    ask(q)
  }
  $('quickAsk').appendChild(b)
}
function router() {
  const b = s.broker
  if (!b || !live13(s.ts, Date.now() / 1000)) {
    $('routing').textContent = b ? 'Local queue report stale' : 'No local queue report'
    return
  }
  $('routing').innerHTML =
    '<div class="spread"><h2>Local inference queue · ' +
    esc(b.message) +
    '</h2><button onclick="send(&quot;router&quot;,&quot;' +
    (b.online ? 'off' : 'on') +
    '&quot;)">' +
    (b.online ? 'Stop queue' : 'Start queue…') +
    '</button></div><p>Only clients connected to 127.0.0.1:11449/v1 are scheduled. Existing direct connections bypass this queue. Requests already running are never preempted.</p>' +
    (b.online
      ? detail('Active / waiting', b.active + ' / ' + b.waiting.length) +
        details(b.waiting.map((x) => [x.lane, x.seconds + ' s'])) +
        '<div class="pair">' +
        Object.entries(b.stats)
          .map(([k, v]) =>
            card(
              k,
              details([
                ['Requests / failures', v.count + ' / ' + v.failed],
                ['Mean wait', num(v.wait, 2, ' s')],
                ['First content incl. wait', num(v.first, 2, ' s')],
                ['Total time', num(v.elapsed, 2, ' s')],
                ['Reported output tokens', v.known ? v.tokens + ' · ' + v.known + ' responses' : 'Unavailable'],
              ]),
            ),
          )
          .join('') +
        '</div>'
      : '') +
    '<details><summary onclick="event.stopPropagation()">Routing and privacy</summary><p>Use your existing local model key for interactive work. The generated background.key in the Asterlane support folder uses the background lane. Use only trusted local clients. No prompt logging in the queue. Current session only. Timeouts before admission are excluded from averages.</p></details>'
  if (b.online)
    $('routing').insertAdjacentHTML(
      'beforeend',
      '<div class="row"><button id="finish48" onclick="send(&quot;finishQueue&quot;,&quot;' +
        (b.finish ? 'off' : 'on') +
        '&quot;)">' +
        (b.finish ? 'Cancel automatic close' : 'Close after next completed batch') +
        '</button><small>Only this local queue closes, after a final stop response and 60 seconds without clients. Incomplete requests keep it open.</small></div>' +
        (b.recent || [])
          .slice(0, 4)
          .map((x) => detail(x.lane + ' · ' + x.status, x.result))
          .join(''),
    )
}
function lineage() {
  let row = s.jobs.find((r) => String(r[1]) === selected)
  if (!row || $('group').value !== 'pids' || frozen) return
  let chain = [],
    seen = new Set(),
    cur = row
  while (cur && !seen.has(cur[1]) && chain.length < 12) {
    seen.add(cur[1])
    chain.unshift(cur[10] + ' #' + cur[1])
    cur = s.jobs.find((x) => x[1] === cur[2])
  }
  let children = s.jobs.filter((r) => r[2] === row[1])
  $('inspect').insertAdjacentHTML(
    'beforeend',
    '<div class="well"><b>Observed launch chain</b><p>' +
      esc(chain.join(' → ')) +
      '</p>' +
      detail('Direct children', children.length) +
      children
        .slice(0, 10)
        .map((r) => detail(r[10] + ' · ' + r[1], gb(r[6])))
        .join('') +
      '<small>Parent relationships do not establish every service dependency.</small></div>',
  )
}
