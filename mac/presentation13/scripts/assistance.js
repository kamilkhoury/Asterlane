function holdSummary122(board, stale) {
  if (stale) return 'Hold status unavailable'
  if (board.policyPending) return 'Background deferral unconfirmed · Check dispatch health'
  const holds = []
  if (board.autoHold > 0) holds.push('Automatic · ' + Math.ceil(board.autoHold) + ' s · Release with Observe')
  if (board.guardHold > 0) holds.push('Guard · ' + Math.ceil(board.guardHold) + ' s · Release with Read only or Off')
  if (!holds.length && board.hold > 0) holds.push('Hold · ' + Math.ceil(board.hold) + ' s · Source unavailable')
  return holds.join(' / ')
}

function policyAllowed122(mode) {
  if (!s || s.portable) return false
  if (['off', 'manual', 'observe'].includes(mode)) return true
  const board = s.board121
  if (!current85() || !board?.ai) return false
  if (mode === 'test') return board.direct && !board.ai.busy && !board.ai.pendingTest
  if (mode === 'check') return !board.ai.checking
  return ['auto', 'direct', 'guard', 'read'].includes(mode)
}
function applyPolicy122(mode) {
  if (policyAllowed122(mode)) send('policy121', mode)
}
function assistance122() {
  if (tab !== 'assistance' || compact) return
  const b = s.board121 || {},
    a = b.ai || {},
    stale = document.body.classList.contains('stale'),
    blocked = s.portable || stale || !b.ai
  const show = (id, text) => {
    if ($(id).textContent !== text) $(id).textContent = text
  }
  const when = (t) => (Number.isFinite(t) && t > 0 ? new Date(t * 1000).toLocaleString() : 'Not recorded')
  const count = (v) => (Number.isFinite(v) ? v.toLocaleString() : '—')
  const ms = (n) => (Number.isFinite(n) ? Math.round(n).toLocaleString() + ' ms' : '—')
  const flag = (v, on, off) => (v === true ? on : v === false ? off : 'Unknown')
  const health = stale ? 'unknown' : a.checking ? 'checking' : a.health || 'unknown'
  $('health122').dataset.health = health
  show(
    'health122',
    {
      checking: 'Checking server…',
      listening: 'Server listening',
      unavailable: 'Server unavailable',
      unknown: 'Server unverified',
      disabled: 'Local advice off',
    }[health] || 'Server unverified',
  )
  show(
    'checked122',
    (a.status || b.status || 'No status received') +
      ' · Last check ' +
      when(a.checked) +
      (Number.isInteger(s.login122)
        ? ' · Login ' + (['off', 'enabled', 'needs approval', 'unregistered'][s.login122] || 'unknown')
        : ''),
  )
  $('lock122').hidden = !blocked
  show(
    'lock122',
    s.portable
      ? 'Read only. Open the Mac app to change settings.'
      : stale
        ? 'Last known settings. Waiting for a fresh reading.'
        : !b.ai
          ? 'Waiting for assistance data.'
          : '',
  )
  show('direct122', flag(b.direct, 'Advice enabled', 'Advice off'))
  show('auto122', flag(b.auto, 'Automatic deferral enabled', 'Automatic deferral off'))
  show('agent122', { off: 'Access off', read: 'Read only', guard: 'Guard enabled' }[b.mode] || 'Unknown')
  const summary = holdSummary122(b, stale)
  show(
    'holds122',
    (summary ? summary + ' · ' : '') +
      'Automatic holds · ' +
      count(b.autoCount) +
      (b.autoLast ? ' · Last ' + when(b.autoLast) : ''),
  )
  for (const el of $('assistance').querySelectorAll('[data-cmd]')) {
    const k = el.dataset.cmd
    el.disabled = !policyAllowed122(k)
    if (k !== 'test' && k !== 'check')
      el.setAttribute(
        'aria-pressed',
        String(
          {
            auto: b.auto === true,
            observe: b.auto === false,
            direct: b.direct === true,
            manual: b.direct === false,
          }[k] ?? b.mode === k,
        ),
      )
  }
  mount84(
    'usage122',
    [
      ['Attempts', count(a.attempts)],
      ['Successful', count(a.successes)],
      ['Failed', count(a.failures)],
      ['Deferred', count(a.deferred)],
      ['Mean time', ms(a.avgMs)],
      ['Last time', ms(a.lastMs)],
    ]
      .map(([k, v]) => '<div>' + k + '<b>' + esc(v) + '</b></div>')
      .join(''),
  )
  show(
    'last122',
    (a.storage === false ? 'History unavailable. Showing this session only. ' : '') +
      'Last attempt · ' +
      when(a.lastAttempt) +
      (a.response ? ' · Last successful reply this session ' + when(a.response.at) : ''),
  )
  const speed = (n) => (Number.isFinite(n) ? count(+n.toFixed(2)) + ' tok/s' : '—')
  const avg = (n) => (Number.isFinite(n) ? count(+n.toFixed(1)) : '—')
  const totals = [
    ['Tokens consumed', count(a.totalTokens), a.totalSamples],
    ['Input tokens', count(a.promptTokens), a.promptSamples],
    ['Output tokens', count(a.completionTokens), a.completionSamples],
    [
      'Mean tokens per reply',
      avg(a.totalSamples && Number.isFinite(a.totalTokens) ? a.totalTokens / a.totalSamples : null),
      a.totalSamples,
    ],
    ['Mean output per reply', avg(a.avgCompletionTokens), a.completionSamples],
    ['Peak output per reply', count(a.maxCompletionTokens), a.completionSamples],
    ['Mean output speed', speed(a.avgTps), a.tpsSamples],
    ['Peak output speed', speed(a.maxTps), a.tpsSamples],
    ['Latest output speed', speed(a.lastTps), a.tpsSamples],
  ]
  mount84(
    'tokens122',
    totals
      .map(
        ([label, value, n]) =>
          '<div>' +
          label +
          '<b>' +
          esc(value) +
          '</b><small>' +
          count(n) +
          ' / ' +
          count(a.successes) +
          ' reports</small></div>',
      )
      .join(''),
  )
  const rows = (a.recent || []).slice(0, 12)

  const test = rows.find((x) => x.source === 'test')
  show(
    'result122',
    stale
      ? ''
      : a.pendingTest
        ? 'Test waiting for capacity…'
        : a.busy
          ? 'Local request in progress…'
          : test
            ? 'Last test · ' +
              when(test.at) +
              ' · ' +
              (test.reason || test.state) +
              (Number.isFinite(test.ms) ? ' · ' + ms(test.ms) : '')
            : '',
  )
  show(
    'pending122',
    stale
      ? ''
      : a.busy
        ? 'Waiting for local inference…'
        : a.deferredReason || (!rows.length ? 'No recent inference activity.' : ''),
  )
  mount84(
    'recent122',
    rows
      .map(
        (x) =>
          '<li><time>' +
          esc(when(x.at)) +
          '</time><b>' +
          esc(
            x.source === 'test'
              ? 'Inference test'
              : x.source === 'automatic'
                ? 'Automatic · ' + (x.kind || 'incident')
                : 'Local request',
          ) +
          '</b><b>' +
          esc(x.state) +
          ' · ' +
          ms(x.ms) +
          '</b><span>' +
          esc(x.reason || (x.state === 'ready' ? 'Response received' : 'No details reported')) +
          (x.state === 'ready'
            ? '<br>' +
              count(x.totalTokens) +
              ' tokens · ' +
              count(x.promptTokens) +
              ' in / ' +
              count(x.completionTokens) +
              ' out · ' +
              speed(x.tps)
            : '') +
          '</span></li>',
      )
      .join(''),
  )
}
const scenarios122 = [
  ['cpu', 'CPU at 100% · productive', 'info'],
  ['cpu', 'Sustained CPU load', 'watch'],
  ['gpu', 'GPU contention', 'critical'],
  ['io', 'Disk I/O contention', 'critical'],
  ['network', 'Link contention', 'critical'],
  ['memory', 'Critical memory pressure', 'critical'],
  ['memory', 'Elevated memory pressure', 'watch'],
  ['thermal', 'Thermal pressure', 'critical'],
  ['disk', 'Storage reserve', 'critical'],
  ['battery', 'Battery critically low', 'critical'],
  ['battery', 'Low battery', 'watch'],
  ['power', 'Power deficit', 'watch'],
  ['mismatch', 'Power sensors disagree', 'info'],
  ['sensor', 'Stale battery reading', 'unknown'],
  ['recovering', 'Battery recovering', 'clear'],
  ['wifi', 'Weak Wi-Fi', 'watch'],
  ['route', 'Network route changed', 'watch'],
  ['network', 'Network issue', 'watch'],
  ['wait', 'Client timeout', 'critical'],
  ['runtime', 'Model stopped', 'watch'],
  ['overlap', 'Overlapping clients', 'info'],
  ['slow', 'Slow model output', 'info'],
  ['scheduler', 'Priority change failed', 'critical'],
  ['continuity', 'Protection required', 'critical'],
  ['integrity', 'Integrity check failed', 'critical'],
  ['security', 'Security review', 'watch'],
  ['downloads', 'Transfer interrupted', 'watch'],
  ['device', 'Sensor exception', 'watch'],
  ['queue', 'Queue error', 'watch'],
  ['system', 'System emergency', 'critical'],
]
const style122 = {
  critical: ['Critical', '#ff887d', 96],
  watch: ['Warning', '#ffcb74', 69],
  info: ['Information', '#92caff', 52],
  unknown: ['Unknown', '#c0cfd7', 24],
  clear: ['Recovery', '#76e4c4', 87],
}
