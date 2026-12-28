$('score83').insertAdjacentHTML(
  'afterend',
  '<button id="quick85" onclick="go(\'downloads\')" hidden></button>',
)
function status85(busy) {
  $('receiptNote85').textContent = busy
    ? 'Reading files · keep Asterlane open. No changes are made to the source.'
    : 'Ready · Save the ID separately from the local receipt.'
  document.querySelectorAll('#receipt85 button').forEach((b) => (b.disabled = busy))
}
let refreshAt106 = 0
function refresh106Now() {
  refreshAt106 = Date.now() / 1000
  send('refresh106')
  downloads85()
}
let selected113 = '',
  filter113 = 'Live'
function recovery113(term) {
  const rows = s.registry113
  if (!rows) {
    mount84('rec113', '<p>Recovery history unavailable · check source diagnostics</p>')
    return
  }
  const caution = (r) => /review|check|delayed|error|same revision|retry|stale/i.test(r.state)
  const closed = (r) => /^(Done|Verified|Saved|Canceled)$/.test(r.state) || !r.live
  const filters = { Live: (r) => !closed(r), Attention: (r) => r.live && caution(r), History: closed }
  const matches = rows.filter((r) => (r.label + ' ' + r.mode + ' ' + r.state).toLowerCase().includes(term))
  const subset = matches.filter(filters[filter113])
  const list = filter113 === 'History' ? subset : orderedTransfers(subset)
  const when = (t) => (t ? new Date(t * 1000).toLocaleString() : '—')
  const stats = (r) =>
    r.total > 0 && r.size != null
      ? meterPercent((100 * r.size) / r.total) + '%'
      : r.size != null
        ? spaceGB(r.size)
        : '—'
  const line = (r) => {
    const open = r.id === selected113
    const title = (r.live ? '' : 'Last seen · ') + r.state
    const speed = r.live && r.speed != null ? rate52(r.speed) : '—'
    const bars =
      r.total > 0 && r.size != null
        ? receivedMeter(
            (100 * r.size) / r.total,
            !closed(r) &&
              !caution(r) &&
              !/(paused|waiting|queued)/i.test(r.state) &&
              r.speed > 0 &&
              s.ts - r.lastByte < 10 &&
              r.lastByte <= s.ts + 5,
            null,
            r.live && caution(r) && !/error|failed/i.test(r.state) ? 'review' : r.state,
          )
        : ''
    const events = r.events
      .slice()
      .reverse()
      .map(
        ([t, n, b]) =>
          '<li><time>' +
          esc(when(t)) +
          '</time>　' +
          esc(n) +
          (b != null ? '　' + esc(spaceGB(b)) : '') +
          '</li>',
      )
      .join('')
    return (
      '<article><button class="item113" aria-expanded="' +
      open +
      '" data-id="' +
      esc(r.id) +
      '" onclick="selected113=selected113===this.dataset.id?&quot;&quot;:this.dataset.id;downloads85()"><span><b>' +
      esc(r.label) +
      '</b><small>' +
      esc(r.mode) +
      '</small></span><span class="' +
      (caution(r) ? 'alert113' : '') +
      '">' +
      esc(title) +
      '</span><span>' +
      esc(stats(r)) +
      bars +
      '</span><span>' +
      esc(speed) +
      (open ? '　−' : '　＋') +
      '</span></button>' +
      (open
        ? '<section class="trail113"><b>' +
          esc(r.detail) +
          '</b><p>First recorded ' +
          esc(when(r.start)) +
          ' · Last seen ' +
          esc(when(r.seen)) +
          ' · Last observed growth ' +
          esc(when(r.lastByte)) +
          '</p>' +
          (r.seconds
            ? '<p>Sample average ' +
              esc(rate52(r.delta / r.seconds)) +
              ' · Peak ' +
              esc(rate52(r.peak)) +
              '</p>'
            : '') +
          (r.mode === 'Native partial'
            ? '<p>Check pause, login and resume in the original app. Starting another download could duplicate the file.</p>'
            : '') +
          '<ol>' +
          events +
          '</ol></section>'
        : '') +
      '</article>'
    )
  }
  const chips = Object.keys(filters)
    .map(
      (n) =>
        '<button aria-pressed="' +
        (filter113 === n) +
        '" data-filter="' +
        n +
        '" onclick="filter113=this.dataset.filter;downloads85()">' +
        n +
        ' · ' +
        matches.filter(filters[n]).length +
        '</button>',
    )
    .join('')
  mount84(
    'rec113',
    '<div class="spread"><h2>Recovery timeline</h2><div>' +
      chips +
      '</div></div><p>Choose a row for checkpoints and measured rates. Mirror rates use worker timestamps. Worker totals can overlap individual jobs.</p>' +
      (list.map(line).join('') || '<p>No matching transfers</p>'),
  )
}
