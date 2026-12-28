// Keep a fixed observation while the operator reads it. No timers, socket reads or job controls.
const workloadTrail = (() => {
  const dialog = $('workloadTrail'), picker = $('trailWorker'), views = $('trailViews')
  const count = n => Number.isSafeInteger(n) && n >= 0 ? n : '—'
  const amount = (v, unit) => !Number.isFinite(v) || v < 0 ? '—' :
    (v > 0 && v < .01 ? '<0.01' : v.toFixed(2)) + ' ' + unit
  const cores = n => amount(n, 'cores')
  const memory = n => Number.isFinite(n) ? amount(n / 2**30, 'GiB') : '—'
  const date = t => Number.isFinite(t) && t > 0 ? new Date(t * 1000).toLocaleString() : '—'
  const facts = entries => '<div class="trailFacts">' + entries.map(([label,value]) =>
    '<div><small>' + esc(label) + '</small><b>' + esc(value) + '</b></div>').join('') + '</div>'
  const fresh = ts => Number.isFinite(ts) && ts <= Date.now()/1000 && Date.now()/1000 - ts <= 7
  const demand = () => fresh(s.ts) && fresh(s.demand122?.ts) && s.demand122.ts <= s.ts ? s.demand122 : null
  const observed = key => s.processScanValid === true && s[key]?.ts === s.ts ? s[key] : null
  const triggers = {}
  let opener, rows = [], guests = []

  for (const view of ['overview','priorities','mini']) {
    const button = triggers[view] = document.createElement('button')
    button.id = 'trail-' + view
    button.className = 'trailButton'
    button.setAttribute('aria-haspopup','dialog')
    button.setAttribute('aria-controls',dialog.id)
    button.innerHTML = '<svg viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="4" cy="10" r="2.5"/><path d="M6.5 10H9Q11 10 11 7V6Q11 4 13 4H14M9 10Q11 10 11 13V14Q11 16 13 16H14"/><circle cx="16" cy="4" r="2.5"/><circle cx="16" cy="16" r="2.5"/></svg>Workload trail'
    if (view === 'mini') {
      const foot = document.createElement('div')
      foot.id = 'trailFoot'
      $('mJump').before(foot)
      const inspect = document.createElement('button')
      inspect.id = 'miniInspect130'
      inspect.textContent = 'Inspect'
      inspect.setAttribute('aria-haspopup','dialog')
      foot.append(button,inspect,$('mJump'))
    } else {
      button.insertAdjacentHTML('beforeend','<span class="trailSummary"></span><strong></strong>')
      const bar = $(view).querySelector('.sectionLinks')
      if (view === 'overview') bar.append(button)
      else bar.after(button)
    }
    button.onclick = () => {
      if (!s || dialog.open) return
      opener = button
      capture()
      show(views.firstElementChild)
      dialog.showModal()
    }
  }

  function refresh() {
    if (!s) return
    const button = triggers[compact ? 'mini' : tab]
    if (!button) return
    const d = demand(), trail = observed('trails122')
    const text = !live13(s.ts, Date.now()/1000) ? 'Readings stale' :
      trail?.observed == null ? 'SSH coverage unavailable' :
      'SSH · ' + count(trail.observed) + ' processes · ' + cores(trail.totalCores) +
      (trail.limited || trail.validCPUCount !== trail.observed ? ' · partial' : '')
    const state = d?.state || 'Unknown'
    const hint = text + ' · Demand ' + state
    if (button.title === hint) return
    button.title = hint
    button.dataset.state = state
    button.setAttribute('aria-label','Workload trail · ' + hint)
    if (!compact) {
      button.querySelector('span').textContent = text
      button.querySelector('strong').textContent = 'Demand · ' + state
    }
  }

  function step(title,detail,style='') {
    return '<li class="' + style + '"><b>' + esc(title) + '</b><small>' + esc(detail) + '</small></li>'
  }
  function path() {
    const r = rows[picker.selectedIndex]
    $('trailPath').hidden = !r
    if (!r) return $('trailPath').replaceChildren()
    const f = r.forward
    const guest = guests.find(g=>g.run && g.run===r.run && g.pid===r.pid && g.birth===r.birth)
    $('trailPath').innerHTML =
      step('SSH session ' + r.session, 'Local UID ' + r.uid + ' · launch ancestry only') +
      step(r.name + ' · PID ' + r.pid, cores(r.cores) + ' · ' + memory(r.footprint) + ' host footprint') +
      (f ? step('SSH forward · TCP ' + f.port, 'Listener PID ' + f.ssh +
          (f.lima ? ' · Lima PID ' + f.lima : '') + ' · ' + num(f.age,1,' s old at capture') +
          (f.partial ? ' · partial' : '') + ' · connection only') :
        step('No unique forward observed','Socket evidence is optional. A job can still be running.','unresolved')) +
      (guest ? step('Declared guest run · VM PID ' + guest.vm, 'Run ' + guest.run + ' · ' +
        cores(guest.cores) + ' · ' + memory(guest.memory) + ' in guest scope','guestLink') :
        step('Guest work unconfirmed','A shared service cannot identify who used its CPU.','unresolved'))
  }
  function sources() {
    const t = observed('trails122'), v = observed('vm121')
    const valid = r => r?.birth && s.control?.ids?.[r.pid] === r.birth
    const machines = (v?.rows || []).filter(valid)
    rows = (t?.rows || []).filter(valid)
    guests = (t?.guests || []).filter(g=>valid(g) && g.vmBirth && s.control.ids[g.vm] === g.vmBirth)
    $('trailRollup').innerHTML = facts([['SSH host CPU',cores(t?.totalCores)],
      ['CPU coverage',count(t?.validCPUCount) + ' / ' + count(t?.observed)],['Host VM services',count(v?.count)]]) +
      '<p>' + (t?.observed == null ? 'SSH ancestry unavailable.' : (t.limited ? 'Partial ancestry. ' : '') +
        rows.length + ' of ' + count(t.observed) + ' SSH descendants listed. One core equals 100% process CPU.') + '</p>'
    $('trailPicker').hidden = !rows.length
    picker.replaceChildren(...rows.map(r=>new Option(r.name + ' · PID ' + r.pid + ' · ' + cores(r.cores))))
    path()
    $('trailPeers').hidden = compact || s.portable || !hasOrigins112(s)
    $('trailMachines').innerHTML = '<h3>Host VM services</h3>' +
      (machines.map(r=>'<article><b>PID ' + count(r.pid) + '</b> · ' +
        esc(cores(Number.isFinite(r.cpu) ? r.cpu/100 : null)) + ' · ' + esc(memory(r.footprint)) +
        ' footprint</article>').join('') || '<p>' + (v?.count===0 ? 'None observed.' : 'No verified readings.') + '</p>') +
      (v?.omitted ? '<p>' + count(v.omitted) + ' additional services omitted.</p>' : '') +
      '<h3>Guest counters · ' + esc(t?.guestState || 'Unavailable') + '</h3>' +
      guests.map(g=>'<article><b>Declared · VM ' + count(g.vm) + ' · launcher ' + count(g.pid) + '</b><p>Run ' +
        esc(g.run) + ' · ' + esc(g.scope) + ' · ' + num(g.age,1,' s old at capture') + '</p>' +
        esc(cores(g.cores)) + ' · ' + esc(memory(g.memory)) + ' used · ' +
        (g.unlimited ? 'no finite scope limit' : esc(memory(g.limit)) + ' limit') + '</article>').join('') +
      '<p>Guest readings require a declared run and a fresh, dedicated scope. Host and guest measurements overlap. Do not add them.</p>'
  }
  function capacity() {
    const d = demand(), q = fresh(s.ts) ? s.origin?.queue : null
    const eta = v => Number.isFinite(v) && v >= 0 ? '≈ ' + Math.ceil(v) + ' s' : '—'
    $('trailCapacity').innerHTML = '<h3>Host demand · ' + esc(d?.state || 'Unknown') + '</h3><p>' +
      esc(d?.reason || 'Fresh host observations required.') + '</p>' + facts([
        ['CPU to ' + pc(d?.cpuLimit),eta(d?.cpuEta)],['Spare RAM to ' + memory(d?.ramFloor),eta(d?.ramEta)],
        ['Sample window',count(d?.samples) + ' over ' + num(d?.span,1,' s')]]) +
      '<p>Projected time if the current trend continues. Spare RAM excludes the reserve. A dash means no usable projection within 30 seconds.</p>' +
      '<h3>New coordinated starts</h3>' + facts([['Demand ceiling',d?.automatic === false ? 'Observe only' : count(d?.cap)],
        ['Effective capacity',count(q?.cap)],['Free slots',count(q?.free)]]) +
      '<p>' + esc(q?.reason || 'Queue state unavailable.') +
      '</p><p>Other safety limits can reduce capacity. Running jobs continue.</p>'
  }
  function incidents() {
    const history = s.episodes122
    $('trailEpisodes').innerHTML = '<h3>Recent pressure episodes</h3>' +
      (!history?.available ? '<p>Incident history unavailable.</p>' : !history.rows?.length ?
        '<p>No episodes recorded.</p>' :
        '<p>Sampled peaks may occur at different times. Each core peak belongs to one process. Counts do not establish cause.</p><ol>' +
        history.rows.slice(0,8).map(r=>'<li><b>' + esc(r.state) + ' · ' + esc(r.reason) + '</b><small>' +
          esc(date(r.start)) + ' – ' + esc(date(r.last)) + ' · ' + count(r.samples) + ' samples</small>' +
          facts([['Host CPU',pc(r.peakCpu)],['Host RAM',memory(r.peakRam)],['VM services',count(r.peakVMs)],
            ['SSH workers',count(r.peakWorkers)],['Largest VM',cores(r.peakVmCores)],['Largest SSH worker',cores(r.peakSshCores)]]) +
          '</li>').join('') + '</ol>')
  }
  function capture() {
    $('trailTime').textContent = (live13(s.ts,Date.now()/1000) ? 'Snapshot · ' : 'Stale snapshot · ') + date(s.ts)
    sources()
    capacity()
    incidents()
    $('trailBody').scrollTop = 0
  }
  function show(active) {
    for (const button of views.children) {
      button.setAttribute('aria-pressed', String(button === active))
      $(button.getAttribute('aria-controls')).hidden = button !== active
    }
    $('trailBody').scrollTop = 0
  }
  for (const button of views.children) button.onclick = () => show(button)
  picker.onchange = path
  $('trailLatest').onclick = capture
  $('trailClose').onclick = () => dialog.close()
  $('trailPeers').onclick = () => {
    if (compact || s?.portable || !hasOrigins112(s)) return capture()
    opener = null
    dialog.close()
    if (tab !== 'overview') go('overview')
    inspectSSH112()
    $('sshPeers113').focus()
  }
  dialog.onclose = () => {
    if (dialog.open) return
    rows = []
    guests = []
    for (const id of ['trailWorker','trailPath','trailMachines','trailRollup','trailCapacity','trailEpisodes'])
      $(id).replaceChildren()
    opener?.focus({preventScroll:true})
    opener = null
  }
  return {refresh}
})()
