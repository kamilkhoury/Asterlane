const thresholds43 = {
  cpu: ['CPU ≥80%', (x) => x.host.cpu, 80, pc, 3],
  memory: [
    'RAM pressure',
    (x) => ({ Normal: 0, Elevated: 1, Critical: 2 })[x.host.pressure],
    1,
    (v) => ['Normal', 'Elevated', 'Critical'][v],
    4,
  ],
  swap: ['Swap out ≥20 MB/s', (x) => x.host.swapOut, 2e7, rate, 7],
  disk: ['Disk ≥350 MB/s', (x) => x.host.disk, 35e7, rate, 6],
  gpu: ['GPU ≥95%', (x) => x.host.gpu, 95, pc, 10],
  wait: ['Inference wait ≥30s', (x) => x.host.wait, 30, (v) => num(v, 0, ' s'), null],
}
function episodes43(frames, k) {
  const [, value, threshold] = thresholds43[k],
    runs = []
  let run = null,
    last = null
  for (const frame of frames) {
    let n = value(frame)
    if (!Number.isFinite(n) || frame.t - (last?.t ?? frame.t) > 12) {
      run = null
      last = null
    }
    if (!Number.isFinite(n)) continue
    if (n >= threshold) {
      if (!run) {
        run = { first: frame, pre: last, peak: frame, count: 0 }
        runs.push(run)
      }
      run.count++
      if (n > value(run.peak)) run.peak = frame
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
  const has = Object.keys(thresholds43).filter((x) => episodes43(all, x).length)
  $('incidentNote').textContent =
    all.length +
    ' samples · ' +
    stamp(all[0].t) +
    ' – ' +
    stamp(all.at(-1).t) +
    (has.length ? ' · Events in ' + has.join(', ') : ' · No sustained crossings')
  box.replaceChildren()
  if (!runs.length) {
    box.textContent = all.some((f) => Number.isFinite(value(f)))
      ? 'No two consecutive readings crossed this threshold.'
      : 'No readings available for this interval.'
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
        : run.first.t <= all.at(-1).t && value(all.at(-1)) >= threshold && run === runs.at(-1)
          ? ' · no confirmed end'
          : ' · incomplete')
    el.append(note)
    box.append(el)
  }
}

go('overview')
