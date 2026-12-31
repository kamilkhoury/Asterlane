let view60 = 'Capacity'
const titles60 = ['Capacity', 'Workloads', 'Network I/O', 'Decisions', 'Capabilities', 'Peers']
$('views60').innerHTML = titles60
  .map((k) => '<button onclick="view60=this.textContent;opsPaint60()">' + k + '</button>')
  .join('')
function opsPaint60() {
  if (!s || tab !== 'overview') return
  const u = s.origin?.system,
    q = s.origin?.queue,
    el = $('signal60')
  el.textContent =
    u && q
      ? q.free +
        ' free · ' +
        q.used +
        ' in use · ' +
        q.rows.filter((x) => x[4] !== 'Running').length +
        ' waiting · ' +
        (q.free ? q.reason : q.cap ? 'At capacity' : q.reason)
      : 'Measurements unavailable'
  el.classList.toggle('hold60', !q?.free)
  if (!$('ops60').open) return
  $('filters60').hidden = view60 !== 'Workloads'
  for (const b of $('views60').children) b.setAttribute('aria-pressed', String(view60 === b.textContent))
  if (!u || !q) {
    $('body60').textContent = 'Waiting for the workload engine'
    return
  }
  let out = ''
  if (view60 === 'Capacity')
    out =
      (q.metal
        ? note53(
            'Metal · ' +
              q.metal +
              ' · Managed Cycles renders and llama.cpp launches. Git, TypeScript and tests retain their native execution.',
          ) +
          (q.routes?.length
            ? table53(
                ['Time', 'Source hint', 'Workload', 'Route', 'Reason'],
                q.routes.map(([t, ...r]) => [new Date(t * 1000).toLocaleTimeString(), ...r]),
              )
            : '')
        : '') +
      note53(
        (s.origin?.peerAssessment?.state ? s.origin.peerAssessment.state + ' · ' : 'Peer status unavailable · ') +
          (q.preferredCount ? q.preferredCount + ' preferred SSH processes · ' : '') +
          q.reason +
          ' · New work limit ' +
          q.cap +
          ' · ' +
          q.duplicates +
          ' overlapping requests declined. Observed work counts toward demand. Existing jobs continue.',
      ) +
      table53(['Category', ...q.kinds], [['In use', ...q.counts]]) +
      (q.rows.length
        ? table53(['PID', 'Source hint', 'Class', 'Age (s)', 'Decision'], q.rows)
        : note53('No managed requests in this sample.'))
  if (view60 === 'Workloads') {
    const f = $('filter60').value,
      needle = $('find60').value.trim().toLowerCase(),
      ix = [3, 9, 4, 5][$('sort60').selectedIndex]
    const a = u.rows
      .filter(
        (r) =>
          (f === 'All' || (f === 'SSH' ? r[6] : r[2] === f || r[7].startsWith(f))) &&
          [r[0], r[1], r[2], r[6], r[7]].join(' ').toLowerCase().includes(needle),
      )
      .sort((a, b) => b[ix] - a[ix])
    out =
      note53(
        a.length +
          ' matches · showing up to 60. Roles are estimates. Busy time is consecutive sampled CPU ≥ 50% of one core or disk I/O ≥ 20 MB/s.',
      ) +
      '<div class="scroll"><table><thead><tr><th>Task · PID</th><th>Role</th><th>CPU</th><th>RAM</th><th>Disk</th><th>Busy</th><th>Evidence</th></tr></thead><tbody>' +
      a
        .slice(0, 60)
        .map(
          ([id, n, k, c, io, t, p, d, pp, m]) =>
            '<tr><td><button onclick="panel46([' +
            Number(id) +
            '])">' +
            esc(n) +
            ' · ' +
            Number(id) +
            '</button></td><td>' +
            esc(k) +
            '</td><td>' +
            pc(c) +
            '</td><td>' +
            gb(m) +
            '</td><td>' +
            rate52(io) +
            '</td><td>' +
            t +
            's</td><td>' +
            esc('Parent ' + pp + ' · ' + (p || 'Origin unconfirmed') + ' · ' + d) +
            '</td></tr>',
        )
        .join('') +
      '</tbody></table></div>'
  }
  if (view60 === 'Network I/O')
    out =
      note53(
        'Per-process traffic includes local connections. These counters cannot identify an internet speed cap.',
      ) +
      (u.traffic?.length
        ? table53(
            ['Process', 'PID', 'Receive', 'Send'],
            u.traffic.map(([n, p, r, t]) => [n, p, rate52(r), rate52(t)]),
          )
        : note53(
            u.traffic
              ? 'No substantial activity in this interval.'
              : 'Process rates unavailable or warming up.',
          )) +
      '<button onclick="go(&quot;network&quot;)">Interfaces and devices ↗</button>'
  if (view60 === 'Decisions')
    out =
      note53(
        'Recent capacity transitions · available RAM excludes the safety reserve. Repeated names can also indicate a worker pool.',
      ) +
      table53(
        ['Time', 'Limit', 'Reason', 'Requests', 'CPU', 'Spare GiB'],
        u.history
          .slice()
          .reverse()
          .map(([t, x, y, w, c, b]) => [time53(t), x, y, w, pc(c), b]),
      ) +
      (u.activity.length ? table53(['Name', 'Starts observed · 60s'], u.activity) : '')
  if (view60 === 'Capabilities')
    out =
      table53(['Sensor or adapter', 'Coverage'], u.caps) +
      table53(['Estimated role', 'Processes'], Object.entries(u.counts))
  if (view60 === 'Peers')
    out =
      note53(
        'Local operation is independent. Only explicitly paired, recently authenticated capacity reports appear here. SSH origin labels alone do not authenticate a peer.',
      ) +
      (u.peers.length
        ? table53(['Device', 'Connection', 'Free', 'Used', 'Waiting'], u.peers)
        : note53('No current paired reports. Use Network for local device evidence.'))
  const pos = $('body60').querySelector('.scroll')?.scrollTop || 0
  $('body60').innerHTML = out
  if (pos && $('body60').querySelector('.scroll')) $('body60').querySelector('.scroll').scrollTop = pos
}
// Keep one frame of unambiguous disclosure owners. Labels and positions are not identities.
function disclosures() {
  const byOwner = new Map()
  for (const el of document.querySelectorAll('section.show details,dialog[open] details')) {
    const owner = el.closest('[id],[data-key],[data-job85],[data-id],[data-task],[data-volume]')
    if (!owner) continue
    const scope = owner.parentElement.closest('[id]')
    const key = JSON.stringify([scope?.id, owner.id, owner.dataset.key, owner.dataset.job85,
      owner.dataset.id, owner.dataset.task, owner.dataset.volume, el === owner])
    byOwner.set(key, byOwner.has(key) ? null : el)
  }
  return byOwner
}
function paint() {
  const opened = compact ? new Map() : disclosures()
  for (const [key, el] of opened) if (!el?.open) opened.delete(key)
  if (tab === 'system') {
    const q = s.fabric?.sensors || {}
    set96(
      'internal10',
      table53(
        ['Hardware', 'Sensor', 'Sample', 'Reported', 'State'],
        [
          ...(q.rows || []).map(([k, v]) => {
            const battery = k === 'Battery'
            const t = battery ? s.thermal142?.batteryTs ?? s.power?.stamp : q.ts
            return ['This Mac', k, t ? stamp(t) : 'Unknown', deg81(v), thermal142.fresh(t,battery ? 100 : 20) ? 'Live' : 'Stale']
          }),
          ...(q.fans || []).map(f => ['This Mac', f.id, q.ts ? stamp(q.ts) : 'Unknown',
            f.rpm + ' rpm', thermal142.fresh(q.ts,20) ? 'Live' : 'Stale']),
          ...(q.devices || []).flatMap((d) =>
            Object.entries(d.sensors || {}).map(([k, v]) => [
              d.name,
              k,
              d.ts ? stamp(d.ts) : 'Unknown',
              deg81(v),
              d.feed && !d.failed && fresh95(d.ts, 60) ? 'Live' : 'Stale',
            ]),
          ),
        ],
      ),
    )
  }
  paintCore()
  after42()
  extra46()
  show53()
  opsPaint60()
  render61()
  loopView70()
  render120()
  draw80()
  draw81()
  glance82()
  quality90()
  draw90()
  design84()
  smbPanel138.refresh()
  notify84()
  polish86()
  headerStatus()
  workloadTrail.refresh()
  if (opened.size) {
    const after = disclosures()
    for (const [key, previous] of opened) {
      const current = after.get(key)
      if (current && !previous.isConnected) current.open = true
    }
  }
  if (!compact && typeof refreshInterface === 'function') refreshInterface()
}
function compactTiles(b, pressure, stale) {
  const power = power143.read()
  stale = power.status || stale
  const ram = memoryCapacity112(s)
  return (
    tile(
      'Memory pressure',
      pressure,
      ram.used == null ? 'Usage unavailable' : ram.amount,
      'compressed',
      memorySignal114(ram, pressure, current85()).tone,
      'system',
    ) +
    tile('GPU', pc(s.gpu), gb(s.gpuMem) + ' shared', 'gpu', signal115('gpu', s.gpu).tone, 'system') +
    tile('CPU', pc(s.cpu), s.cores + ' logical cores', 'cpu', signal115('cpu', s.cpu).tone, 'jobs') +
    tile(
      stale ? 'Battery' : 'Battery · ' + pc(b.level) + (b.arrow || ''),
      power.when ? power.display.signed : stale || power.signed,
      power.when || (stale ? powerLast() : power.age),
      'net',
      stale || power.direction === 'unknown' ? 'var(--note102)' : signal115('net', b.net).tone,
      'system',
    )
  )
}
function paintCore() {
  if (!s) return
  if (!s.portable) $('hold').hidden = !s.canHold && !s.held
  if (s.portable) {
    for (let k of ['queue', 'priorities']) $('nav' + k).hidden = true
    $('modeTag').innerText = 'Read only'
    $('hold').hidden = true
  }
  const b = s.power,
    a = s.ai,
    pressure = s.pressure || 'Unknown',
    watts = power143.read(),
    stale = watts.status || (watts.direction === 'unknown' ? watts.label : ''),
    phase = inferenceDisplay(s)
  const groups = aggregate(s.jobs),
    leader = (k) => order(groups, k)[0],
    top = (k) => {
      let j = leader(k)
      if (!j || j[k] == null) return 'Collecting…'
      const source = originText112(s.jobs.filter(r => r[0] === j[0]), s)
      return j[0] + ' · ' + fmt[k](j[k]) + (source ? ' · ' + source : '')
    }
  const triggers = s.flags.join(' · '),
    slow = [
      distress124('cpu') ? 'CPU pressure' : '',
      distress124('gpu') ? 'GPU pressure' : '',
      !stale && b.net < -5 ? 'Battery supplying over 5 W' : '',
      ['Hermes Agent', 'Xcode', 'Code'].includes(s.focus) ? s.focus + ' active' : '',
    ]
      .filter(Boolean)
      .join(' · ')
  const { lead } = assessment()
  const head = lead.title
  const guide = []
  if (pressure !== 'Normal')
    guide.push(['Memory · ' + pressure, 'Review footprint and swap activity before starting another model.'])
  if (s.flags.includes('Storage'))
    guide.push(['SSD reserve reached', 'Inventory large folders before starting another download.'])
  if (['Serious', 'Critical'].includes(s.thermal))
    guide.push(['Thermal load', 'Defer intensive work until the Mac cools.'])
  if (stale && (b.level != null || b.stamp))
    guide.push(['Power · ' + stale, 'Wait for a fresh reading before deciding.'])
  else if (!stale && b.net < -1)
    guide.push([
      b.ac ? 'Discharging on external power' : 'Running on battery',
      'Input ' + w(b.input) + ' · Demand ' + w(b.load) + ' · Flow ' + w(b.net),
    ])
  if (distress124('gpu'))
    guide.push([
      'GPU · ' + pc(s.gpu),
      'Defer another GPU job. Local model · ' + phase.status + '. GPU ownership is unconfirmed.',
    ])
  if (distress124('cpu')) guide.push(['Leading CPU group', top(4)])
  if (s.swapOut > 1e6) guide.push(['Moving memory to swap', rate(s.swapOut) + ' · Check growing processes.'])
  if (!guide.length) guide.push(['No intervention suggested', 'Continue current work and watch the trends.'])
  if (compact) {
    mini42(miniPage === 0 ? compactTiles(b, pressure, stale) : '', lead, top)
    return
  }
  $('foot').textContent =
    'Sample collected in ' +
    s.cost +
    ' ms · ' +
    stamp(s.ts) +
    ' · ' +
    s.focus +
    ' in front · Trends ' +
    s.range +
    ' · — unavailable'
  const life = s.life || {},
    basic =
      (life.state
        ? '<h2>Local model · ' +
          esc(life.state) +
          '</h2><small>' +
          esc(life.why) +
          '</small>' +
          details([
            ['Clients', life.clients == null ? 'Unavailable' : life.clients.join(', ') || 'None seen'],
            ['GPU time', num(life.ms, 1, ' ms/s')],
          ])
        : '') +
      details([
        ['Current activity', phase.status],
        ['Last logged phase', phase.history],
        ['Last output', speed(a.gen)],
        ['Last prompt', tps(a.prefill)],
        ['Guard', (a.guard || 'Unknown') + ' · ' + ago(a.guardStamp)],
      ])
  if ($('lab122').open && tab !== 'signals') showBannerTest()
  readiness()
  if (tab === 'signals') {
    dashboardSignals()
  } else if (tab === 'network') {
    ports()
  } else if (tab === 'overview') {
    let k = +$('rank').value
    leaders(groups, k)
    sshSummary112()
    $('model').innerHTML =
      basic +
      detail('Context setting', num(a.context, 0, ' tokens')) +
      detail('Guard alerts', (a.warnings || []).join(', ') || 'None reported')
    $('space').innerHTML = drives()
    $('insights').innerHTML =
      '<h2>What to check next</h2>' +
      details(guide) +
      details([
        ['Largest footprint', top(6)],
        ['Highest footprint change', top(11)],
        ['Highest disk writes', top(8)],
        ['Queue conditions', triggers || slow || 'Clear'],
      ]) +
      '<p>Group totals use accessible readings. A short burst of growth alone does not establish a memory leak. CPU per job uses 100% per core.</p>'
    if (s.trend) {
      let t = s.trend,
        show = (pair, f) => (pair ? pair[0] + ' · ' + f(pair[1]) : '—')
      $('insights').innerHTML +=
        '<h2 style="margin-top:16px">Sustained demand · ' +
        t.span +
        ' seconds</h2>' +
        details([
          ['Highest average CPU', show(t.cpu, pc)],
          ['Of that group · SSH', trendSSH112(t.cpu)],
          ['Highest average writes', show(t.writes, rate)],
          ['Largest net footprint increase', show(t.growth, bytes)],
          ['Change in free space', bytes(t.space)],
        ]) +
        '<p>Rolling sample averages include inactive intervals. Group membership can change. Memory change compares accessible groups present at both endpoints.</p>'
    } else $('insights').innerHTML += '<p>Collecting 30 seconds for sustained workload analysis…</p>'
    signals()
    instrument()
  } else if (tab === 'jobs') {
    jobs()
    lineage()
    if ($('group').value === 'pids' && selected && s.jobs.some((r) => String(r[1]) === selected))
      $('inspect').insertAdjacentHTML('beforeend', exemption(selected))
  } else if (tab === 'priorities') {
    const c = s.control, workers = confirmedWorkers(c)
    $('govern').innerText = c.enabled ? 'Turn off & restore' : 'Enable automatic priorities'
    $('decision').innerHTML =
      '<h2>' +
      esc(!priorityCurrent() || c.reason === 'Waiting for fresh telemetry' ? 'Scheduling on hold' : c.reason) +
      '</h2>' +
      details([
        ['Automatic scheduling', c.enabled ? 'Enabled' : 'Off'],
        ['Current limits', c.policy80 || 'Unavailable'],
        ['Foreground', s.focus],
        ['Processes / identities', priorityCurrent() ? s.jobs.length + ' / ' + (priorityCount(c.eligible) ?? '—') : 'Unavailable'],
        ['Lowered PIDs', workers == null ? 'Unverified' : workers.join(', ') || 'None'],
        ['Protected by you', c.pins.join(', ') || 'None'],
        ['Unverified actions', c.errors.join(', ') || 'None'],
      ])
    mount84('observedPriority', observedPriority(c))
    mount84('retainedPriorities', priorityHistory(s.performance?.events))
    const ranked = ranked42(c)
    const empty = ['No ranked candidates in this sample.', workers == null ? 'Priority readback unavailable.' : 'No active reductions reported.', 'No manual protections in this session.']
    mount84('ranked', ranked.map((row) => priorityEvidence(c, row)).join('') ||
      '<p>' + (c.errors.includes('offline') ? 'Watchdog unavailable.' : empty[$('candidate42').selectedIndex]) + '</p>')
    $('changes').innerHTML =
      details(
        s.events
          .filter((x) => /PID|System scheduling|Priority check/.test(x[1]))
          .slice(0, 10)
          .map(([t, m]) => [stamp(t), m]),
      ) || '<p>No recent priority messages. Completed interventions appear below.</p>'
  } else if (tab === 'system') {
    hardware()
    $('systems').innerHTML =
      card(
        'Unified memory',
        details([
          ['Pressure', pressure],
          ['Installed', gb(s.ram)],
          ['Wired', gb(s.wired)],
          ['Compressed', gb(s.compressed)],
          ['Anonymous', gb(s.anonymous)],
          ['File backed', gb(s.cached)],
        ]),
      ) +
      card(
        'Virtual memory',
        details([
          ['Swap used', gb(s.swap)],
          ['Swap in', rate(s.swapIn)],
          ['Swap out', rate(s.swapOut)],
        ]) +
          '<p>Pressure and swap rate show current strain. Swap can remain allocated after a workload ends.</p>',
      ) +
      card(
        'Compute',
        details([
          ['CPU', pc(s.cpu)],
          ['GPU', pc(s.gpu)],
          ['Renderer', pc(s.renderer)],
          ['Tiler', pc(s.tiler)],
          ['GPU shared', gb(s.gpuMem)],
          ['Thermal', s.thermal],
        ]),
      )
    $('energy').innerHTML = stale ? card('Power · ' + stale, esc(watts.summary)) :
      card(
        'Power path',
        details([
          ['Connected', yes(b.ac)],
          ['Adapter rating', w(b.rated)],
          ['Measured input', w(b.input)],
          ['System demand', w(b.load)],
          ['Reported flow', w(b.net)],
          ['Instant current', num(b.current, 0, ' mA')],
          ['Change over 5 min', num(b.change5, 0, ' pts')],
        ]) +
          '<p>Negative flow means discharge. Rating is a ceiling. Sensor readings may update at different times.</p>',
      ) +
      card(
        'Battery',
        details([
          ['Level', pc(b.level)],
          ['Charging flag', yes(b.charging)],
          ['Temperature', num(b.temp, 1, ' °C')],
          ['Cycles', b.cycles],
          ['Last update', ago(b.stamp)],
        ]) +
          '<p>GPU memory shares the RAM pool. Memory categories overlap and should not be added together.</p>',
      )
  } else if (tab === 'inference') {
    router()
    records()
    $('hold').title = 'Controls the configured local model service only'
    $('hold').disabled = !!s.portable || (!s.held && !current85())
    const liveOutput = inferenceDisplay(s)
    const run = s.speed?.latest
    $('inferenceNow').textContent = [
      a.model || 'Unidentified model',
      !current85() ? 'Last known state' : s.held ? 'Paused' :
        liveOutput.status + (liveOutput.rate > 0 ? ' · ' + speed(liveOutput.rate) : ''),
      a.task ? 'Last logged task · ' + a.task : 'Task unknown',
      s.clients == null ? 'Clients unavailable' : s.clients.length + ' connected clients',
      run?.ts ? 'Last output report · ' + when(run.ts) : 'Last output time unavailable',
    ].join(' · ')
    $('hold').innerText = s.held ? 'Resume service' : 'Pause service'
    $('inferenceBody').innerHTML =
      '<div class="pair">' +
      card(
        'Configured model · ' + esc(a.model || 'Unknown'),
        basic +
          details([
            ['Task', a.task],
            ['Tokens generated', a.generated],
            ['Prompt progress', Number.isFinite(a.progress) ? pc(a.progress * 100) : 'Unavailable'],
            ['Prompt tokens observed', a.tokens],
          ]),
      ) +
      card(
        'Guard checks',
        details(
          Object.entries(a.checks || {}).map(([k, v]) => [k, v.status + ' · ' + v.failures + ' failures']),
        ) +
          details([
            ['Warnings', (a.warnings || []).join(', ') || 'None reported'],
            ['Configured window', a.context],
            ['Compression setting', Number.isFinite(a.threshold) ? pc(100 * a.threshold) : 'Unavailable'],
            ['Cancel markers · log tail', a.cancels],
            ['Host GPU · all workloads', pc(s.gpu)],
          ]),
      ) +
      '</div>' +
      card(
        'Measurement scope',
        '<p>Latest observations from the final 64 KiB of the local server log. Speeds can refer to previous tasks. Check timestamps before assuming activity. Queue times cover broker traffic only. First content includes queue delay. Direct-client token latency and model memory are unavailable.</p><p>On supported local model installations a confirmed pause holds the model service and worker. It retains memory and can interrupt requests. Resume here before quitting.</p>',
      )
  } else if (tab === 'storage') {
    $('volumes').innerHTML = drives()
    $('auditDisk').innerHTML = auditDisk()
    $('traffic').innerHTML = traffic95()
  } else if (tab === 'radio') {
    paintRF()
  } else if (tab === 'iot') {
    sensors95()
  } else if (tab === 'queue') {
    const order = s.dispatch130
    $('dispatch130').textContent = !order || !current85() ? 'Waiting for a current dispatch reading' :
      !order.count ? 'No pending dispatch' : order.limited ? 'Long queue · preview unavailable' :
      'Eligibility ranking · ' + (order.order.join(' → ') || 'Held') + ' · ' +
        order.waiting + ' waiting over 15 min · ' + order.duplicates + ' repeated pairs · order may change'
    $('fileActivity').textContent =
      s.journalFailure ||
      s.events.find((x) => /blocked|Queue full|Added|Done|Error/.test(x[1]))?.[1] ||
      'Ready'
    let auto = s.mode === 'Adaptive'
    $('policy').textContent = !s.admission
      ? 'Continuity hold · ' + s.continuity.stage
      : s.mode +
        ' · ' +
        (auto ? (triggers ? 'Holding checks' : s.yielding ? 'Reduced speed' : 'Normal speed') : 'Fixed speed')
    $('enable').textContent = auto ? 'Return to Observe' : 'Enable adaptive…'
    $('reason').textContent =
      (auto ? 'Current limits · ' : 'Adaptive preview · ') +
      (triggers || slow || (s.yielding ? '20 second cooldown' : 'Clear')) +
      '. Balanced favors ' +
      s.target +
      ' now. Limits cover memory, thermal stress, low storage, low battery and missing telemetry. Recovery requires sustained improvement.'
    const counts = {Running:0, Paused:0, Queued:0, Waiting:0, Retry:0}
    for (const job of s.queue) if (Object.hasOwn(counts, job.state)) counts[job.state]++
    $('queueCounts').textContent = [
      counts.Running + ' running',
      counts.Queued + counts.Waiting + ' waiting',
      counts.Retry + ' retrying',
      counts.Paused + ' paused manually',
    ].join(' · ')
    if (document.activeElement !== $('prefer')) $('prefer').value = s.prefer
    mount84(
      'queueBody',
      filteredQueue()
        .reverse()
        .map((j) => {
          let button = (op, name, desired) =>
            '<button data-id="' +
            esc(j.id) +
            '" data-group="' +
            op +
            '" data-revision="' + esc(j.revision126 || '') + '" data-desired="' + desired +
            '" onclick="queueAction(this.dataset.group,this.dataset.id,this.dataset.revision,this.dataset.desired)">' +
            name +
            '</button>'
          const extra =
            (j.state === 'Retry'
              ? detail(
                  'Adaptive retry',
                  Math.max(0, Math.ceil(j.retryAt - s.ts)) + 's · attempt ' + j.attempt,
                )
              : '') +
            (j.phase ? detail(j.phase, j.checked ? bytes(j.checked) + ' checked' : j.output || '') : '') +
            (j.error ? detail('Last issue', j.error) : '') +
            (j.matches
              ? detail('Matching content · logical overlap', bytes(j.potential)) +
                j.matches.map(([size, items]) => detail(bytes(size), items.join(' · '))).join('') +
                '<small>Up to 25 groups. Shared blocks can reduce reclaimable bytes. No files deleted.</small>'
              : '')
          return (
            '<div class="card stack" data-job85="' +
            esc(j.id) +
            '"><h2>' +
            esc(j.name) +
            ' · ' +
            esc(j.kind) +
            '</h2>' +
            extra +
            detail(
              (j.outcome || j.state) + ' · ' + j.id,
              bytes(j.size) +
                (j.total ? ' / ' + bytes(j.total) : ' · ' + j.count + ' files · ' + j.skip + ' skipped'),
            ) +
            (j.total
              ? progress87(
                  j.size / j.total,
                  j.name + ' · ' + j.kind,
                  j.state === 'Running',
                  j.size,
                  j.total,
                  s.ts,
                  [j.id, j.phase, j.attempt],
                  j.state,
                )
              : '') +
            (j.digest ? '<code style="overflow-wrap:anywhere">' + esc(j.digest) + '</code>' : '') +
            details((j.largest || []).map(([k, v]) => [k, bytes(v)])) +
            (['Done', 'Canceled', 'Error'].includes(j.state)
              ? ''
              : '<div class="row">' +
                (j.state === 'Paused' ? button('continue', 'Resume', 'Queued') : button('pause', 'Pause', 'Paused')) +
                (j.pin > s.ts ? button('pin', 'Unpin', 'Unpinned') : button('pin', 'Prefer 15 min', 'Pinned')) +
                button('cancel', 'Cancel job…', 'Canceled') +
                '</div>') +
            '</div>'
          )
        })
        .join('') || '<p>No jobs to display. Check filters or select a file or folder.</p>',
    )
  } else if (tab === 'history') {
    let k = $('metric').value,
      [name, fmt] = metrics[k],
      a = series(k),
      v = a.map((x) => x[1])
    archive()
    $('historyTrace').innerHTML =
      '<h2>' +
      name +
      ' · ' +
      s.range +
      '</h2>' +
      '<small>' + coverage109(a) + '</small>' +
      (a.length >= 2 ? graph(k, 'mint', true) : '') + compareHistory(k, a) +
      (a.length
        ? detail(new Date(a[0][0] * 1000).toLocaleString(), new Date(a.at(-1)[0] * 1000).toLocaleString()) +
          detail(
            'Low / Peak / Latest',
            [Math.min(...v), Math.max(...v), v.at(-1)].map((x) => fmt(x)).join(' / '),
          )
        : '') +
      (a.length ? '<p>' + esc(historyDetail130(a, fmt)) + '</p>' : '')
    $('events').innerHTML = details(s.events.map(([t, m]) => [stamp(t), m]))
  }
}
