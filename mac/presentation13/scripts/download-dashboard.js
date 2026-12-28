function downloads85() {
  const d = s.downloads85 || {},
    m = d.mirror,
    b = d.browser || [],
    peer = orderedTransfers(d.peers || [], x => x.identity120 || JSON.stringify([x.name, x.ip])),
    flows = d.live131
  const stale = (t) => !Number.isFinite(t) || s.ts - t > 45 || t > s.ts + 10
  const quick = $('quick85')
  const models = [
    [m, 'GLM 5.3'],
    [d.deep95, 'DeepSeek V4.1 Flash'],
  ].filter(([x]) => x)
  const registered = d.registered?.rows || []
  for (const row of registered) {
    const complete = row.phase === 'complete'
    const phase = complete
      ? 'Worker reports complete'
      : s.ts - row.ts > 120
        ? 'Report stale'
        : {
            readback: 'Verifying stored data',
            receiving: 'Receiving',
            paused: 'Paused',
            failed: 'Review required',
          }[row.phase]
    models.push([
      { ...row, complete, workerPhase: row.phase, phase, readback: row.phase === 'readback', registered: true, repos: [row] },
      row.title,
    ])
  }
  const active = orderedTransfers(
      models.filter(([x]) => !x.complete),
      ([x, title]) => modelIdentity(x, title),
      ([x]) => workerStart(x),
    ),
    done = models.filter(([x]) => x.complete).sort(([a], [b]) => b.ts - a.ts)
  for (const [x, title] of active) x.clock = transferTiming(x, title, s.ts)
  const phase10 = (x) =>
    x.registered
      ? x.phase
      : x.stopped || x.mismatch
        ? x.phase
        : !x.complete && s.ts - x.ts > 120
          ? 'Report stale'
          : x.health?.checkingFiles > 0 && x.health.streams === 0 && Math.abs(s.ts - x.health.heartbeat) < 25
            ? 'Verifying stored files · 0 download streams'
            : x.phase || x.state
  const worker102 = (x, title) => {
    const h = x.health
    if (!h || x.stopped || x.mismatch || x.complete) return ''
    if (Math.abs(s.ts - h.heartbeat) > 25)
      return '<p>Worker heartbeat unavailable · last known totals only</p>'
    const age = h.idle + Math.max(0, s.ts - h.heartbeat)
    return (
      '<div class="repo85"><div class="spread"><b>NAS readback · active checks</b><strong>' +
      esc(h.checkingFiles + ' files') +
      '</strong></div>' +
      (h.checkingTotal
        ? inspectMeter(
            receivedMeter(
              cap84((100 * h.checking) / h.checkingTotal),
              grew(
                'readback/' + title + '/' + h.session,
                h.checking,
                h.checkingTotal,
                h.heartbeat,
                h.checkingFiles > 0,
              ),
              'Readback',
            ),
            title + ' readback',
            h.session,
            h.checking,
            h.checkingTotal,
            h.heartbeat,
            'Stored bytes checked in this batch',
          ) +
          '<small>' +
          esc(spaceGB(h.checking) + ' read of ' + spaceGB(h.checkingTotal) + ' in this batch') +
          '</small>'
        : '') +
      '<p>' +
      esc(
        h.streams + ' transfer workers · ' + h.retries + ' retries · activity ' + Math.round(age) + 's ago',
      ) +
      '</p><small>' +
      (age >= 180 ? 'No data movement. ' : '') +
      '' +
      esc(
        h.adaptive112
          ? h.deadline112
            ? 'Adaptive read watch from ' +
              h.warn112 +
              's · longest active deadline ' +
              h.deadline112 +
              's · retries preserve confirmed bytes.'
            : 'Adaptive recovery · no pending read. Writes and checks protected.'
          : 'Running earlier worker · 15-minute idle watchdog. Per-stream recovery starts on its next launch.',
      ) +
      '</small></div>'
    )
  }
  const transfer10 = (x, title) => {
    if (!Number.isFinite(x.received)) return '<p>Transfer total unavailable · check worker counters</p>'
    if (!Number.isSafeInteger(x.total) || x.total <= 0 || x.received < 0 || x.received > x.total)
      return '<p>Worker counters unavailable or inconsistent</p>'
    const pct = x.received < x.total ? Math.min(99.99, (100 * x.received) / x.total) : 100
    return (
      '<div class="repo85"><div class="spread"><b>' +
      (x.estimateOnly
        ? 'Last reported on disk'
        : x.retained
          ? 'Downloaded · includes retained bytes'
          : 'Reported files and partials') +
      '</b><strong>' +
      pct.toFixed(2) +
      '%</strong></div><div class="spread"><strong>' +
      esc(spaceGB(x.received) + ' of ' + spaceGB(x.total)) +
      '</strong><b>' +
      esc(spaceGB(x.total - x.received)) +
      ' left</b></div>' +
      flow111(x, title) +
      '<small>' +
      esc(
        stamp(x.asOf || x.ts) + ' · ' + spaceGB(x.received - x.verified) + ' on disk awaiting verification',
      ) +
      '</small></div>'
    )
  }
  const receiving = active.filter(([x]) => x.clock.phase === 'downloading')
  const u = d.systemUpdate
  const visible = u && s.ts >= u.ts && s.ts - u.ts <= 25 &&
    Number.isFinite(u.fraction) && u.fraction >= 0 && u.fraction <= 1
  const pct = visible ? meterPercent(100 * u.fraction) + '%' : ''
  const status = visible ? u.phase + (u.stalled ? ' · Stalled' : '') + ' · ' + pct : ''
  quick.hidden = !(receiving.length || b.length || visible)
  const strips = receiving.map(([x, n]) => {
    if (!(x.total > 0 && Number.isFinite(x.received))) return esc(n) + ' · Waiting for totals'
    const pct = cap84((100 * x.received) / x.total)
    return (
      esc(
        n +
          ' · ' +
          spaceGB(x.received) +
          ' of ' +
          spaceGB(x.total) +
          ' · ' +
          meterPercent(pct) +
          '% · ' +
          x.clock.eta,
      ) + receivedMeter(pct, x.clock.moving)
    )
  })
  if (visible) strips.push('macOS · ' + esc(status))
  if (b.length) strips.push(b.length + ' browser partials')
  mount84('quick85', '↓  Downloads ↗　' + strips.join('　'))

  if (tab !== 'downloads' || compact || $('transfers123').hidden) return
  const term = $('find85').value.trim().toLowerCase()
  renderLedger14(d, term)
  const show = visible && ('macos software update ' + u.phase).toLowerCase().includes(term)
  $('macOperation').hidden = !show
  let panel = ''
  if (show) {
    const label = 'macOS operation progress'
    const identified = u.operation && u.phaseKey && u.meterKey
    const advancing = identified && !u.stalled && u.fraction < 1 && advances14(u)
    const key = [u.meterKey, u.phaseKey || u.phase]
    const evidence = [u.phase, u.stalled ? 'Stalled' : '', identified ? '' : 'Operation continuity unavailable',
      'System-managed · progress includes preparation'].filter(Boolean).join(' · ')
    panel = '<div class="spread"><h2>macOS · Software Update</h2><b>' + esc(status) + '</b></div>' +
      inspectMeter(receivedMeter(100 * u.fraction, advancing, label, u.stalled ? 'stalled' : u.phase),
        label, key, null, null, u.ts, evidence, u.fraction) +
      '<small>Operation progress · ' + esc(new Date(u.ts * 1000).toLocaleTimeString()) + '</small>'
  }
  mount84('updateProgress', panel)
  inboundActivity(d.inbound, term)
  recovery113(term)
  if ($('resumeStatus120').textContent !== (s.resumeStatus120 || ''))
    $('resumeStatus120').textContent = s.resumeStatus120 || ''
  mount84(
    'native120',
    (orderedTransfers(s.paused120 || [])
      .map(
        (p) =>
          '<button data-task="' +
          esc(p.id) +
          '" onclick="send(\'resume120\',this.dataset.task)">Review resume · ' +
          esc(p.name) +
          '</button>',
      )
      .join('') || '') + (visible ? '' : d.updateAccess === false
        ? '<p>Software Update telemetry unavailable. Check System Settings.</p>'
        : '<p>No recent macOS progress report.</p>'),
  )
  const filter = (row) =>
    !term || [d.host, d.ip, d.network, d.route, ...row].join(' ').toLowerCase().includes(term)
  mount84(
    'summary85',
    '<div class="print84 split84">' +
      named84('This device', d.host || 'Waiting', d.ip || 'IP unavailable') +
      named84('Default route', d.route || '—', d.network || 'Unknown interface') +
      named84('Physical receive', rate52(d.rx), 'All traffic') +
      named84('Gateway', d.gateway || '—', stale(d.ts) ? 'Report unavailable' : stamp(d.ts)) +
      '</div>',
  )
  const bw = s.bandwidth107
  if (bw) {
    const line = (label, value, caption) => named84(label, value, caption)
    const legacy = !!d.deep95?.health && !d.deep95.complete && d.deep95.health.limit107 == null
    timeline111(bw)
    const flows = s.origin?.system?.flows
    const storage = flows && s.ts >= flows.ts && s.ts - flows.ts < 18 ? flows.storage445 : null
    const check = d.deep95?.health
    const reading =
      check &&
      !d.deep95.complete &&
      !d.deep95.stopped &&
      !d.deep95.mismatch &&
      s.ts >= check.heartbeat &&
      s.ts - check.heartbeat <= 25 &&
      check.checkingFiles > 0
    const context = reading
      ? '<p><b>DeepSeek · verifying stored data</b>　' +
        esc(
          check.checkingFiles +
            ' files · ' +
            check.streams +
            ' download streams · ' +
            spaceGB(check.checking) +
            ' of ' +
            spaceGB(check.checkingTotal) +
            ' read in this batch',
        ) +
        '</p>'
      : ''
    const fileTraffic = storage
      ? '<p><b>File service · TCP 445</b>　↓ ' +
        esc(rate52(storage.rx)) +
        '　↑ ' +
        esc(rate52(storage.tx)) +
        ' · all interfaces · includes other file operations</p>'
      : ''

    const body =
      '<div class="card unit85"><div class="spread"><h2>Bandwidth</h2><b>' +
      esc(bw.enabled ? bw.mode : 'Observe · pacing off') +
      ' · ' +
      esc(bw.route || 'Route pending') +
      '</b></div>' +
      '<div class="print84 split84">' +
      line('Link receive', rate52(bw.rx), 'All traffic · includes NAS reads') +
      line('Link send', rate52(bw.tx), 'Includes NAS writes') +
      line(
        'Managed payload',
        rate52(bw.managed),
        bw.clients + (bw.clients === 1 ? ' active pool' : ' active pools'),
      ) +
      line('SSH traffic', rate52(bw.ssh), 'Both directions') +
      '</div>' +
      context +
      fileTraffic +
      '<p>Managed HTTP · active samples ' +
      (bw.avg == null ? 'pending' : rate52(bw.avg) + ' average · ' + rate52(bw.peak) + ' peak') +
      '</p>' +
      orderedTransfers(bw.groups || [], ([pid, k]) => JSON.stringify([k, pid]))
        .map(
          ([pid, k, n, r]) =>
            '<p><b>' +
            esc(k === 'deep' ? 'DeepSeek' : k) +
            '</b> · PID ' +
            pid +
            ' · ' +
            n +
            ' active · ' +
            rate52(r) +
            '</p>',
        )
        .join('') +
      orderedTransfers(s.handoff110 || [], x => x.id113)
        .map(
          (x) =>
            '<p style="overflow-wrap:anywhere">' +
            esc(
              x.host +
                ' · ' +
                (x.state.startsWith('Retry in')
                  ? 'Retry in ' + Math.max(0, x.retryAt - s.ts) + 's'
                  : x.state) +
                ' · ' +
                x.size +
                ' bytes · ' +
                stamp(x.start) +
                (x.end ? ' → ' + stamp(x.end) : '') +
                (x.sha ? ' · Local SHA-256 ' + x.sha : ''),
            ) +
            '</p>' +
            progress87(
              x.total > 0 ? x.size / x.total : null,
              x.host + ' transfer',
              !x.end && !/retry|waiting|review|saved|paused|error/i.test(x.state),
              x.size,
              x.total,
              s.ts,
              x.id113,
              x.state,
            ),
        )
        .join('') +
      '<p>' +
      esc(bw.reason) +
      ' · ' +
      (bw.enabled
        ? bw.active +
          ' HTTP active · ' +
          bw.streams +
          (bw.streams === 1 ? ' slot per worker · ' : ' slots per worker · ') +
          bw.copies +
          ' copy slots per pool' +
          (bw.cap ? ' · ' + rate52(bw.cap) + ' target per pool' : '')
        : 'Original worker limits') +
      '</p>' +
      '<small>' +
      esc(
        (legacy
          ? 'DeepSeek is finishing with the previous worker. Adaptive control begins at its next launch. '
          : '') +
          'Managed HTTP retries only the affected read after 24–180 seconds based on measured block times and current load. Independent applications are observed only. Slot changes apply at file boundaries. Pacing can change mid-file. Link rates are not internet capacity.',
      ) +
      '</small>' +
      (bw.events?.length
        ? '<p>' +
          bw.events
            .slice(0, 3)
            .map(([t, a, b, why]) => esc(stamp(t) + ' · ' + a + ' → ' + b + ' · ' + why))
            .join('<br>') +
          '</p>'
        : '') +
      '</div>'
    mount84('bandwidth107', body)
  }
  const date106 = (t) => (t ? new Date(t * 1000).toLocaleString() : 'Unavailable')
  const tick = (k, t) => '<div><small>' + k + '</small>' + esc(date106(t)) + '</div>'
  const refreshed = refreshAt106 && d.ts >= refreshAt106
  $('time106').textContent =
    (refreshed ? 'Refreshed · ' : refreshAt106 ? 'Refreshing… · ' : '') +
    'Automatic scan every 2 s · ' +
    date106(d.ts) +
    (stale(d.ts) ? ' · Stale' : '')
  if (refreshed && Date.now() / 1000 - refreshAt106 > 10) refreshAt106 = 0
  const repo = (r) =>
    '<div class="rec106"><b>' +
    esc(r.name) +
    '</b><div class="spread"><strong>Checksum verification</strong><b>' +
    esc(spaceGB(r.done)) +
    ' checked</b></div><small>' +
    esc(
      r.shards +
        ' of ' +
        r.expected +
        ' shards · ' +
        r.checked +
        ' of ' +
        r.files +
        ' files verified in this pass',
    ) +
    '</small><div class="ticks106">' +
    tick('First recorded check', r.first) +
    tick(r.checked === r.files ? 'Verification finished' : 'Latest verified file', r.last) +
    '</div><p>' +
    esc(
      r.sha +
        ' SHA-256 · ' +
        (r.checked - r.sha) +
        ' Git blob IDs · Revision ' +
        String(r.revision || 'unknown').slice(0, 12),
    ) +
    '</p></div>'
  const render = ([x, title]) => {
    const card = '<div class="card unit85" data-key="' + esc(modelIdentity(x, title)) + '"><div class="spread"><h2>'
    const timing =
      x.clock && !x.complete
        ? '<p class="timeModel">' + esc(x.clock.start) + '<br><strong>' + esc(x.clock.eta) + '</strong></p>'
        : ''
    const phase = phase10(x),
      moving = x.clock?.moving
    if (x.registered) {
      if (!filter([title, x.app, x.destination, phase])) return ''
      if (!Number.isSafeInteger(x.total) || x.total <= 0 || !Number.isSafeInteger(x.received) ||
          x.received < 0 || x.received > x.total)
        return card + esc(title) + '</h2></div><p>Worker counters unavailable or inconsistent</p></div>'
      const receipt = x.complete
        ? 'Worker reports complete · review publisher receipt'
        : 'Worker report · last observation'
      return (
        card +
        esc(title) +
        '</h2><b class="' +
        (moving ? 'pulse106' : '') +
        '">' +
        esc(phase) +
        '</b></div>' +
        timing +
        '<p>' +
        esc(x.destination + ' · ' + x.app + ' · ' + date106(x.ts)) +
        '</p>' +
        inspectMeter(
          receivedMeter(cap84((100 * x.received) / x.total), x.clock?.moving, title + ' received',
            x.mismatch ? 'mismatch' : x.workerPhase === 'failed' ? 'failed' : x.clock?.phase),
          title + ' received',
          modelIdentity(x, title),
          x.received,
          x.total,
          x.ts,
          workerEvidence109(x, [phase, x.clock?.eta].filter(Boolean).join(' · ')),
        ) +
        '<div class="spread"><strong>' +
        esc(spaceGB(x.received) + ' of ' + spaceGB(x.total)) +
        '</strong><b>' +
        meterPercent((100 * x.received) / x.total) +
        '%</b></div><p>' +
        esc(
          x.checked + ' of ' + x.files + ' files checked · ' + spaceGB(x.verified) + ' verified by worker',
        ) +
        '</p><small>' +
        esc(receipt + ' · ' + x.revision.slice(0, 12)) +
        '</small></div>'
      )
    }
    const matches = x.repos.filter((r) => filter([r.name, 'Model mirror', title, 'Model storage', 'Python', phase]))
    if (!matches.length) return ''
    return (
      card +
      title +
      '</h2><b class="' +
      (moving ? 'pulse106' : '') +
      '">' +
      esc(x.complete ? '✓ Verified' : phase) +
      '</b></div>' +
      timing +
      '<p>Model storage · ' +
      (x.complete ? 'Completed ' : 'Worker report ') +
      esc(date106(x.ts)) +
      ' · ' +
      x.issues +
      ' outstanding errors</p>' +
      (x.complete
        ? '<small>Matched the worker’s saved checksums to the pinned manifests. No new disk hash on refresh.</small>'
        : x.mismatch
          ? '<b>Manifest check failed. Review before use.</b>'
          : (x.stopped ? '<p>Last known figures · waiting for automatic recovery.</p>' : '') +
            transfer10(x, title)) +
      matches.map(repo).join('') +
      worker102(x, title) +
      '</div>'
    )
  }
  const sections = [
    ['downloading', 'Receiving'],
    ['checking', 'Verification · stored files'],
    ['review', 'Waiting or needs review'],
  ]
  const groups = sections
    .map(([id, label]) => {
      const cards = active
        .filter(([x]) => x.clock.phase === id)
        .map(render)
        .join('')
      return cards ? '<div data-phase="' + id + '"><h2>' + label + '</h2>' + cards + '</div>' : ''
    })
    .join('')
  mount84(
    'mirror85',
    groups ||
      '<p>' +
        (d.flags?.length
          ? esc(d.flags.join(' · '))
          : term
            ? 'No active mirrors match'
            : 'No active model transfers') +
        '</p>',
  )
  $('done106').hidden = !done.length
  $('title106').textContent =
    'Completed model archives · ' +
    done.reduce((n, [x]) => n + x.repos.length, 0) +
    ' repositories　·　' +
    done.map(([x, n]) => n + ' · ' + date106(x.ts)).join(' · ')
  mount84('past106', done.map(render).join('') || '<p>No matching completed transfers</p>')
  app91()
  browser87(b, term, filter, stale, d)
  downloadHistory88()
  mount84(
    'remote85',
    '<div class="card unit85"><h2>Paired devices</h2>' +
      (peer.length
        ? peer
            .filter((x) =>
              filter([
                x.name,
                x.ip,
                x.view?.host,
                x.view?.network,
                x.view?.ip,
                ...(Array.isArray(x.view?.apps) ? x.view.apps : []),
                ...(Array.isArray(x.view?.partials) ? x.view.partials.map((z) => z?.name) : []),
                ...(Array.isArray(x.view?.items) ? x.view.items.map((z) => z?.name) : []),
              ]),
            )
            .map((x) => {
              const v = x.view,
                old = stale(v?.ts)
              return (
                '<div class="repo85"><b>' +
                esc(x.name) +
                ' · ' +
                esc(x.ip) +
                '</b><p>' +
                esc(
                  !v
                    ? 'Unavailable or sharing off'
                    : old
                      ? 'Last report stale'
                      : [
                          v.host,
                          v.network,
                          v.route,
                          v.ip,
                          rate52(v.rx),
                          v.partialCount + ' partials',
                          ...(Array.isArray(v.apps) ? v.apps : []),
                        ].join(' · '),
                ) +
                '</p>' +
                (!old && Array.isArray(v.items) && !stale(v.mirrorTime)
                  ? orderedTransfers(v.items, r => r?.name)
                      .filter(
                        (r) =>
                          r &&
                          typeof r.name === 'string' &&
                          Number.isFinite(r.total) &&
                          Number.isFinite(r.done),
                      )
                      .slice(0, 4)
                      .map(repo)
                      .join('')
                  : '') +
                (!old && Array.isArray(v.partials)
                  ? orderedTransfers(v.partials, y => JSON.stringify([y?.app, y?.name]))
                      .slice(0, 6)
                      .map(
                        (y) =>
                          '<p>' +
                          esc(y?.app) +
                          ' · ' +
                          esc(y?.name) +
                          ' · ' +
                          esc(spaceGB(Number(y?.size))) +
                          '</p>',
                      )
                      .join('')
                  : '') +
                '</div>'
              )
            })
            .join('')
        : '<p>No transfer feeds configured. Sharing requires an authenticated peer and explicit permission on the reporting device.</p>') +
      '</div>',
  )
  receiving119(flows, filter)
}

function inboundActivity(report, term) {
  const fresh = current85() && Array.isArray(report?.rows) && s.ts >= report.ts && s.ts - report.ts < 18
  const rows = fresh ? report.rows.filter(([name, pid, bytes, at, seconds]) =>
    seconds > 0 && bytes > 0 && at <= s.ts && s.ts - at <= 120 &&
    (name + ' ' + pid).toLowerCase().includes(term)) : []
  const current = r => r[3] >= report.ts - 1
  const rate = r => Math.round(r[2] / r[4])
  rows.sort((a, b) => b[3] - a[3] || rate(b) - rate(a))
  const active = rows.filter(current)
  const text = fresh ? active.length + ' receiving · ' + new Date(report.ts * 1000).toLocaleTimeString()
    : 'Process counters unavailable'
  mount84('inboundSummary', '<div class="spread"><small>Processes with received bytes</small><b>' + esc(text) +
    '</b></div><p>' + esc(active.slice(0, 3).map(r => r[0] + ' ↓ ' +
      rate(r).toLocaleString() + ' B/s').join('　·　')) +
    '</p><small>One process can use several connections. Recent rows include receivers that have since stopped.</small>')
  const box = $('inboundRows')
  const top = box.scrollTop
  mount84('inboundRows', rows.length ?
    '<table><thead><tr><th>Process · PID</th><th>Received in sample</th><th>Current rate</th><th>Last received</th></tr></thead><tbody>' +
    rows.map(r => {
      const x = {app:r[0], pid:r[1], ts:r[3], rx:rate(r), birth:current(r) ? report.births?.[r[1]] : null}
      return flowRow119(x) + '<td>' + flowLink119('process', x.app + ' · ' + x.pid) + '</td><td>' +
      Number(r[2]).toLocaleString() + ' B / ' + Number(r[4]) + ' s</td><td>' +
      (current(r) ? rate(r).toLocaleString() + ' B/s' : 'Recent') + '</td><td>' +
      esc(new Date(r[3] * 1000).toLocaleTimeString()) + '</td></tr>'}).join('') +
    '</tbody></table>' : '<p>' + (fresh ? 'No matching samples' : 'Waiting for fresh process counters') + '</p>')
  box.scrollTop = top
}
