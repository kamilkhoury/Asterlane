let page51 = 0,
  timer51
function choose51(delta = 0) {
  page51 = delta ? Math.max(0, page51 + delta) : 0
  clearTimeout(timer51)
  if ($('source51').selectedIndex === 4) {
    const v = JSON.stringify([$('search51').value, page51])
    timer51 = setTimeout(() => {
      if (s.portable) fetch('assets?' + encodeURIComponent(v), { cache: 'no-store' }).catch(() => {})
      else send('assetsQuery', v)
    }, 220)
  }
  draw51()
}
function draw51() {
  const scope = $('source51').selectedIndex,
    q = $('search51').value.toLowerCase().trim(),
    reg = scope === 4
  const local = s.radio?.devices || {},
    f = s.fleet || {},
    all = local.rows || []
  $('import51').hidden = !!s.portable
  let rows = reg
    ? f.rows || []
    : all.filter(
        (r) =>
          (!scope ||
            (scope === 1 && ['Printer', 'Local queue'].includes(r[0])) ||
            (scope === 2 && r[2] === 'Bluetooth') ||
            (scope === 3 && r[0] === 'Neighbor')) &&
          r.join(' ').toLowerCase().includes(q),
      )
  const n = reg ? f.count || 0 : rows.length
  let start = reg ? f.start || 0 : Math.min(page51, Math.max(0, Math.ceil(n / 20) - 1)) * 20
  if (!reg) rows = rows.slice(start, start + 20)
  const live = all.filter((r) => r[3] === 'Advertised').length
  $('fresh51').textContent = reg
    ? (f.total || 0) +
      ' imported · ' +
      (f.stamp ? 'file updated ' + new Date(f.stamp * 1000).toLocaleString() : 'no file')
    : local.stamp
      ? (s.ts - local.stamp > 120 ? 'Stale · ' : '') +
        ago(local.stamp) +
        ' · ' +
        live +
        ' printer advertisements'
      : 'Collecting local evidence…'
  $('note51').textContent = reg
    ? f.error ||
      'Imported status only. Search site, rack, VLAN, asset ID or source. ' +
        (s.portable
          ? 'Load devices.json in ~/.asterlane.'
          : 'Import a JSON array. Required fields are id, site and name.')
    : 'Cached addresses and configured queues may be offline. Rows can overlap.' +
      (local.total > 1000 ? ' First 1,000 shown.' : '') +
      (local.issues?.length ? ' Unavailable · ' + local.issues.join(', ') : '') +
      (f.error ? ' ' + f.error : '')
  const headings = reg
    ? ['ID', 'Site', 'Rack', 'VLAN', 'Type', 'Name', 'Status', 'Observed', 'Source']
    : ['Type', 'Name or address', 'Connection', 'Evidence', 'Detail']
  $('table51').innerHTML =
    '<table><thead><tr>' +
    headings.map((x) => '<th>' + x + '</th>').join('') +
    '</tr></thead><tbody>' +
    rows
      .map(
        (r) =>
          '<tr>' +
          r
            .map(
              (v) =>
                '<td style="max-width:250px;white-space:normal;overflow-wrap:anywhere">' +
                esc(v || '—') +
                '</td>',
            )
            .join('') +
          '</tr>',
      )
      .join('') +
    '</tbody></table>'
  $('count51').textContent = n
    ? start + 1 + '–' + (start + rows.length) + ' of ' + n
    : 'No matching observations'
  $('prev51').disabled = !start
  $('next51').disabled = start + rows.length >= n
}
function ports() {
  draw51()
  const adapterTime = s.radio?.stamp,
    stale = !fresh95(adapterTime, 90),
    r = stale ? {} : s.radio,
    w = r.wifi || {},
    bt = r.bt,
    c = r.adapters || {},
    names = [...new Set([...Object.keys(c), ...Object.keys(s.links || {})])]
  let adapters = names
    .sort((a, b) => +(b === r.route) - +(a === r.route))
    .map((n) => {
      let [kind, state, cap] = c[n] || ['Interface', '—', null],
        v = s.links?.[n] || []
      let pct = cap && v[0] != null ? (Math.max(...v) * 8) / cap / 1e4 : null
      return (
        '<tr><td>' +
        esc(n) +
        (n === r.route ? ' · route' : '') +
        '</td><td>' +
        esc(kind) +
        '</td><td>' +
        esc(state) +
        '</td><td>' +
        num(cap, 0, ' Mb/s') +
        '</td><td>' +
        rate(v[0]) +
        '</td><td>' +
        rate(v[1]) +
        '</td><td class="' +
        (distress124('link:' + n) ? 'heat2' : '') +
        '">' +
        pc(pct) +
        '</td></tr>'
      )
    })
    .join('')
  $('netBody').innerHTML =
    '<div class="trio">' +
    card(
      'Route',
      details([
        ['Default IPv4', r.route],
        ['IPv4 cache', r.neighbors == null ? '—' : r.neighbors + ' entries'],
        ['Adapter scan', clockAhead(adapterTime, s.ts) ? 'Clock mismatch' : stale ? 'Outdated or missing' : ago(adapterTime)],
      ]),
    ) +
    card(
      'Wi-Fi',
      details([
        ['Signal', w.quality != null ? pc(w.quality) : num(w.signal, 0, ' dBm')],
        ['Noise', w.noise ? num(w.noise, 0, ' dBm') : '—'],
        ['Signal / noise', w.noise ? num(w.signal - w.noise, 0, ' dB') : '—'],
        ['Channel', w.channel],
        ['Transmit link', num(w.speed, 0, ' Mb/s')],
      ]),
    ) +
    card(
      'Bluetooth',
      bt
        ? detail('Controller', bt.state) +
            detail('Connected', bt.devices?.length) +
            (bt.devices || [])
              .map(([db, levels], i) =>
                detail('Device ' + (i + 1), [num(db, 0, ' dBm'), ...levels].join(' · ')),
              )
              .join('')
        : '<p>Controller data unavailable</p>',
    ) +
    '</div>' +
    card(
      'Interfaces · current traffic',
      '<div class="scroll"><table><tr><th>Interface</th><th>Transport</th><th>State</th><th>Link</th><th>In</th><th>Out</th><th>Busier direction</th></tr>' +
        adapters +
        '</table></div><p>Negotiated link rates are ceilings. A tunnel can repeat physical traffic. Cached neighbors may be offline, and devices outside this host’s view are absent. No device probes or packet capture.</p>',
    ) +
    '<div id="networkVolumes101" class="trio">' +
    drives() +
    '</div>'
}
// A selected archive and the responding service can be different models.
function modelChecks130(sample, current) {
  const report = sample.board121?.preflight
  const capacity = sample.continuity?.budget
  const budget = current && Number.isFinite(capacity) && capacity >= 0 ? capacity : null
  const budgetRow = ['RAM beyond reserve', budget === null ? 'Unknown' : gb(budget)]
  if (!report)
    return card(
      'Archive inspection',
      detail(...budgetRow) +
        '<p>To inspect a local archive without loading it, use <code>agent121.py preflight PATH --share</code>. Only the last shared summary appears here.</p>',
    )
  const enough =
    budget === null || !Number.isFinite(report.weightBytes) ? 'Capacity unknown'
      : budget < report.weightBytes ? 'Weights exceed current budget' : 'Runtime overhead unknown'
  const gguf = report.format === 'GGUF'
  return card(
    'Last archive inspection',
    details([
      ['Inspected', when(report.at)],
      ['Weight files', report.shards + ' · ' + gb(report.weightBytes)],
      ['Container', report.format],
      ['Architecture hint', report.architecture],
      ['Tokenizer', report.tokenizer ? 'File present' : gguf ? 'Embedded data unchecked' : 'File missing'],
      ['Receipt metadata', report.receipt ? report.revision + ' · linked' : 'Not supplied'],
      ['Component report', report.components ? 'Sample rows matched' : 'Not supplied'],
      ['llama.cpp', gguf ? 'Architecture check required' : 'Native format needs another loader'],
      budgetRow,
      ['Full residency estimate', enough],
      ['Cache and buffers', 'Unmeasured'],
      ['Archive generation', 'Unverified'],
    ]) +
      '<p>File sizes exclude runtime memory. This snapshot does not rehash weights or prove that the service below uses this archive.</p>',
  )
}

function serviceTimings130(board, current) {
  const last = board?.ai?.response
  const phases = last?.phases
  const ms = (value) => Number.isFinite(value) && value >= 0 ? num(value, 1, ' ms') : 'Unreported'
  const listener = !current ? 'Stale'
    : ({ listening: 'Listening', disabled: 'Advice off', unavailable: 'Unavailable' })[board?.ai?.health] || 'Unknown'
  return card(
    'Local assistance server',
    details([
      ['Listener', listener],
      ['Last valid reply this session', last ? when(last.at) : 'No observation'],
      ['Server queue', ms(phases?.queueMs)],
      ['Prompt prefill', ms(phases?.prefillMs)],
      ['First token', ms(phases?.firstTokenMs)],
      ['Decode', ms(phases?.decodeMs)],
      ['Client elapsed', ms(last?.ms)],
    ]) +
      '<p>Timings apply to one successful assistance request. Phases may overlap. Other clients and their averages are separate.</p>' +
      `<button onclick="go('assistance')">Open local assistance ↗</button>`,
  )
}

function records() {
  let c = s.clients,
    rec = s.speed?.records || {},
    current = current85()
  mount84('inferenceStats',
    '<div class="pair">' + modelChecks130(s, current) + serviceTimings130(s.board121, current) + '</div>' +
    '<div class="card stack"><div class="spread"><h2>Who is using local inference?</h2>' +
    badge(s.diagnosis.states.wait || s.diagnosis.states.overlap || (c == null ? 'gray' : 'green')) +
    '</div>' +
    (c?.length
      ? '<div class="scroll"><table><tr><th>Controls</th><th>Client</th><th>PID</th><th>Sent</th><th>Received</th><th>Observation</th></tr>' +
        c
          .map(
            (x) =>
              '<tr><td>' +
              act46([x.pid]) +
              '</td><td>' +
              esc(x.name) +
              '</td><td>' +
              x.pid +
              '</td><td>' +
              bytes(x.tx) +
              '</td><td>' +
              bytes(x.rx) +
              '</td><td>' +
              esc(x.state) +
              (x.state === 'No reply yet' ? ' ≥ ' + x.seconds + ' s' : '') +
              '</td></tr>',
          )
          .join('') +
        '</table></div>'
      : c == null
        ? 'Client data unavailable'
        : 'No established client observed') +
    '<p>Local TCP counters only. A new connection with ≥512 bytes sent and none returned gives a lower bound on silence. Reused connections can hide delays. This is not measured time to first token.</p></div>' +
    Object.entries(rec)
      .map(
        ([name, sets]) =>
          '<div class="card stack"><h2>' +
          esc(name) +
          '</h2><div class="scroll"><table><tr><th>Tokens / second</th><th>Count</th><th>Average</th><th>Median</th><th>P95</th><th>Record</th></tr>' +
          Object.entries(sets)
            .map(
              ([k, x]) =>
                '<tr><td>' +
                {
                  decode: 'Generation',
                  sustained: 'Generation ≥60 s',
                  prompt: 'Prompt input',
                  burst: '3-second output',
                }[k] +
                '</td><td>' +
                x.count +
                '</td>' +
                [x.avg, x.median, x.p95, x.peak?.[0]].map((v) => '<td>' + num(v, 2) + '</td>').join('') +
                '</tr>',
            )
            .join('') +
          '</table></div>' +
          detail('Logged output tokens', sets.decode?.tokens?.toLocaleString()) +
          Object.entries(sets)
            .map(([k, x]) =>
              detail(
                k + ' record',
                (x.peak?.[2]
                  ? x.peak[1]?.toLocaleString() + ' tokens in ' + num(x.peak[2], 2, ' s') + ' · '
                  : '') +
                  (x.peak?.[4] ? when(x.peak[4]) + ' · ' : '') +
                  (x.peak?.[3] ?? 'Time unavailable'),
              ),
            )
            .join('') +
          '</div>',
      )
      .join('') +
    '<p>Generation and prompt averages use server token counts divided by logged seconds. Bursts use the sample mean. P95 is the 95th percentile of reported rates. Records show observation time when available, then worker, elapsed time and task. Timings include all clients and can include interrupted runs.</p>',
  )
}
function hardware() {
  const h = s.hw,
    b = s.power
  $('equipment').innerHTML =
    '<div class="trio">' +
    card(
      'Processor',
      details([
        ['Performance', h.pcores],
        ['Efficiency', h.ecores],
        ['P cluster L2', bytes(h.pcache)],
        ['E cluster L2', bytes(h.ecache)],
        ['Load · 1 / 5 / 15 min', (h.loads || []).map((v) => num(v)).join(' / ') || '—'],
      ]),
    ) +
    card(
      'Graphics',
      details([
        ['GPU cores · inventory', s.inventory120 ? s.inventory120.cores : s.gpuCount],
        ['Allocated', gb(s.allocation)],
        ['In use', gb(s.gpuMem)],
        ['Share of RAM', pc((100 * s.gpuMem) / s.ram)],
        ['Recovery counter', s.recoveries],
      ]),
    ) +
    card(
      'Battery pack',
      details([
        ['Remaining', num(b.actual, 0, ' mAh')],
        ['Reported full', num(b.full, 0, ' mAh')],
        ['Design', num(b.design, 0, ' mAh')],
        ['Full / design', pc((100 * b.full) / b.design)],
        ['Voltage', num(b.voltage / 1000, 2, ' V')],
        ['Instant current', num(b.current, 0, ' mA')],
      ]),
    ) +
    '</div><p>Allocation and use overlap. The capacity ratio is a raw estimate and may fluctuate. It is separate from the manufacturer’s battery health assessment. Sensor timestamps can differ.</p>'
}
function archive() {
  $('archive').innerHTML = powerWork143.energyMarkup(s) +
    '<h2>Stored records · since tracking began</h2><div class="scroll"><table><tr><th>Metric</th><th>Samples</th><th>Low</th><th>Mean</th><th>High</th><th>High recorded</th></tr>' +
    Object.entries(s.diagnosis.records)
      .map(([k, [lo, lt, hi, ht, total, n]]) => {
        let [name, f] = metrics[k] || [k, num]
        return (
          '<tr data-k="' +
          esc(k) +
          '"><td>' +
          esc(name) +
          '</td><td>' +
          n +
          '</td><td title="' +
          when(lt) +
          '">' +
          f(lo) +
          '</td><td>' +
          f(total / n) +
          '</td><td>' +
          f(hi) +
          '</td><td>' +
          when(ht) +
          '</td></tr>'
        )
      })
      .join('') +
    '</table></div><p>Independent of the chart range. Means weight individual readings equally. Battery values count once per sensor update.</p>'
}

let peers = []
function importPeer() {
  if (window.webkit?.messageHandlers?.pulse) send('importPeer')
  else $('peerInput').click()
}
function peer(str) {
  try {
    let d = JSON.parse(str)
    if (!Number.isFinite(d.ts) || !Array.isArray(d.local)) throw Error()
    peers.push([when(d.ts), pc(d.cpu), pc(d.gpu), gb(d.ram), spaceGB(d.local[1]), pc(d.power?.level)])
  } catch {
    peers.push(['Invalid summary'])
  }
  peers = peers.slice(-20)
  showPeers()
}
function showPeers() {
  $('peers').innerHTML =
    '<div class="scroll"><table><tr><th>Snapshot</th><th>CPU</th><th>GPU</th><th>RAM</th><th>Free</th><th>Battery</th></tr>' +
    peers.map((a) => '<tr>' + a.map((v) => '<td>' + esc(v) + '</td>').join('') + '</tr>').join('') +
    '</table></div>'
}
$('peerInput').onchange = async (e) => {
  for (let f of e.target.files) if (f.size < 2000000) peer(await f.text())
  e.target.value = ''
}
