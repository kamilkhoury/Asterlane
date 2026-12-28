// Workspace events describe applications. Only independently matched process samples carry rates.
let showEvents14 = false
let pendingSensor14 = null
function inspectSensors14(events) {
  showEvents14 = events
  renderSensors14(true, $('find85').value.trim().toLowerCase())
}
function switchSensors14() {
  if (pendingSensor14 || s.portable || !s.sensors14) return
  const target = !s.sensors14.enabled
  pendingSensor14 = {target, timer: setTimeout(() => {
    pendingSensor14 = null
    $('switch14').disabled = false
    $('status14').textContent = 'No confirmation · refresh'
  }, 10000)}
  $('switch14').disabled = true
  $('status14').textContent = 'Waiting for confirmation'
  send('sensors14', target ? 'on' : 'off')
}
// The desktop frame uses whole seconds and can precede the companion sample.
function currentSensor14(ts, lifetime) {
  const age = s.ts - ts
  return Number.isFinite(ts) && age >= -1 && age < lifetime && !document.body.classList.contains('stale')
}
function renderSensors14(visible, term) {
  const h = s.sensors14
  const box = $('sensor14')
  box.hidden = !visible || s.portable === true || !h
  if (box.hidden) {
    $('activity14').replaceChildren()
    return
  }
  if (pendingSensor14 && h.enabled === pendingSensor14.target) {
    clearTimeout(pendingSensor14.timer)
    pendingSensor14 = null
  }
  const live = h.enabled && h.state === 'Live' && currentSensor14(h.ts, 10)
  box.classList.toggle('reporting', live)
  const state = !live && h.state === 'Live' ? 'Stale' : h.state
  const status = pendingSensor14 ? 'Waiting for confirmation' : state
  if ($('status14').textContent !== status) $('status14').textContent = status
  $('switch14').disabled = !!pendingSensor14
  $('switch14').textContent = h.enabled ? 'Disable sensors' : 'Enable sensors'
  $('pulse14').textContent = [h.ts > 0 ? stamp(h.ts) : '', h.detail].filter(Boolean).join(' · ')
  $('scope14').hidden = !h.enabled
  if (!h.enabled) {
    $('activity14').replaceChildren()
    return
  }
  const apps = h.apps || [], events = h.events || []
  $('apps14').textContent = 'Apps · ' + apps.length
  $('events14').textContent = 'Launches & exits · ' + events.length
  $('apps14').setAttribute('aria-pressed', !showEvents14)
  $('events14').setAttribute('aria-pressed', showEvents14)
  $('loss14').textContent = [h.omitted ? h.omitted + (h.omitted === 1 ? ' app omitted' : ' apps omitted') : '',
    h.dropped ? h.dropped + (h.dropped === 1 ? ' event omitted' : ' events omitted') : ''].filter(Boolean).join(' · ')
  const rows = showEvents14 ? [...events].sort((a,b) => b.ts-a.ts) : apps.map(app => ({app}))
  const matches = rows.filter(({app,kind}) =>
    [app.name,app.bundle,app.pid,kind].join(' ').toLowerCase().includes(term))
  $('count14').textContent = (term ? matches.length + ' matches · ' : '') +
    (showEvents14 ? 'Most recent first' : 'Process receive rate') +
    ' · ' + matches.length + ' listed of ' + rows.length + ' reported' +
    ((showEvents14 ? h.dropped : h.omitted) ? ' · omissions before filtering' : '')
  updateLiveRegion($('activity14'), matches.map(({app:a,kind,ts}) => {
    const measured = live && Number.isFinite(a.rx) && a.rx >= 0 && currentSensor14(a.at, 18)
    const title = kind ? (kind === 'launch' ? 'Launched' : 'Exited') :
      measured ? '↓ ' + rate(a.rx, true) : 'No reading'
    const at = kind ? ts : measured ? a.at : null
    const started = a.start > 0 ? 'Started ' + stamp(a.start) : 'Start unknown'
    return '<div role="listitem"><div><bdi>' + esc(a.name || 'Unknown app') + '</bdi>' +
      (live && !kind && a.active ? ' · Foreground' : '') + '<small><bdi>' +
      esc(a.bundle || 'No bundle ID') + '</bdi></small></div><div>PID ' + esc(a.pid) +
      '<small>' + started + '</small></div><div>' + esc(title) +
      '<small>' + (at ? stamp(at) : '—') + '</small></div></div>'
  }).join('') || '<small role="listitem">' + (term ? 'No matching apps or events' : 'No observations yet') + '</small>')
}
