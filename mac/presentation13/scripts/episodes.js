const thresholds43 = {
  cpu: ['CPU · calibrated', (x) => x.host.cpu, null, pc, 3],
  memory: [
    'RAM pressure',
    (x) => ({ Normal: 0, Elevated: 1, Critical: 2 })[x.host.pressure],
    1,
    (v) => ['Normal', 'Elevated', 'Critical'][v],
    4,
  ],
  swap: ['Swap under pressure', (x) => x.host.swapOut, null, rate, 7],
  disk: ['Disk · calibrated', (x) => x.host.disk, null, rate, 6],
  gpu: ['GPU · calibrated', (x) => x.host.gpu, null, pc, 10],
  wait: ['Inference wait', (x) => x.host.wait, null, (v) => num(v, 0, ' s'), null],
}
// Episode membership uses the decision recorded at the time of capture.
// Unknown calibration interrupts an episode without asserting recovery.
function crossing43(frame, k) {
  const h = frame.host
  const value = thresholds43[k][1](frame)
  if (!Number.isFinite(value)) return null
  if (k === 'memory') return value >= 1
  if (k === 'swap')
    return ['Normal','Elevated','Critical'].includes(h.pressure)
      ? value > 0 && h.pressure !== 'Normal' : null
  if (k === 'wait')
    return Number.isFinite(h.waitLimit) && h.waitLimit > 0 ? value >= h.waitLimit : null
  const code = checkedBand116(h.band)?.[1][{cpu:0, gpu:1, disk:4}[k]]
  if (!code || code === '0') return null
  return '2345ab'.includes(code)
}
function episodes43(frames, k) {
  const value = thresholds43[k][1], runs = []
  let run = null, last = null
  for (const frame of frames) {
    const crossed = crossing43(frame, k)
    if (crossed === null || (last && (frame.t <= last.t || frame.t - last.t > 12))) {
      run = null
      last = null
    }
    if (crossed === null) continue
    if (crossed) {
      if (!run) {
        run = { first: frame, pre: last, peak: frame, count: 0 }
        runs.push(run)
      }
      run.count++
      if (value(frame) > value(run.peak)) run.peak = frame
      run.latest = frame
    } else if (run) {
      run.end = frame
      run = null
    }
    last = frame
  }
  return runs.filter((r) => r.count >= 2)
}
$('incidentType').innerHTML = Object.entries(thresholds43)
  .map(([k, x]) => '<option value="' + k + '">' + x[0] + '</option>')
  .join('')
function incidents43() {
  const all = heldFrames || tape,
    k = $('incidentType').value,
    [, value, , format, field] = thresholds43[k]
  const runs = episodes43(all, k),
    box = $('incidentBody')
  if (!$('episode43').open) return
  if (!all.length) {
    $('incidentNote').textContent = 'Waiting for samples'
    box.replaceChildren()
    return
  }
  const basis = {cpu:'Recorded watch or higher', gpu:'Recorded watch or higher',
    disk:'Recorded watch or contention', memory:'Elevated or critical RAM pressure',
    swap:'Swap out with elevated or critical pressure', wait:'Recorded client wait limit'}
  const has = Object.keys(thresholds43).filter((x) => episodes43(all, x).length)
  $('incidentNote').textContent =
    all.length +
    ' samples · ' +
    stamp(all[0].t) +
    ' – ' +
    stamp(all.at(-1).t) +
    ' · ' + basis[k] + (has.length ? ' · Events in ' + has.join(', ') : '')
  box.replaceChildren()
  if (!runs.length) {
    box.textContent = all.some(f => crossing43(f, k) !== null)
      ? 'No two consecutive readings crossed the recorded limit.'
      : 'No applicable measurements or recorded limits for this interval.'
    return
  }
  for (const run of runs.slice(-6).reverse()) {
    let el = document.createElement('div')
    el.className = 'row incidentRow'
    for (const [label, f] of [
      ['Before', run.pre],
      [run.pre ? 'Start' : 'First seen', run.first],
      ['Peak', run.peak],
      ['Below', run.end],
    ]) {
      if (!f) continue
      let b = document.createElement('button')
      const k2 = k === 'disk' && f.host.read > f.host.write ? 5 : field
      const pid =
        k2 != null
          ? f.jobs.filter((x) => x[k2] > 0).sort((a, b) => b[k2] - a[k2])[0]?.[1]
          : k === 'wait'
            ? f.clients?.filter((x) => x.state === 'No reply yet').sort((a, b) => b.seconds - a.seconds)[0]
                ?.pid
            : null
      b.textContent = label + ' · ' + stamp(f.t) + ' · ' + format(value(f))
      b.onclick = () => {
        if (k2 != null) {
          field43 = k2
          $('resource43').value = String(field43)
        }
        if (pid != null) pickSample43(f.t, pid)
        else {
          if (!heldFrames) {
            heldFrames = tape.slice()
            frozenMetrics = new Map(buffer)
          }
          $('mapTime').max = heldFrames.length - 1
          $('mapTime').value = heldFrames.indexOf(f)
          node42 = ''
          if (k === 'gpu') {
            mode42 = 'corr'
            $('mapMetric').value = 'gpu'
          } else mode42 = 'client'
          drawMap()
        }
        $('mapBoard').scrollIntoView({ block: 'center' })
      }
      el.append(b)
    }
    let note = document.createElement('small')
    note.textContent =
      run.count +
      ' samples' +
      (run.end
        ? ' · below threshold after ' + (run.end.t - run.first.t) + ' s'
        : run.latest === all.at(-1)
          ? ' · no confirmed end'
          : ' · incomplete')
    el.append(note)
    box.append(el)
  }
}

go('overview')
