function motion121(toggle = true) {
  let off = document.body.classList.contains('still121')
  try {
    off = toggle ? !off : localStorage.still121 === 'yes'
    localStorage.still121 = off ? 'yes' : 'no'
  } catch {}
  document.body.classList.toggle('still121', off)
  $('reduce121').textContent = off ? 'Allow motion' : 'Use static alerts'
}
motion121(false)
function stats121() {
  const a = s?.stats121,
    q = $('metric121')
  if (!a?.windows) {
    $('values121').textContent = 'Waiting for measurements'
    $('pairs121').textContent = ''
    return
  }
  const keys = Object.keys(a.labels).sort((i, j) => i.localeCompare(j, 'en', { numeric: true })),
    sig = keys.join('/')
  if (q.dataset.keys !== sig) {
    let old = q.value
    q.replaceChildren(...keys.map((k) => new Option(a.labels[k], k)))
    q.value = keys.includes(old) ? old : keys.includes('cpu') ? 'cpu' : keys[0]
    q.dataset.keys = sig
  }
  const k = q.value,
    row = a.windows[$('window121').value]?.[k],
    unit = a.units[k],
    fmt = (x) =>
      Number.isFinite(x)
        ? unit === 'B'
          ? gb(x)
          : unit === 'B/s'
            ? rate52(x)
            : x.toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + unit
        : '—'
  $('values121').innerHTML = row
    ? [
        ['Latest', fmt(a.metrics[k])],
        ['Average', fmt(row.avg)],
        ['Minimum', fmt(row.min)],
        ['95th percentile', fmt(row.p95)],
        ['Peak', fmt(row.max)],
        ['Peak time', new Date(row.peakAt * 1000).toTimeString().slice(0, 8)],
        ['Samples', row.n],
        ['Window end', new Date(a.asOf * 1000).toTimeString().slice(0, 8)],
      ]
        .map(([l, v]) => '<span>' + l + '<b>' + esc(v) + '</b></span>')
        .join('')
    : 'No samples in this window'
  $('pairs121').replaceChildren()
  for (const [other, r, n] of row?.correlations || []) {
    const b = document.createElement('button')
    b.textContent = a.labels[other] + '　' + (r > 0 ? '+' : '') + r.toFixed(2) + ' · ' + n + ' pairs'
    b.onclick = () => {
      q.value = other
      stats121()
    }
    $('pairs121').append(b)
  }
  if (!$('pairs121').children.length) $('pairs121').textContent = 'No qualifying pairs yet'
}
const marked121 = new Set()
$('mark122').innerHTML = icon('assistance')
for (const button of $('assistance').querySelectorAll('[data-cmd]'))
  button.onclick = () => {
    if (!button.disabled) applyPolicy122(button.dataset.cmd)
  }
