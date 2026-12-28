let mode93 = 'identity'
const levels93 = ['Unknown', 'Observed', 'Correlated', 'Matched']
function choose93(k) {
  mode93 = k
  $('search93').value = ''
  draw93(lastView92)
}
function select93(ip) {
  const a = s.network90,
    v = target90 ? a?.past : a?.live
  const printer = v?.rows?.find((row) => row.ip === ip && row.printer)
  if (printer) return selectPrinter13(printer)
  exact120 = { ip, scope: scopeMap120(v) }
  hub92 = -1
  edge92 = -1
  selected90 = ip
  $('lens90').selectedIndex = 0
  $('find90').value = ip
  page90 = 0
  draw90(true)
  $('detail90').scrollIntoView({ block: 'nearest' })
  $('detail90').focus({ preventScroll: true })
}
function draw93(v) {
  const box = $('evidence93'),
    out = $('results93'),
    q = $('search93').value.toLowerCase(),
    rows = v?.rows || [],
    ports = v?.switches93 || []
  const log = (s.network90?.ledger93 || []).filter((x) => x[0] <= (v?.ts || 0))
  const files = log.filter((x) => x[1] === 'File'),
    calls = log.filter((x) => x[1] === 'Request')
  const sum = (a) => a.reduce((k, x) => k + x[7], 0)
  $('summary93').textContent =
    'Evidence   /   ' +
    (v?.registry93 ?? '—') +
    ' saved interfaces   ·   ' +
    ports.length +
    ' ports   ·   ' +
    sum(files) +
    ' file events   ·   ' +
    sum(calls) +
    ' requests'
  if (!box.open) return
  const buttons = box.querySelectorAll('[data-view93]')
  buttons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view93 === mode93)))
  const lines = [],
    old = out.scrollTop
  function row(title, detail, badge, rank, ip) {
    if (![title, detail, badge, ip].join(' ').toLowerCase().includes(q)) return
    const link = ip && rows.some((x) => x.ip === ip)
    const tag = link ? 'button' : 'div'
    lines.push(
      '<' +
        tag +
        ' class="line93" ' +
        (link ? 'data-ip93="' + esc(ip) + '"' : '') +
        '><span><b>' +
        esc(title) +
        '</b><small>' +
        esc(detail) +
        '</small></span><em class="rank93 r' +
        rank +
        '">' +
        esc(badge) +
        '</em></' +
        tag +
        '>',
    )
  }
  const time = (t) => new Date(t * 1000).toLocaleString()
  let note = ''
  if (mode93 === 'identity') {
    note =
      (v?.bonjour93 ? 'Bonjour sweep started ' + time(v.bonjour93) : 'Waiting for a fresh Bonjour sample') +
      ' · Scores describe evidence strength. A name alone cannot establish ownership.'
    for (const n of rows.filter((n) => n.identity93).sort((a, b) => b.identity93.rank - a.identity93.rank)) {
      const i = n.identity93
      row(
        identity92(v, n),
        [n.ip, n.printer ? linkLabel13(n) : n.radio91?.medium, i.model, ...i.jobs, ...i.evidence]
          .filter(Boolean)
          .join(' · '),
        levels93[i.rank] + ' ' + i.rank + '/3',
        i.rank,
        n.ip,
      )
    }
  } else if (mode93 === 'ports') {
    note = ports.length
      ? 'An AP uplink locates the access point. A direct client needs explicit access-port evidence.'
      : 'No fresh managed switch export. Connect a read-only controller export in ports82.json. Ethernet alone cannot identify a physical port.'
    for (const p of ports) {
      const conflict = rows.some((n) => n.portConflict && p.clients.includes(n.ip))
      row(
        p.switch + ' / ' + p.port + ' · ' + p.state,
        [
          p.speed ? p.speed + ' Mbps' : 'Speed unknown',
          p.vlan ? 'VLAN ' + p.vlan : '',
          p.peer,
          ...p.clients,
          p.source,
          time(p.ts),
        ]
          .filter(Boolean)
          .join(' · '),
        conflict ? 'Conflict' : p.role,
        conflict ? 0 : p.role === 'Direct access' ? 3 : 1,
        p.clients.length === 1 ? p.clients[0] : null,
      )
    }
  } else {
    note =
      'Latest 500 groups · ' +
      (v?.http93 ?? 0) +
      '/2 request feeds · ' +
      sum(calls.filter((x) => x[5] >= 400)) +
      ' HTTP errors. ' +
      (v?.httpLimited93 ? 'Bounded log tail. ' : '') +
      'Times can coincide. Only an explicit source in a file record establishes attribution.'
    const hits = new Map()
    for (const c of calls)
      if (c[5] >= 200 && c[5] < 300) {
        if (!hits.has(c[0])) hits.set(c[0], new Set())
        hits.get(c[0]).add(c[3] + ' · ' + c[2])
      }
    for (const [at, kind, ip, user, file, num, svc, count] of mode93 === 'files' ? files : calls) {
      const peers = hits.get(at),
        same = peers?.size === 1 ? [...peers][0] : ''
      if (kind === 'File')
        row(
          file || 'Filename unavailable',
          [
            time(at),
            svc,
            user,
            num == null ? '' : num.toLocaleString() + ' bytes',
            ip || (same ? 'Same second · ' + same : 'No source address'),
            count > 1 ? '× ' + count : '',
          ]
            .filter(Boolean)
            .join(' · '),
          ip ? 'Recorded IP' : same ? 'Candidate' : 'Unknown',
          ip ? 3 : same ? 2 : 0,
          ip,
        )
      else
        row(
          user + ' · ' + ip,
          time(at) + ' · ' + svc + ' upload · ' + count + ' request' + (count === 1 ? '' : 's'),
          'HTTP ' + num,
          num >= 400 ? 0 : 1,
          ip,
        )
    }
  }
  $('note93').textContent = note
  out.innerHTML = lines.join('') || '<small>No matching observations in this interval.</small>'
  out.querySelectorAll('[data-ip93]').forEach((b) => (b.onclick = () => select93(b.dataset.ip93)))
  out.scrollTop = old
}
