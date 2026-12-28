function surface122(key) {
  const sensors = sensors115
  const i = {
    cpu: 0,
    gpu: 1,
    io: 2,
    battery: 3,
    power: 3,
    sensor: 3,
    recovering: 3,
    mismatch: 3,
    wifi: 4,
    route: 4,
    network: 4,
  }[key]
  if (i != null) return [sensors[i], labels83[i] + ' · Resource history']
  if (key === 'memory') return [ramRow115, 'Memory · Resource history']
  if (['wait', 'runtime', 'overlap', 'slow'].includes(key))
    return [$('model').closest('.card'), 'Local inference']
  if (key === 'thermal' || key.startsWith('device')) return [$('glance82'), 'Temperature sensors']
  if (key === 'scheduler' || key.startsWith('queue')) return [$('rank83'), 'Live workloads']
  if (key === 'system') return [$('overview'), 'Full overview']
  return [$('bell84'), 'Notifications']
}
let demo122 = null
$('all122').textContent = 'Test all · ' + scenarios122.length * 3.5 + ' s'
scenarios122.forEach(([, label], i) => $('scenario122').add(new Option(label, i)))
function sample122() {
  const [key, label, level] = scenarios122[+$('scenario122').value],
    [name, color, pct] = style122[level]
  $('lab122').style.setProperty('--hue122', color)
  $('arc122').setAttribute('stroke-dasharray', pct + ' 100')
  $('band122').textContent = name + ' · Preview'
  $('label122').textContent = label
  $('where122').textContent = surface122(key)[1]
}
function openLab122() {
  $('inbox84').close()
  stop122(false)
  $('nativeTest122').hidden = !!s?.portable
  $('threshold122').textContent =
    'At a displayed 100%, blue signals full CPU activity. Red requires critical strain. Your CPU reference is ' +
    limit101() +
    '%. Reduced motion keeps alerts static.'
  showBannerTest()
  sample122()
  $('lab122').showModal()
}
function start122(all) {
  if (!s) return
  $('lab122').close()
  const origin = tab
  go('overview')
  demo122 = {
    i: all ? 0 : +$('scenario122').value,
    all,
    origin,
    end: Date.now() + (all ? scenarios122.length * 3500 : 12000),
  }
  showCase122()
  $('stop122').focus({ preventScroll: true })
}
function showCase122() {
  const d = demo122,
    [key, label, level] = scenarios122[d.i],
    [el, where] = surface122(key)
  d.target = el
  if (!el.dataset.alert121) {
    void el.offsetWidth
    el.dataset.demo122 = level
  }
  $('step122').textContent =
    'Preview · ' + (d.all ? d.i + 1 + ' / ' + scenarios122.length : '12 s') + ' · ' + style122[level][0]
  $('case122').textContent = label + (el.dataset.alert121 ? ' · Live alert takes priority' : '')
  $('preview122').hidden = false
  const top = $('head').getBoundingClientRect().bottom + 12,
    r = el.getBoundingClientRect()
  const available = innerHeight - top - $('preview122').offsetHeight - 32
  window.scrollBy(0, r.top - top - Math.max(0, (available - r.height) / 2))
  d.timer = setTimeout(
    () => (d.all ? step122() : stop122(true)),
    Math.min(d.all ? 3500 : 12000, Math.max(0, d.end - Date.now())),
  )
}
function step122() {
  const d = demo122
  if (!d) return
  clearTimeout(d.timer)
  delete d.target.dataset.demo122
  if (++d.i === scenarios122.length || Date.now() >= d.end) return stop122(true)
  showCase122()
}
function stop122(back) {
  const d = demo122
  if (!d) return
  demo122 = null
  clearTimeout(d.timer)
  delete d.target.dataset.demo122
  $('preview122').hidden = true
  if (back && tab === 'overview' && !compact) {
    if (d.origin !== 'overview') go(d.origin)
    $(d.origin === 'signals' ? 'openLab122' : 'bell84').focus({ preventScroll: true })
  }
}
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && demo122) stop122(true)
})
