function gpuIdentity(card) {
  const id = card.id ?? card.registry ?? card.bus
  return id == null ? null : JSON.stringify([card.backend, id, card.bus])
}
function draw80() {
  const f = s?.fabric || {},
    a = s?.performance || {},
    b = f.board || {},
    cards = f.cards || [],
    pci = b.pci || [],
    slots = b.slots || [],
    alerts = [...(f.alerts || [])]
  const e = a.efficiency || {},
    p = a.probe || {},
    ctr = s?.control || {},
    d = s?.storageCheck?.health || {}
  if (p.slow) alerts.push('Repeated calibration regression · inspect competing work')
  const panel = $('fab80')
  if (!panel || !s) return
  $('brief80').textContent = alerts.length
    ? alerts[0]
    : cards.length +
      ' GPU · ' +
      pci.length +
      ' PCIe entries · ' +
      (p.ms ? num(p.ms, 3, ' ms reference task') : 'Calibration pending')
  $('brief80').style.color = alerts.length ? 'var(--amber)' : 'var(--green)'
  if (tab !== 'system' && (!panel.open || tab !== 'overview')) return
  const target = tab === 'system' ? $('machine80') : $('body80')
  const buttons = [
    'Topology',
    'Graphics',
    'PCIe & slots',
    'Health',
    'Efficiency',
    'Outcomes',
    'Temperatures',
    'Network hardware',
  ]
  const opts = buttons
    .map(
      (v, i) =>
        '<button aria-pressed="' + (view80 === i) + '" onclick="choose80(' + i + ')">' + v + '</button>',
    )
    .join('')
  const unit = (x, u) => (x == null ? '—' : x + ' ' + u),
    link = (x) => (x ? 'Gen ' + x[0] + ' ×' + x[1] : '—')
  const mode = (c) => (c.backend === 'Metal' ? 'Shared memory' : c.backend)
  const info = (name, value, extra, index) =>
    '<button class="chip80" onclick="choose80(' +
    index +
    ')"><small>' +
    esc(name) +
    '</small><b>' +
    esc(value) +
    '</b><small>' +
    esc(extra) +
    '</small></button>'
  let out = ''
  if (view80 === 0) {
    out =
      '<div class="hub80">' +
      info(
        'Board · ' + (b.os || 'Discovering'),
        b.board || 'Not reported',
        (b.sockets || '—') + ' · package / SoC',
        2,
      ) +
      '<span>→</span>' +
      info(
        'Processor',
        s.hw?.model || b.processor || 'Unknown',
        unit(b.threads || s.cores, 'logical cores'),
        4,
      ) +
      '</div><div class="nodes80">' +
      info('Memory', gb(s.ram), s.pressure, 3) +
      info('Accelerators', cards.length + ' detected', cards.map((c) => mode(c)).join(' · '), 1) +
      info('PCI Express', pci.length + ' devices / bridges', slots.length + ' slot records', 2) +
      info(
        'Storage',
        s.local ? gb(s.local[1]) + ' free' : 'Unknown',
        (b.controllers || []).slice(0, 3).join(' · '),
        3,
      ) +
      info('Network', status52().route, rate(s.physicalRx) + ' received', 4) +
      info(
        'Scheduler',
        s.portable ? 'Observe' : ctr.enabled ? 'Adaptive' : 'Off',
        (ctr.active || []).length + ' reduced',
        5,
      ) +
      '</div>' +
      note53(
        'Logical inventory · use PCIe & slots for reported parent connections. Unknown wiring is left unmapped. Board sample ' +
          (f.scan ? ago(f.scan) : 'pending') +
          '.',
      )
  }
  if (view80 === 1) {
    const matches = card80 == null ? cards.slice(0, 1) : cards.filter(c => gpuIdentity(c) === card80)
    const c = matches.length === 1 ? matches[0] : null
    const live = live13(s.ts, Date.now() / 1000)
    const current = (card, key) => live && fresh95(card.metricTimes?.[key] ?? f.stamp, 20)
    const candidates = cards
        .map(
          (x, i) =>
            '<button aria-pressed="' +
            (x === c) +
            '" onclick="cardPick80(' +
            i +
            ')">' +
            esc(x.name) +
            ' · ' +
            esc(x.bus) +
            ' · ' +
            (current(x, 'load') ? pc(x.load) : 'Last report') +
            '</button>',
        )
        .join('')
    out = '<div class="row">' + candidates + '</div>'
    if (c) {
      out +=
        '<div class="pair">' +
        card(
          'Execution',
          details([
            ['Provider', mode(c)],
            ['GPU cores · inventory', c.coreConflict ? 'Counts disagree' : c.cores ?? 'Unavailable'],
            ['GPU activity · aggregate', current(c, 'load') ? pc(c.load) : 'Unavailable'],
            ['Memory used', current(c, 'used') ? unit(c.used, 'MiB') : 'Unavailable'],
            ['Memory capacity', unit(c.total, 'MiB')],
            ['Current / capable', link(c.now) + ' / ' + link(c.cap)],
            ['Activity sample', ago(c.metricTimes?.load ?? f.stamp)],
          ]),
        ) +
        card(
          'Sensors',
          details([
            ['GPU temperature', current(c, 'temp') ? unit(c.temp, '°C') : 'Unavailable'],
            ['Sensor sample', ago(c.metricTimes?.temp ?? f.stamp)],
            ['Graphics clock', current(c, 'clock') ? unit(c.clock, 'MHz') : 'Unavailable'],
            ['Device draw', current(c, 'power') ? unit(c.power, 'W') : 'Unavailable'],
            ['Uncorrected ECC', c.ecc],
            ['Recoveries', c.resets],
          ]),
        ) +
        '</div>'
      const jobs = (c.jobs || []).map(([pid, mem]) => {
        const j = s.jobs.find((r) => r[1] === pid)
        return [
          j?.[0] || 'Unresolved',
          pid,
          unit(mem, 'MiB'),
          unit(s.gpuJobs?.scores?.[pid]?.[0], 'ms/s'),
          s.priorities?.[pid]?.[0],
        ]
      })
      out += jobs.length
        ? table53(['Job', 'PID', 'GPU memory', 'GPU time', 'Priority'], jobs)
        : note53('No process counters returned for this card.')
    } else
      out += note53(cards.length ? 'Selected GPU unavailable or ambiguous. Select a device to continue.' : 'No compatible GPU telemetry returned. Check the vendor driver and monitoring utility.')
    out += note53(
      'Automatic Metal placement covers managed compatible renders and model launches. CUDA and Linux ROCm placement requires a compatible command and a verified device identifier. Existing jobs stay on their original device.',
    )
  }
  if (view80 === 2) {
    out =
      note53(
        'A slot label may describe an internal bridge. A lower generation at idle may be normal. Only firmware and OS mappings establish slot occupancy.',
      ) +
      table53(
        ['Bus / node', 'Device', 'Parent', 'Slot label', 'Capability', 'Negotiated', 'AER'],
        pci.map((x) => [x.bus, x.name, x.parent || '—', x.slot || '—', link(x.cap), link(x.now), x.errors]),
      )
    out += slots.length
      ? table53(
          ['Firmware slot', 'Address or state', 'Mapped devices'],
          slots.map(([slot, addr, list]) => [slot, addr, list.join(', ') || '—']),
        )
      : note53('Physical expansion slot inventory unavailable on this host.')
    out += note53(
      'Gen 3 · 8 GT/s　Gen 4 · 16 GT/s　Gen 5 · 32 GT/s　Gen 6 · 64 GT/s per lane. Width and speed describe a link, not current application throughput.',
    )
  }
  if (view80 === 3) {
    out = details([
      ['System thermals', s.thermal],
      ['Memory pressure', s.pressure],
      ['Uncorrected memory errors', b.ecc],
      ['SMART', d.status],
      ['Media errors', d.errors],
      ['SSD endurance used', unit(d.wear, '%')],
      ['Spare', unit(d.spare, '%')],
      ['Battery condition', s.power?.condition],
      ['OS maximum capacity', s.power?.maximum],
      ['Sampler', f.error || 'No collector errors reported'],
    ])
    out += alerts.length
      ? table53(
          ['Review recommended'],
          alerts.map((x) => [x]),
        )
      : note53('No reported alerts in the available data. A dash means the sensor did not supply a reading.')
  }
  if (view80 === 4) {
    out =
      '<div class="pair">' +
      card(
        'Work per unit of energy',
        details([
          ['System demand', w(e.watts)],
          ['Inference efficiency', unit(e.tokenJ, 'tokens/J')],
          ['Battery runtime at current draw', unit(e.minutes, 'min')],
          ['Source updated', e.stamp ? ago(e.stamp) : '—'],
        ]),
      ) +
      card(
        'Continuous calibration',
        details([
          ['Current result', unit(p.ms, 'ms')],
          ['Matched median', unit(p.reference, 'ms')],
          ['Prior samples', p.n],
          ['Group', p.band],
          [
            'Status',
            !a.safe
              ? 'Held for active work'
              : p.slow
                ? 'Review regression'
                : p.reference
                  ? 'Tracking'
                  : 'Learning',
          ],
          ['Last test', p.ts ? ago(p.ts) : 'Pending'],
        ]),
      ) +
      '</div>' +
      note53(
        'A small in-memory SQLite group query runs at most once per minute. Compare like power, CPU load, scheduling and workload settings. A regression needs three repeated slow results. This is a responsiveness indicator, not an application speed guarantee.',
      )
  }
  if (view80 === 5) {
    out =
      details([
        ['Current decision', ctr.reason],
        ['Adaptive limit', ctr.policy80],
        ['Active reductions', confirmedReductions(ctr) ?? 'Unavailable'],
        ['Control errors', ctr.errors?.length],
      ]) +
      note53(
        'Windows compare host CPU before a priority change with median observed CPU while it was active. A lower reading can have other causes. See Resource intelligence for scan and redraw trials.',
      )
    out += priorityHistory(a.events)
  }
  if (view80 === 6) {
    const q = f.sensors || {}
    out = note53(temperatures81() + ' · hottest available readings')
    out += note53(
      'Last poll ' +
        (q.ts ? stamp(q.ts) : 'pending') +
        ' · min, max and change over up to six minutes. Missing sensors are unavailable. OS thermal state governs protection.',
    )
    if (q.rows?.length)
      out += table53(
        ['Host sensor', 'Sample', 'Now', 'Low', 'Peak', 'Change'],
        q.rows.map(([name, v, lo, hi, delta]) => {
          const battery = name === 'Battery'
          const time = battery ? s.thermal142?.batteryTs ?? s.power?.stamp : q.ts
          const fresh = thermal142.fresh(time,battery ? 100 : 20)
          return [name, time ? stamp(time) : 'Unknown', fresh ? deg81(v) : 'Stale',
            deg81(lo), deg81(hi), deg81(delta)]
        }),
      )
    else out += note53('No temperature sensors reported on this device.')
    if (q.fans?.length) {
      const rpm = value => Number.isFinite(value) ? value + ' rpm' : 'Unavailable'
      out += table53(['Fan sensor', 'Sample', 'Now', 'Minimum setting', 'Maximum setting'],
        q.fans.map(f => [f.id, q.ts ? stamp(q.ts) : 'Unknown',
          thermal142.fresh(q.ts,20) ? rpm(f.rpm) : 'Stale',
          rpm(f.min), rpm(f.max)]))
    } else out += note53('Fan speed unavailable.')
    out += note53('SMC TB and Auxiliary are sensor groups with no confirmed component assignment. Fan response and temperature may change at different times.')
  }
  if (view80 === 7) out = network81()
  if (view80 === 5 && ctr.protected81?.length)
    out += table53(['Protected PID', 'Job', 'Reason'], ctr.protected81)
  const old = target.querySelector('.scroll')?.scrollTop || 0
  if (!target.matches(':active')) {
    target.innerHTML = '<div class="row">' + opts + '</div>' + out
    const scroll = target.querySelector('.scroll')
    if (scroll) scroll.scrollTop = old
  }
}
function loopView70() {
  const q = s?.intelligence,
    el = $('loop70')
  el.hidden = !q
  if (!q) return
  const a = q.active,
    watch = Object.entries(q.rows).filter(([k, r]) => r[4] === 'Sustained')
  $('state70').textContent = a
    ? a.key + ' · ' + a.action + ' · verifying'
    : watch.length
      ? watch.map(([k]) => k).join(' · ') + ' — sustained'
      : q.safe
        ? 'Monitoring · trials available'
        : 'Monitoring · trials on hold'
  if (!el.open) return
  $('rows70').innerHTML =
    note53(
      'Pressure is relative to a review threshold. High activity can be productive. Selecting a resource opens its supporting evidence.',
    ) +
    '<div class="row">' +
    ['CPU', 'GPU', 'Disk', 'Battery', 'Network', 'Memory']
      .map((v, i) => '<button onclick="open61(' + i + ')">' + v + '</button>')
      .join('') +
    '<button onclick="go(&quot;continuity&quot;)">Continuity</button></div>' +
    table53(
      ['Resource', 'Measured', 'Evidence', 'State', 'Response'],
      Object.entries(q.rows).map(([k, [v, u, score, info, status, action]]) => [
        k,
        v == null ? '—' : v + ' ' + u,
        info,
        status,
        action,
      ]),
    ) +
    '<h2>Intervention history</h2>' +
    note53(
      'Before and after use a pressure index where 100 is the review threshold. Trials restore the previous setting. An improvement is an observation, not proof of cause.',
    ) +
    (q.events.length
      ? table53(
          ['Time', 'Resource', 'Trial', 'Before → after', 'Result', 'Retry after'],
          q.events.map(([t, k, n, b, z, r, c, u]) => [
            stamp(t),
            k,
            n,
            Math.round(b) + ' → ' + (z == null ? '—' : Math.round(z)),
            r,
            u > s.ts ? stamp(u) : 'Eligible',
          ]),
        )
      : note53('No trials recorded yet.'))
}

function priorityHistory(events) {
  if (!Array.isArray(events)) return note53('Priority history unavailable.')
  if (!events.length) return note53('No recorded priority interventions in this history.')
  return table53(
    ['Ended', 'Reason', 'Workers', 'Duration', 'Before', 'During', 'Observation'],
    events.slice(0,12).map(([t,r,n,d,x,y,z]) => [
      time53(t), r, n, d + ' s', Number.isFinite(x) ? pc(x) : '—', Number.isFinite(y) ? pc(y) : '—', z,
    ]),
  )
}
