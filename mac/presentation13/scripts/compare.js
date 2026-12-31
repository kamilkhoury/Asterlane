// Comparison stays read-only. A process identity is never inferred from a chart.
let held84 = null
$('rank83').insertAdjacentHTML(
  'afterend',
  '<aside id="compare84" hidden><div class="top83"><b>Change over time</b><button id="release84">Return live</button></div><div id="delta84"></div><small id="interval84"></small></aside>',
)
$('bar83').insertAdjacentHTML(
  'beforeend',
  '<button id="inspect130" aria-haspopup="dialog">Inspect</button><button id="hold84" title="Click a graph to pin a sample. Use arrows to step and Escape to release." aria-pressed="false">Compare</button>',
)
// The graph and the resource label have different destinations.
$('periodBar88').insertAdjacentHTML('beforeend',
  '<button id="prior150" aria-label="Previous sample" title="Previous sample">‹</button>' +
  '<button id="next150" aria-label="Next sample" title="Next sample">›</button>')
function step150(direction) {
  const t = held84 ?? cursor83 ?? edge88()
  const pair = direction < 0 ? frames83.findLast(([at])=>at<t) : frames83.find(([at])=>at>t)
  if (pair) hold84(pair[0])
}
$('prior150').onclick = () => step150(-1)
$('next150').onclick = () => step150(1)
$('rank83').insertAdjacentHTML('beforebegin',
  '<aside id="side150"><div id="path150"><div><b>Power path</b><small id="source150"></small></div>' +
  '<div id="circuit150"></div><button id="change150" hidden></button></div></aside>')
$('side150').append($('rank83'),$('compare84'))
function end84() {
  held84 = null
  cursor83 = null
  $('compare84').hidden = true
  $('rank83').hidden = false
  $('hold84').setAttribute('aria-pressed', 'false')
  $('hold84').textContent = 'Compare'
  $('sheet83').classList.remove('held84')
  inspect83()
}
function hold84(t) {
  const pair = nearest84(frames83, t)
  if (!pair || inGap83(t) || Math.abs(t - pair[0]) > gap85(t)) return
  held84 = cursor83 = pair[0]
  $('compare84').hidden = false
  $('rank83').hidden = true
  $('hold84').setAttribute('aria-pressed', 'true')
  $('hold84').textContent = 'Held'
  $('sheet83').classList.add('held84')
  inspect83()
}
$('hold84').onclick = () => (held84 == null ? hold84(cursor83 ?? frames83.at(-1)?.[0]) : end84())
$('release84').onclick = () => {
  end84()
  $('hold84').focus({ preventScroll: true })
}
$('sensors').addEventListener(
  'click',
  (e) => {
    if (!e.detail || !e.target.closest('.sensor')) return
    const r = $('sensors').querySelector('.wave83').getBoundingClientRect()
    if (!r.width || e.clientX < r.left || e.clientX > r.right) return
    e.stopPropagation()
    e.preventDefault()
    e.target.closest('.sensor').focus({preventScroll:true})
    hold84(edge88() - (span83 * 60 * (r.right - e.clientX)) / r.width)
  },
  true,
)
document.addEventListener(
  'keydown',
  (e) => {
    if (
      tab !== 'overview' ||
      compact ||
      document.querySelector('dialog[open]') ||
      e.target.closest('input,select,textarea')
    )
      return
    if (e.key === 'Escape' && held84 != null) {
      end84()
      return
    }
    if (e.key.toLowerCase() === 'c' && cursor83 != null && !e.metaKey && !e.ctrlKey && !e.altKey) {
      e.preventDefault()
      hold84(cursor83)
      return
    }
    if (!frames83.length || held84 == null || !['ArrowLeft', 'ArrowRight'].includes(e.key) || !e.target.closest('#score83'))
      return
    e.preventDefault()
    e.stopPropagation()
    const idx = frames83.findIndex((r) => r[0] === held84)
    hold84(frames83[Math.min(frames83.length - 1, Math.max(0, idx + (e.key === 'ArrowLeft' ? -1 : 1)))][0])
  },
  true,
)
function compare84(pair) {
  const start = nearest84(frames83, pair[0] - 60)
  const valid = start && !inGap83(pair[0] - 60) && Math.abs(start[0] + 60 - pair[0]) <= 5
  const v = pair[1]
  $('delta84').innerHTML = labels83
    .map((label, slot) => {
      const i = seriesIndex115(slot)
      const a = valid ? start[1][i] : null,
        z = v[i],
        ok = Number.isFinite(a) && Number.isFinite(z),
        diff = ok ? z - a : 0
      const text = ok
        ? diff === 0
          ? 'Unchanged'
          : (diff < 0 ? '−' : '+') +
            ([2, 4].includes(i) ? rate52(Math.abs(diff)) : Math.abs(diff).toFixed(1) + ' pp')
        : 'No comparison'
      const arr = frames83.filter((r) => r[0] >= pair[0] - 60 && r[0] <= pair[0] && Number.isFinite(r[1][i]))
      const top = arr.reduce((m, x) => (m == null || x[1][i] > m[1][i] ? x : m), null)
      const peak = top ? 'Peak ' + fmt83(top[1][i], i) + ' at ' + stamp(top[0]) : 'No samples'
      return (
        '<div class="change84"><div><b>' +
        esc(i === 4 ? 'Download' : label) +
        '</b><strong>' +
        esc(text) +
        '</strong></div><small>' +
        esc(peak) +
        '</small></div>'
      )
    })
    .join('')
  $('interval84').textContent = valid
    ? stamp(start[0]) + ' → ' + stamp(pair[0]) + ' · pp = percentage points'
    : 'Insufficient earlier readings'
}
