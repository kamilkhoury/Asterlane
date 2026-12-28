let pinnedMeter = ''
function workerEvidence109(x, note) {
  const exact = n => Number.isSafeInteger(n) && n >= 0 ? n.toLocaleString() + ' B' : 'Unknown'
  const revisions = x.revision || (x.repos || []).map(r => r.revision).filter(Boolean).join(', ')
  const advanced = x.clock?.lastAdvance
  return [
    note,
    'Destination ' + (x.destination || 'See worker report'),
    'Verified ' + exact(x.verified),
    'Last observed advance ' + (advanced ? when(advanced) : 'unknown'),
    'Revision ' + (revisions || 'unknown'),
    'Recovery owner · ' + (x.app || 'Transfer worker'),
    'Method · ' + (x.registered ? 'worker report' : 'manifest readback')
  ].filter(Boolean).join(' · ')
}
function inspectMeter(track, label, key, done, total, at, extra = '', fraction = null) {
  const id = JSON.stringify([label, key]),
    open = pinnedMeter === id
  const valid =
    Number.isSafeInteger(done) && Number.isSafeInteger(total) && total > 0 && done >= 0 && done <= total
  const count = (n) => n.toLocaleString() + ' B'
  const detail = [
    fraction != null ? meterPercent(100 * fraction) + '% of operation' : valid
      ? count(done) + ' of ' + count(total) + ' · ' + count(total - done) + ' remaining'
      : 'Exact byte totals unavailable',
    extra,
    Number.isFinite(at) ? 'Sample ' + new Date(at * 1000).toLocaleString() : '',
  ]
    .filter(Boolean)
    .join(' · ')
  return (
    '<span class="meterInspect">' +
    track +
    '<button type="button" data-id="' +
    esc(id) +
    '" aria-label="' +
    esc('Inspect ' + label) +
    '" aria-expanded="' +
    open +
    '" onclick="pinMeter(this)" onkeydown="if(event.key===&quot;Escape&quot;&&this.getAttribute(&quot;aria-expanded&quot;)===&quot;true&quot;){event.stopPropagation();pinMeter(this)}"></button><span class="meterHint">' +
    esc(label) +
    ' · ' +
    (open ? 'Collapse' : 'Inspect') +
    '</span><small>' +
    esc(detail) +
    '</small></span>'
  )
}
function pinMeter(button) {
  pinnedMeter = pinnedMeter === button.dataset.id ? '' : button.dataset.id
  for (const el of document.querySelectorAll('.meterInspect>button')) {
    const open = el === button && !!pinnedMeter
    el.setAttribute('aria-expanded', String(open))
    el.nextElementSibling.textContent =
      el.getAttribute('aria-label').slice(8) + ' · ' + (open ? 'Collapse' : 'Inspect')
  }
}
