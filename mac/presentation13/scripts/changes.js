// Keep only aggregate transitions from the current renderer session.
const changes111 = (() => {
  const dialog = $('whatChanged111')
  const recent = []
  const format = new Intl.DateTimeFormat(undefined, { month:'short', day:'numeric',
    hour:'numeric', minute:'2-digit', second:'2-digit' })
  const date = ts => format.format(ts * 1000)
  const count = n => Number.isSafeInteger(n) && n >= 0 ? String(n) : 'Unavailable'
  let previous, pending = 0, destination
  const fields = ['SSH sessions', 'SSH processes', 'ARP records', 'Inference clients', 'Memory pressure', 'Power source']

  function snapshot(frame) {
    const o = frame.origin
    const arp = frame.fabric?.network82?.arpEvidence
    const valid = arp && fresh95(arp.ts,35)
    const arpCount = !valid ? (arp ? 'Stale' : 'Unavailable')
      : arp.state === 'Observed' ? count(arp.count)
      : ['Partial','Unsupported'].includes(arp.state) ? arp.state : 'Unavailable'
    return {
      ts: frame.ts,
      values: [
        o?.socketState === 'Live' ? count(o.sessions) : 'Unavailable',
        frame.processScanValid === true ? count(o?.sessionProcesses) : 'Unavailable',
        arpCount,
        Array.isArray(frame.clients) ? count(frame.clients.length) : 'Unavailable',
        ['Normal','Elevated','Critical'].includes(frame.pressure) ? frame.pressure : 'Unavailable',
        !frame.power || powerStatus() ? 'Unavailable' : frame.power.ac === true ? 'AC' :
          frame.power.ac === false ? 'Battery' : 'Unavailable',
      ],
    }
  }

  function append(ts, name, before, after) {
    recent.unshift({ts, name, before, after})
    if (recent.length > 24) recent.pop()
    pending++
  }

  function observe(frame) {
    if (destination && !compact) {
      const { view, target } = destination
      destination = null
      if (tab === view) requestAnimationFrame(() => { if (tab === view) inspectSection(target) })
    }
    if (!live13(frame.ts, Date.now()/1000) || frame.ts <= 0 || (previous && frame.ts <= previous.ts)) return
    const next = snapshot(frame)
    if (previous) {
      if (!live13(previous.ts, next.ts)) {
        append(next.ts, 'Coverage gap', date(previous.ts), 'New baseline')
      } else {
        next.values.forEach((value, i) => {
          const prior = previous.values[i]
          if (prior !== value) append(next.ts, fields[i], prior, value)
        })
      }
    }
    previous = next
    // Do not reorder a list someone is reading, including with a screen reader.
    if (dialog.open && !$('sessionPanel111').hidden && pending) {
      $('updateChanges111').textContent = 'Show latest · ' + Math.min(pending,24) + (pending > 24 ? '+' : '')
    }
  }

  function showLatest() {
    pending = 0
    $('updateChanges111').textContent = 'Show latest'
    $('sample111').textContent = !previous ? 'Waiting for a fresh sample.'
      : (recent.length ? 'Last ' + recent.length + ' · ' : 'No transitions observed · ') +
        'Through ' + date(previous.ts)
    $('changeList111').innerHTML = recent.map(({ts, name, before, after}) =>
      '<li><div><b>' + name + '</b><time>' + esc(date(ts)) + '</time></div>' +
      '<div class="changePair"><span>' + esc(before) + '</span><span>→</span><b>' +
      esc(after) + '</b></div></li>').join('')
  }

  function panel(session) {
    $('releasePanel111').hidden = session
    $('sessionPanel111').hidden = !session
    $('buildDetails111').setAttribute('aria-pressed', String(!session))
    $('session111').setAttribute('aria-pressed', String(session))
    if (session) showLatest()
    dialog.scrollTop = 0
  }

  function open() {
    if (dialog.open) return
    panel(false)
    dialog.showModal()
    $('buildDetails111').focus({preventScroll:true})
    syncAttention109()
  }

  // Never present the previous release's notes as the current build.
  $('changeBrand111').onclick = $('changeHistory111').onclick = open
  $('buildDetails111').onclick = () => panel(false)
  $('session111').onclick = () => panel(true)
  $('updateChanges111').onclick = showLatest
  $('closeChanges111').onclick = () => dialog.close()
  dialog.addEventListener('close', syncAttention109)
  for (const button of dialog.querySelectorAll('[data-area]')) {
    button.onclick = () => {
      const { area:view, target } = button.dataset
      dialog.close()
      go(view)
      if (compact) destination = { view, target }
      else inspectSection(target)
    }
  }
  return { observe }
})()
