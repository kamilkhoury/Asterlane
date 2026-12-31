function act46(ids, label = 'Controls') {
  return (
    '<button type="button" class="act46" onclick="event.stopPropagation();panel46([' +
    ids.filter(Number.isInteger).join(',') +
    '])">' +
    esc(label) +
    '</button>'
  )
}
function adjustmentSummary126(c) {
  if (!c.enabled) return 'Observe only'
  const count = confirmedReductions(c)
  if (count != null) return count + ' adjusted · ' + (c.reason || 'Watching')
  const partial = priorityCurrent() && c.errors?.length && !c.errors.includes('offline') &&
    c.active?.filter(pid => c.ids?.[pid] && !c.errors.includes(String(pid))).length
  return partial ? 'Partial readback · ' + partial + ' confirmed · total unknown' : 'Priority readback unavailable'
}
function protection50() {
  if (s.portable) return '<p>Managed workers and launch rules require the Mac supervisor.</p>'
  const g = s.security,
    c = s.control || {},
    q = s.queue || [],
    rules = g?.rules || [],
    bad = !g || g.error
  const held = q.filter((x) => ['Waiting', 'Paused'].includes(x.state)).length
  const levels =
    detail('01  Observe', (s.jobs || []).length + ' processes') +
    detail(
      '02  Optimize',
      adjustmentSummary126(c),
    ) +
    detail('03  Suspend', held + ' paused or waiting · ' + (s.admission ? 'Queue open' : 'Admission held')) +
    detail(
      '04  Retire',
      q.filter((x) => x.worker).length +
        ' digest workers · ' +
        (c.enabled ? 'Service drain enabled' : 'Service drain off'),
    ) +
    detail('05  Contain', bad ? 'Policy unavailable' : rules.length + ' supervised launch rules')
  const list = rules
    .map(
      ([id, path, hash, pids]) =>
        '<div style="overflow-wrap:anywhere;padding:10px 0;border-top:1px solid #626c7855"><strong>' +
        esc(path) +
        '</strong><p>SHA-256 ' +
        esc(hash) +
        '</p>' +
        (pids.length
          ? '<p class="amber">Already running at this path · PID ' + esc(pids.join(', ')) + ' · preserved</p>'
          : '') +
        (Number.isSafeInteger(id)
          ? '<button onclick="send(&quot;allow&quot;,' + id + ')">Remove rule…</button>'
          : '') +
        '</div>',
    )
    .join('')
  const actions = (g?.recent || []).map(([t, a, n]) => detail(stamp(t) + ' · ' + a, n)).join('')
  const retire = (s.events || [])
    .filter((x) => String(x[1]).startsWith('Digest received'))
    .slice(0, 3)
    .map((x) => detail(stamp(x[0]), x[1]))
    .join('')
  return (
    '<div id="shield50" class="pair">' +
    card(
      'Continuity controls',
      levels +
        '<p>Checks pause between chunks. Digest workers exit after verified delivery. Opt-in services must release work, then confirm a drain after 60 seconds. Other applications stay open.</p>' +
        retire,
    ) +
    card(
      'Supervised launches',
      '<p>Rules apply to direct commands run through completion.py. Finder, system launches, child commands and running apps remain outside enforcement.</p>' +
        (bad
          ? '<p class="amber">Policy unreadable · check the local database</p>'
          : '<button id="block50" onclick="send(&quot;deny&quot;)">Block executable…</button>') +
        list +
        actions,
    ) +
    '</div>'
  )
}
function receipts48() {
  const c = s.completion || {},
    sys = c.system || {},
    recent = c.runs || [],
    q = s.queue || [],
    b = s.broker || {}
  const result = recent
    .map(([t, p, k, x]) =>
      detail(stamp(t) + ' · ' + k + ' #' + p, x === 0 ? 'Exit 0' : x < 0 ? 'Signal ' + -x : 'Exit ' + x),
    )
    .join('')
  const ended = (c.ended || [])
    .slice(0, 6)
    .map(([t, p, n, v]) => detail(stamp(t) + ' · ' + n + ' #' + p, v))
    .join('')
  const reported = q
    .slice(-6)
    .reverse()
    .map((x) => detail(x.kind + ' · ' + x.id, x.outcome || x.state))
    .join('')
  const replies = (b.recent || [])
    .slice(0, 5)
    .map((x) => detail(x.lane + ' · ' + x.status, x.result))
    .join('')
  const head = card(
    'Completion evidence',
    details([
      ['Time Machine', sys.backup],
      ['Pending print jobs', sys.printing],
      ['Sleep assertions · PIDs', sys.holders?.join(', ') || 'None observed'],
      ['System sample', ago(sys.at)],
    ]) +
      reported +
      replies,
  )
  const tail = card(
    'Command results',
    result ||
      '<p>' +
        (c.runs === null
          ? 'Receipt database unavailable'
          : 'No supervised command has reported a result yet.') +
        '</p>',
  )
  return (
    protection50() +
    '<div class="pair">' +
    head +
    tail +
    '</div>' +
    card('Process exits · this session', ended || '<p>No exits confirmed yet.</p>') +
    '<p>A process can exit after an error. Confirmed command results require the Asterlane command wrapper. Quiet apps and unknown outcomes are preserved.</p>'
  )
}
function extra46() {
  if (!compact && tab === 'continuity' && $('proof48')) $('proof48').innerHTML = receipts48()

  power46()
  const groups = new Map()
  for (const r of s.jobs) {
    if (!groups.has(r[0])) groups.set(r[0], [])
    groups.get(r[0]).push(r[1])
  }
  const grouped = aggregate(s.jobs)
  const link = (k) => {
    const g = order(grouped, k)[0]
    return g ? act46(groups.get(g[0]), heads[k] + ' · ' + g[0]) : ''
  }
  const inference = s.jobs
    .filter((r) => r[0] === 'Qwen · Local' || s.clients?.some((x) => x.pid === r[1]))
    .map((r) => r[1])
  const sustained = Object.keys(s.life?.hot || {}).map(Number)
  $('quick46').innerHTML =
    '<button class="act46" onclick="go(&quot;continuity&quot;);$(&quot;proof48&quot;).scrollIntoView({block:&quot;center&quot;})">Completion &amp; protection</button>' +
    (sustained.length ? act46(sustained, 'Sustained load · ' + sustained.length) : '') +
    (inference.length ? act46(inference, 'Inference controls') : '') +
    link(4) +
    link(6) +
    link(8)
  if (compact) return
  if (tab === 'inference' && inference.length)
    $('inferenceBody').insertAdjacentHTML('afterbegin', act46(inference, 'Control model & clients'))
  if (tab === 'storage')
    $('traffic').insertAdjacentHTML('beforeend', '<div class="row">' + link(7) + link(8) + '</div>')
  if (tab === 'overview') $('insights').insertAdjacentHTML('beforeend', link(6) + link(11) + link(8))
}

function launches54(o) {
  if (!o?.rows) return note53('Launch telemetry unavailable for this sample.')
  const peers = Object.entries(o.totals),
    rows = Object.values(o.rows).sort((a, b) => (b[3] ?? -1) - (a[3] ?? -1))
  const q = o.queue
  const panel = q
    ? card(
        'Shared queue · ' + q.cap + ' admission limit',
        note53(
          q.reason +
            ' · ' +
            q.counts[0] +
            ' type checks · ' +
            q.counts[1] +
            ' test runs · ' +
            q.duplicates +
            ' duplicate requests declined. Includes detected external jobs. Only registered launches wait.',
        ) + table53(['PID', 'Origin', 'Class', 'Age (s)', 'Decision'], q.rows),
      )
    : note53('Shared admission unavailable')
  return (
    panel +
    card(
      'Incoming SSH · ' + (o.sessions == null ? 'Unavailable' : o.sessions + ' sessions'),
      note53(
        (o.socketState === 'Unavailable' ? 'No TCP report. Inspect Network → Coverage' : o.state) + ' · Addresses can belong to the same machine. One core = 100%. Missing intervals excluded.',
      ) +
        table53(
          ['Peer', 'Processes', 'Measured', 'CPU cores'],
          peers.map(([addr, [n, c, m]]) => [addr, n, m, m ? (c / 100).toFixed(2) : '—']),
        ),
    ) +
    card(
      'Launch chains · ' + rows.length,
      note53(
        'SSH trees, Git, Node and busy processes. Unconfirmed means no verified SSH link. Short jobs can escape sampling. Priorities affect scheduling, not concurrency.',
      ) +
        table53(
          ['Task', 'CPU', 'Peer', 'Policy', 'Launch chain'],
          rows.map(([name, label, peer, c, path, why]) => [
            name + ' · ' + label,
            c == null ? '—' : pc(c),
            peer,
            why,
            path,
          ]),
        ),
    )
  )
}
const views53 = {
  checks: 'Integrity',
  origins: 'Launches',
  network: 'Traffic',
  baseline: 'Baselines',
  replay: 'Replay',
  health: 'Hardware',
  energy: 'Energy',
  effects: 'Outcomes',
  cost: 'Monitor',
}
let view53 = 'checks',
  cursor53 = null
const units53 = {
  cpu: ['CPU', '%'],
  gpu: ['GPU', '%'],
  head: ['RAM headroom', ' GiB'],
  rate: ['Generation', ' t/s'],
  watts: ['System load', ' W'],
  wait: ['Wait', ' s'],
  traffic: ['Traffic', ' MB/s'],
  cost: ['Collection', ' ms'],
}
const table53 = (h, rows) =>
  '<div class="scroll"><table><thead><tr>' +
  h.map((x) => '<th>' + esc(x) + '</th>').join('') +
  '</tr></thead><tbody>' +
  rows.map((r) => '<tr>' + r.map((v) => '<td>' + esc(v) + '</td>').join('') + '</tr>').join('') +
  '</tbody></table></div>'
const note53 = (x) => '<small>' + esc(x) + '</small>',
  time53 = (t) => new Date(t * 1000).toLocaleString()
function openReview53(k, force = false) {
  const closing = !force && !$('expanded53').hidden && view53 === k
  view53 = k
  $('expanded53').hidden = closing
  $('open53').setAttribute('aria-expanded', String(!closing))
  show53()
}
$('tabs53').innerHTML = Object.entries(views53)
  .map(
    ([k, label]) =>
      '<button data-tab="' + k + '" onclick="view53=this.dataset.tab;show53()">' + label + '</button>',
  )
  .join('')
function traffic53(n) {
  const p = n.probe || {},
    rows = n.apps || [],
    msg = !n.enabled
      ? 'Gateway probes off'
      : !n.eligible
        ? 'No eligible private IPv4 gateway'
        : !p.sent
          ? 'Waiting for a complete probe'
          : !p.replies
            ? 'No replies · ICMP may be blocked'
            : p.replies + ' / ' + p.sent + ' replies · ' + ago(p.at)
  const links = (n.events || [])
    .map(([at, a, b, label]) => detail(stamp(at) + ' · ' + label, a + ' → ' + b))
    .join('')
  const switcher =
    '<button onclick="send(&quot;gateway53&quot;,&quot;' +
    (n.enabled ? 'off' : 'on') +
    '&quot;)">' +
    (n.enabled ? 'Disable gateway check' : 'Enable gateway check') +
    '</button>'
  return (
    '<div class="pair">' +
    card(
      'Local gateway · ' + esc(n.route || 'Unknown'),
      details([
        ['Mean round trip', num(p.latency, 2, ' ms')],
        ['Mean successive variation', num(p.jitter, 2, ' ms')],
        ['Unanswered probes', num(p.loss, 1, '%')],
        ['TCP retransmitted', n.ready ? rate52(n.retrans) : '—'],
      ]) +
        note53(msg) +
        switcher +
        note53(
          'Four echo requests per minute to a private router. No internet test. TCP retransmissions use separate process counters.',
        ) +
        links,
    ) +
    card(
      'Traffic by process',
      note53(
        (n.errors || []).join(' · ') || 'nettop · ' + ago(n.at) + ' · includes local and virtual traffic',
      ) +
        (rows.length
          ? table53(
              ['Process', 'PID', '↓ In', '↑ Out', 'Retry'],
              rows.map(([name, pid, a, b, r]) => [name, pid, rate52(a), rate52(b), rate52(r)]),
            )
          : note53(n.ready ? 'No change in observed counters.' : 'Waiting for paired samples.')) +
        note53('Top 12 by traffic. Counters may overlap between apps and system services.'),
    ) +
    '</div>'
  )
}
function replay53(v) {
  const events = v.events || [],
    frames = v.frames || [],
    sel = $('event53')
  const fingerprint = JSON.stringify(events)
  if (sel.dataset.state !== fingerprint) {
    sel.innerHTML = events
      .map(
        ([at, label]) =>
          '<option value="' + Number(at) + '">' + esc(time53(at) + ' · ' + label) + '</option>',
      )
      .join('')
    sel.dataset.state = fingerprint
    sel.value = String(v.selected)
  }
  if (!frames.length)
    return note53(
      'No recorded incidents yet. Bookmark now to capture 30 seconds on either side of this point.',
    )
  const t = v.selected,
    center = frames.findIndex((f) => f.t === t),
    i = frames.findIndex((f) => f.t === cursor53),
    j = i < 0 ? Math.max(0, center) : i,
    f = frames[j]
  const bars = frames
    .map(
      (x, k) =>
        '<button onclick="cursor53=' +
        Number(x.t) +
        ';show53()" data-mark="' +
        (t === x.t) +
        '" aria-pressed="' +
        (k === j) +
        '" title="' +
        esc(stamp(x.t) + ' · ' + pc(x.cpu)) +
        '" aria-label="Frame ' +
        (k + 1) +
        '" style="height:' +
        Math.max(8, Math.min(100, x.cpu || 0)) +
        '%"></button>',
    )
    .join('')
  return (
    '<div class="pair">' +
    card(
      'CPU · ' + esc(stamp(t)),
      '<div id="frames53">' +
        bars +
        '</div>' +
        note53(
          'Select a bar to inspect a snapshot. Amber marks the event. ' +
            (s.ts - t < 30 ? 'Recording the following 30 seconds.' : 'Gaps have no readings.'),
        ) +
        detail('Frame time', stamp(f.t) + ' · ' + (f.t - t) + 's') +
        detail('State', f.profile + ' / ' + f.stage) +
        detail('Top measured CPU', f.top ? f.top + ' · ' + pc(f.topCpu) : '—'),
    ) +
    card(
      'At this point',
      details([
        ['CPU / GPU', pc(f.cpu) + ' / ' + pc(f.gpu)],
        ['RAM headroom', num(f.head, 2, ' GiB')],
        ['Load', w(f.watts)],
        ['Route / last RTT', (f.route || '—') + ' / ' + num(f.latency, 1, ' ms')],
        ['Priority leases / power stage', f.controls[0] + ' / ' + f.controls[1]],
        ['Admission', f.controls[2] ? 'Held' : 'Open'],
        ['Checks', f.issues.join(' · ') || 'No conflicts'],
      ]),
    ) +
    '</div>'
  )
}
function show53() {
  if (!s || compact) return
  const v = s.review,
    available = !!v && !s.portable
  $('review53').hidden = !available
  $('network53').hidden = !available
  if (!available) {
    if (!s.portable) {
      $('review53').hidden = false
      $('summary53').textContent = 'Review journal unavailable'
      $('open53').disabled = $('mark53').disabled = true
      $('expanded53').hidden = true
    }
    return
  }
  $('open53').disabled = $('mark53').disabled = false
  if (tab === 'network') $('network53').innerHTML = traffic53(v.network) + launches54(s.origin)
  if (tab !== 'overview') return
  const r = s.checks || [],
    h = v.health,
    c = v.cost,
    bad = r.filter((x) => ['Conflict', 'Stale', 'Pending'].includes(x[2]))
  const change = v.network.events?.[0],
    hint =
      change && s.ts - change[0] < 60
        ? ' · ' + (change[1] === change[2] ? 'Gateway changed' : change[1] + ' → ' + change[2])
        : ''
  $('summary53').textContent =
    (bad.length
      ? bad.map((x) => x[0] + ' ' + x[2].toLowerCase()).join(' · ')
      : r.length
        ? 'No flagged conflicts'
        : 'No checks available') +
    ' · ' +
    r.filter((x) => x[2] === 'Matched').length +
    ' paired · ' +
    c.ms +
    ' ms' +
    hint +
    (h.alerts.length ? ' · ' + h.alerts[0] : '')
  const loads54 = Object.values(s.origin?.totals || {})
  $('summary53').textContent +=
    ' · SSH ' +
    (loads54.some((x) => x[2])
      ? (loads54.reduce((v, x) => v + x[1], 0) / 100).toFixed(2) + ' cores'
      : s.origin?.sessions
        ? 'sampling'
        : s.origin?.state === 'Live' && s.origin.sessions === 0
          ? 'no linked jobs'
          : 'unknown')
  if (s.origin?.queue)
    $('summary53').textContent +=
      ' · ' + s.origin.queue.rows.filter((r) => r[4] !== 'Running').length + ' queued'
  $('summary53').className = bad.length || h.alerts.length ? 'warn53' : ''
  $('open53').setAttribute('aria-expanded', String(!$('expanded53').hidden))
  if ($('expanded53').hidden) return
  for (const button of $('tabs53').children)
    button.setAttribute('aria-pressed', String(button.dataset.tab === view53))
  $('selector53').hidden = view53 !== 'replay' || !v.events.length
  let out = ''
  if (view53 === 'origins') out = launches54(s.origin)
  if (view53 === 'checks')
    out =
      table53(
        ['Reading', 'Source', 'Result', 'Age', 'Evidence'],
        r.map(([k, source, state, reason, a]) => [k, source, state, a == null ? '—' : a + 's', reason]),
      ) +
      note53(
        'Matched compares paired readings. Checked tests consistency. Single means one source. A conflict can come from different sample times. CPU, GPU or RAM conflicts release automatic priority leases.',
      )
  if (view53 === 'network') out = traffic53(v.network)
  if (view53 === 'baseline')
    out = card(
      'Usual readings · ' + esc(s.profile),
      table53(
        ['Measure', 'Samples', 'Median', 'Now', 'Review'],
        v.baseline.map(([k, n, m, x, flag]) => [
          units53[k][0],
          n,
          num(m, 1, units53[k][1]),
          num(x, 1, units53[k][1]),
          flag ? 'Deviation' : x == null ? 'No reading' : m == null ? 'Learning' : 'Within band',
        ]),
      ) +
        note53(
          'At least 20 earlier samples per workload profile. Limits use median absolute deviation and minimum margins. Flags are advisory.',
        ),
    )
  if (view53 === 'replay') out = replay53(v)
  if (view53 === 'energy')
    out = card(
      'Process energy · interval average',
      table53(
        ['Task', 'PID', 'Estimated W', 'Observed share'],
        v.energy.rows.map(([name, pid, x]) => [
          name,
          pid,
          num(x, 3),
          v.energy.total ? pc((x * 100) / v.energy.total) : '—',
        ]),
      ) +
        note53(
          v.energy.n +
            ' tasks with paired macOS energy counts · ' +
            num(v.energy.total, 2, ' W') +
            ' observed. Whole-system load ' +
            power143.read().load +
            '. Process shares exclude inaccessible tasks and unassigned hardware.',
        ),
    )
  if (view53 === 'health')
    out =
      '<div class="pair">' +
      card(
        'Internal storage',
        details([
          ['SMART', h.status],
          ['Wear used', pc(h.wear)],
          ['Spare / threshold', pc(h.spare) + ' / ' + pc(h.threshold)],
          ['Media errors', h.errors],
          ['To 90% wear', h.wearDays == null ? 'No forecast' : h.wearDays + ' days'],
        ]),
      ) +
      card(
        'Battery & heat',
        details([
          ['Maximum capacity', pc(h.capacity)],
          ['To 80% capacity', h.batteryDays == null ? 'No forecast' : h.batteryDays + ' days'],
          ['Thermal state', s.thermal],
          ['Serious / critical samples', v.hot + ' of ' + v.samples],
          ['Recorded days', h.days],
        ]),
      ) +
      '</div>' +
      note53(
        h.alerts.join(' · ') ||
          'Forecasts require 7 daily observations, a consistent trend and a threshold within 180 days. These are review thresholds, not failure dates.',
      )
  if (view53 === 'effects')
    out =
      note53(
        '30 seconds before and after each priority, power stage or queue change. Observed changes do not establish causation. Pending: ' +
          v.pending,
      ) +
      (v.effects.length
        ? v.effects
            .map((x) =>
              card(
                esc(stamp(x.t) + ' · ' + x.action),
                '<b>' +
                  esc(x.label) +
                  '</b>' +
                  Object.entries(x.pairs)
                    .map(([k, [a, b]]) =>
                      detail(units53[k][0], num(a, 1, units53[k][1]) + ' → ' + num(b, 1, units53[k][1])),
                    )
                    .join(''),
              ),
            )
            .join('')
        : note53('No completed comparisons yet.'))
  if (view53 === 'cost')
    out = card(
      'Monitor overhead',
      details([
        ['CPU · share of host capacity', num(c.cpuHost, 2, '%')],
        ['CPU · one core = 100%', num(c.cpu, 2, '%')],
        ['Processes with CPU readings', c.tasks > 0 && Number.isInteger(c.cpuTasks)
          ? c.cpuTasks + ' of ' + c.tasks + (c.cpuTasks < c.tasks ? ' · partial' : '') : '—'],
        ['Resident memory', gb(c.rss)],
        ['Accounted power', num(c.watts, 3, ' W')],
        ['Writes', rate52(c.write)],
        ['Elapsed before journal review', num(c.preReviewMs, 0, ' ms')],
        ['Elapsed before serialization', num(c.ms, 0, ' ms')],
        ['Sample interval', num(c.interval, 2, ' s')],
      ]) +
        note53(
          'CPU covers measured members of the app and sampler process tree. Detached WebKit helpers and short-lived tasks can be missed. Shared memory can overlap. Both elapsed times start at sample collection and include waits. Rendering is excluded.',
        ),
    )
  $('output53').innerHTML = out
}
