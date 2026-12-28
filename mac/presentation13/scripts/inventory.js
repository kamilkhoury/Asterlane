let group120 = 'All',
  picked120 = '',
  items120 = [],
  page120 = 0
function pageInventory120(delta) {
  page120 = Math.max(0, page120 + delta)
  picked120 = ''
  $('list120').scrollTop = 0
  render120()
  if (delta && $(delta > 0 ? 'next120' : 'prev120').disabled)
    $('list120').querySelector('button')?.focus({ preventScroll: true })
}
function path120(id) {
  const row = items120.find((x) => x.id === id)
  if (!row) return
  if (row.target === 'graphics' || row.target === 'system') {
    choose80(row.target === 'graphics' ? 1 : 0)
    $('machine80').scrollIntoView({ block: 'start' })
    return
  }
  if (!['network', 'downloads', 'storage', 'radio', 'iot'].includes(row.target)) return
  go(row.target)
  if (row.target === 'network' && row.ip) {
    jump90(0)
    select93(row.ip)
  }
}
function render120() {
  if (tab !== 'system' || compact) return
  const v = s.inventory120
  $('pager120').hidden = !v
  if (!v) {
    items120 = []
    for (const id of ['groups120', 'list120', 'profile120', 'impact120', 'chip120']) {
      const el = $(id)
      el.replaceChildren()
      delete el.dataset.render
    }
    $('chip120').textContent = 'Inventory unavailable · inspect source diagnostics'
    return
  }
  const count = v.cores
  const hot = (s.jobs || [])
    .map((r) => [r[10] || r[0], r[1], r[12] ?? r[4]])
    .filter((r) => Number.isFinite(r[2]) && r[2] > 0)
    .sort((a, b) => b[2] - a[2])
    .slice(0, 4)
  // Inventory reports a count. Only whole-engine counters are sampled.
  const reported = Number.isInteger(count) && count > 0 && count <= 1024
  const marks = reported
    ? '<svg width="100%" height="32" viewBox="0 0 200 32" aria-hidden="true">' +
      '<rect x="1" y="1" width="198" height="30" rx="6" fill="none" stroke="currentColor"/>' +
      '<text x="100" y="21" font-size="13" text-anchor="middle" fill="currentColor">' +
      count + ' cores · inventory only</text></svg>'
    : note53(v.agx && v.profiler && v.agx !== v.profiler ? 'Counts disagree' : 'Count unavailable')
  const valid = live13(s.ts, Date.now() / 1000)
  const gpu = valid && fresh95(v.gpuAt, 20) ? v.gpu :
    valid && fresh95(s.gpuAt ?? s.ts, 20) ? s.gpu : null
  const memory = valid && fresh95(v.gpuMemAt, 20) ? v.gpuMem :
    valid && fresh95(s.gpuAt ?? s.ts, 20) ? s.gpuMem : null
  const bars = (name, n, key) => {
    const signal = signal115(key, n)
    return '<div class="read120" title="' + esc(signal.label) + '"><span>' +
    name +
    '</span><b>' +
    pc(n) +
    '</b>' +
    (Number.isFinite(n)
      ? '<div class="meter"><i style="width:' +
        cap84(n) +
        '%;background:' +
        signal.tone +
        '"></i></div>'
      : '') +
    '</div>'
  }
  mount84(
    'chip120',
    '<div class="duo120"><article><button onclick="go(\'overview\');open61(0)">CPU workloads ↗</button><h2>' +
      esc(s.cores) +
      ' CPU cores</h2><small>Inventory · ' +
      esc(s.hw.pcores) +
      ' performance / ' +
      esc(s.hw.ecores) +
      ' efficiency</small><div class="cpu120">' +
      bars('Total CPU', valid ? s.cpu : null, 'cpu') +
      hot
        .map(
          (r) =>
            '<div class="job120"><span>' +
            esc(r[0]) +
            ' <small>PID ' +
            esc(r[1]) +
            '</small></span><b>' +
            pc(r[2]) +
            '</b></div>',
        )
        .join('') +
      '</div><small>Process usage · 100% represents one CPU core.</small></article>' +
      '<article><button onclick="go(\'overview\');open61(1)">GPU workloads ↗</button><h2>' +
      esc(reported ? count : '—') +
      ' GPU cores</h2><small>' +
      esc(s.chip) +
      ' · AGX ' +
      esc(v.agx) +
      ' / System Profiler ' +
      esc(v.profiler) +
      '</small>' + marks +
      bars('Device', gpu, 'gpu') +
      '<small>Renderer and tiler can overlap. Read each against its own capacity.</small>' +
      '<small>' +
      esc(
        Number.isFinite(gpu) && fresh95(v.gpuAt, 20)
          ? [v.gpuSource, v.gpuAt ? new Date(v.gpuAt * 1000).toLocaleTimeString() : ''].join(' · ')
          : '',
      ) +
      '</small>' +
      bars('Renderer', valid && fresh95(s.gpuAt ?? s.ts, 20) ? s.renderer : null, 'engine') +
      bars('Tiler', valid && fresh95(s.gpuAt ?? s.ts, 20) ? s.tiler : null, 'engine') +
      '<small>Core count only · engine activity overlaps. Per-core load unavailable.</small></article></div>' +
      '<div class="band120"><b>Neural Engine</b> ' +
      (v.ane ? 'Driver detected · activity unavailable' : 'Telemetry unavailable') +
      '<span>' +
      esc(gb(s.ram)) +
      ' system memory · ' +
      esc(gb(memory)) +
      ' GPU use ' +
      esc(
        Number.isFinite(memory) && fresh95(v.gpuMemAt, 20)
          ? [v.gpuMemSource, v.gpuMemAt ? new Date(v.gpuMemAt * 1000).toLocaleTimeString() : ''].join(' · ')
          : '',
      ) +
      '</span></div>',
  )
  const list = v.rows.slice()
  for (const [i, b] of (s.radio10?.items || []).entries())
    list.push({
      id: 'rf' + (b.handle120 || i),
      group: 'Radio',
      label: b.name || 'BLE advertisement',
      source: 'Bluetooth',
      ts: b.ts,
      live: fresh95(b.ts, 120),
      trust: 'Unverified · receive only',
      target: 'radio',
      values: [
        ['Signal', b.level === 127 ? 'Unavailable' : b.level + ' dBm'],
        ['Services', (b.services || []).join?.(', ') || 'Unavailable'],
      ],
    })
  items120 = list
  const groups = ['All', ...new Set(list.map((x) => x.group))]
  if (!groups.includes(group120)) {
    group120 = 'All'
    page120 = 0
    picked120 = ''
  }
  const term = $('find120').value.trim().toLowerCase()
  const rows = list.filter(
    (x) =>
      (group120 === 'All' || x.group === group120) &&
      [x.label, x.group, x.ip, x.source, x.trust, ...x.values.flat()].join(' ').toLowerCase().includes(term),
  )
  const size = 16,
    idx = rows.findIndex((x) => x.id === picked120)
  page120 =
    idx >= 0 ? Math.floor(idx / size) : Math.min(page120, Math.max(0, Math.ceil(rows.length / size) - 1))
  const start = page120 * size,
    visible = rows.slice(start, start + size),
    active = picked120 ? rows[idx] : visible[0]
  const hidden = (v.counts?.truncated || 0) + Number(s.radio10?.truncated || 0)
  const totals120 =
    (rows.length ? start + 1 + '–' + (start + visible.length) : '0') +
    ' of ' +
    rows.length +
    ' matches · ' +
    visible.length +
    ' displayed · ' +
    (list.length + hidden) +
    ' total · ' +
    hidden +
    ' truncated'
  if ($('count120').textContent !== totals120) $('count120').textContent = totals120
  $('prev120').disabled = !page120
  $('next120').disabled = start + size >= rows.length
  mount84(
    'groups120',
    groups
      .map(
        (x) =>
          '<button aria-pressed="' +
          (x === group120) +
          '" data-group="' +
          esc(x) +
          '" onclick="group120=this.dataset.group;page120=0;pageInventory120(0)">' +
          esc(x) +
          ' · ' +
          (x === 'All' ? list.length : list.filter((y) => y.group === x).length) +
          '</button>',
      )
      .join(''),
  )
  const html = visible
    .map(
      (x) =>
        '<button data-row="' +
        esc(x.id) +
        '" aria-pressed="' +
        (active === x) +
        '" onclick="picked120=this.dataset.row;render120();showProfile120()"><b>' +
        esc(x.label) +
        '</b><small>' +
        esc(x.group) +
        ' · ' +
        esc(x.ip || x.source) +
        '</small></button>',
    )
    .join('')
  const box = $('list120'),
    pos = box.scrollTop
  if (box.dataset.render !== html) {
    mount84('list120', html || '<p>No matching records</p>')
    box.scrollTop = pos
  }
  mount84(
    'profile120',
    active
      ? '<div class="spread"><h2>' +
          esc(active.label) +
          '</h2><button data-row="' +
          esc(active.id) +
          '" onclick="path120(this.dataset.row)">Inspect source ↗</button></div><p>' +
          esc(active.trust) +
          ' · ' +
          esc(active.source) +
          '</p>' +
          details([
            ['Evidence', active.live ? 'Current source report' : 'Stale or unavailable'],
            ['Sample time', active.ts ? new Date(active.ts * 1000).toLocaleString() : 'Unavailable'],
            ...active.values,
          ]) +
          '<small>A current observation does not establish ownership or grant control.</small>'
      : 'Choose an available record',
  )
  mount84(
    'impact120',
    '<h2>Dependencies &amp; safeguards</h2><div class="links120">' +
      v.chain.map(([k, z]) => '<div><small>' + esc(k) + '</small><b>' + esc(z) + '</b></div>').join('') +
      '</div><p>Concurrent readings · causal link unconfirmed. ' +
      esc(v.policy) +
      ' · ' +
      (v.checked ? 'Policy file matches decision' : 'Policy readback pending') +
      '</p><p>Local reserve ' +
      esc(v.floor) +
      ' GB · ' +
      (v.eta == null
        ? 'no sustained depletion forecast'
        : 'estimated ' + Math.ceil(v.eta / 60) + ' min to reserve') +
      ' · ' +
      (s.reserve120 ? 'low headroom' : 'above reserve') +
      '</p>' +
      v.alerts.map((x) => '<p class="flag120">' + esc(x) + '</p>').join('') +
      '<button onclick="go(\'downloads\')">Transfer outcomes ↗</button> <button onclick="go(\'continuity\')">Continuity ↗</button>',
  )
}

// The power row and active notices change the sticky header height.
new ResizeObserver(([entry]) => {
  const height = entry.borderBoxSize?.[0]?.blockSize ?? entry.target.offsetHeight
  $('profile120').style.setProperty('--profile-top', Math.ceil(height) + 8 + 'px')
}).observe($('head'), {box: 'border-box'})

function showProfile120() {
  const profile = $('profile120')
  const rect = profile.getBoundingClientRect()
  if (rect.top < $('head').getBoundingClientRect().bottom || rect.top > innerHeight - 120)
    profile.scrollIntoView({block: 'start'})
}
