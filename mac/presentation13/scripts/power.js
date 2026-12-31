function powerBody71(b, p, inline) {
  const {status,label,summary,display,when} = power143.read()
  if (status) b = { stamp: b.stamp, healthAt: b.healthAt }
  return (
    power143.detail() + '<div class="powerGrid71"><div>' +
    powerView70() +
    '</div><div><h2>Power &amp; continuity</h2>' +
    (status ? note53('Power · ' + status + ' · ' + summary) : '') +
    pacing125(s.sentinel86, s.sentinel86?.lanes?.find(lane => remoteLane130(lane) && lane.state === 'Reading')
      || s.sentinel86?.lanes?.find(remoteLane130), false) +
    details([
      ['Charge trend', b.history],
      ['Present flow', label],
      ['Controller charge flag', yes(b.charging)],
      ['Condition', b.condition],
      ['Maximum capacity', b.maximum],
      ['Cycles', b.cycles],
      ['Adapter rating', w(b.rated)],
      [(when ? 'Last input / demand' : 'Input / demand'), display.input + ' / ' + display.load],
      [when ? 'Last reported flow' : 'Reported flow', display.signed, 'net'],
      ['Instant current', num(b.current, 0, ' mA')],
      ['Change over 5 min', num(b.change5, 0, ' pts')],
      ['Recent average', w(p?.mean)],
      ['Battery update', ago(b.stamp)],
      ['Health update', ago(b.healthAt)],
      ['Temperature', num(b.temp, 1, ' °C')],
      ['Managed work', p ? 'Stage ' + p.stage + ' of 3' : 'Unknown'],
      ['Policy', power143.policy(p)],
      ['Power evidence', status || !p?.evidence ? 'Awaiting fresh data' :
        p.evidence.count + ' readings over ' + p.evidence.span + ' s'],
      ['Raw gap to full', status ? '—' : num(p?.evidence?.deficit, 0, ' mAh')],
      ['Largest drop to now', status ? '—' : num(p?.evidence?.loss, 0, ' mAh')],
      ['Policy review', p?.automatic ? 'Next fresh battery sample' : 'Observe only'],
      ['Integrity reader', s.sentinel86?.state || 'No reading'],
      ['Background pacing target', pc(p?.percent)],
    ]) +
    (p
      ? '<p>Full recovery target</p><div class="row">' +
        [90, 100]
          .map(
            (v) =>
              "<button onclick=\"send('target'," +
              v +
              ')">' +
              (v === p.target ? '✓ ' : '') +
              v +
              '%</button>',
          )
          .join('') +
        '</div><p>Stage 3 holds new managed work. The scheduler checks sustained charging and stored reserve before easing a hold. A high charge with negative flow is paced. Raw losses of 0.4% and 2% of capacity are the stronger review thresholds. A falling displayed charge or a critical battery can trigger protection earlier. Continuous integrity checks run separately and defer on battery power, serious heat or critical memory pressure. NAS scans adjust to available capacity. Downloads shows the current target and file average.</p>'
      : '') +
    (inline ? '' : '<button onclick="panel46()">Review processes</button>') +
    '</div></div>'
  )
}
function refreshPower71() {
  if ($('panel46').open) list46()
  else render61()
}
function energy46() {
  if (tab === 'overview' && !compact) {
    open61(3)
    return
  }
  mode46 = 'energy'
  $('filter46').hidden = true
  $('caption46').textContent = 'Power & continuity'
  $('result46').textContent = ''
  list46()
  $('panel46').showModal()
}
function list46() {
  const box = $('body46'),
    b = s.power,
    p = s.chargePlan
  if (mode46 === 'energy') {
    updateLiveRegion(box, powerBody71(b, p, false))
    return
  }
  const q = $('lookup46').value.toLowerCase(),
    sort = $('sort46').selectedIndex,
    info = s.inventory?.rows || {}
  let a = s.jobs.filter(
    (r) =>
      (!scope46 || scope46.has(r[1])) &&
      (!q || [r[0], r[10], r[1], ...(s.visibility?.[r[1]] || [])].join(' ').toLowerCase().includes(q)) &&
      (sort !== 2 || info[r[1]]?.flags.length) &&
      (sort !== 4 || !token43(s.control, r[1])) &&
      (sort !== 3 || r[3].startsWith('T')),
  )
  a = order(a, sort === 1 ? 6 : 4)
  box.innerHTML =
    '<small>' +
    a.length +
    ' matched · ' +
    Object.keys(s.visibility || {}).length +
    ' read-only observations / ' +
    s.jobs.length +
    ' visible · Control eligibility and signature checks are separate.</small>' +
    a
      .slice(0, max46)
      .map((r) => {
        const pid = r[1],
          d = info[pid],
          paused = r[3].startsWith('T'),
          app = s.apps?.includes(pid),
          tok = token43(s.control, pid),
          managed = r[0] === 'Qwen · Local'
        const button = (op, label, style = '') =>
          '<button class="' +
          style +
          '" data-command="' +
          op +
          '" data-token="' +
          tok +
          '" ' +
          (busy43 ? 'disabled' : '') +
          '>' +
          label +
          '</button>'
        const reason = s.portable
          ? 'Read only'
          : !tok
            ? 'Read-only · no control token'
            : scope46 && scope46.get(pid) !== s.control.ids[pid]
              ? 'PID changed · reselect'
              : s.control.pins.includes(pid)
                ? 'Protected'
                : Math.abs(Date.now() / 1000 - s.ts) > 12
                  ? 'Expired sample'
                  : ''
        return (
          '<article><strong>' +
          esc(r[10]) +
          ' · PID ' +
          Number(pid) +
          '</strong><small>Parent ' +
          r[2] +
          ' · ' +
          esc(r[3]) +
          ' · ' +
          pc(r[4]) +
          ' CPU · ' +
          gb(r[6]) +
          ' footprint</small>' +
          (s.origin?.rows?.[pid]
            ? '<small style="overflow-wrap:anywhere">' +
              esc([s.origin.rows[pid][2], ...s.origin.rows[pid].slice(4)].join(' · ')) +
              '</small>'
            : '') +
          (s.visibility?.[pid]
            ? (([uid, why, path, parent]) =>
                '<small style="overflow-wrap:anywhere">' +
                esc(
                  'UID ' +
                    uid +
                    ' · ' +
                    parent +
                    ' → ' +
                    pid +
                    ' · ' +
                    why +
                    ' · ' +
                    (r[3].startsWith('Z')
                      ? 'Defunct'
                      : why === 'ESRCH'
                        ? 'Gone at query'
                        : why === 'EPERM'
                          ? 'Restricted by macOS'
                          : 'Observe only'),
                ) +
                '<br>' +
                esc(path || 'Path unavailable') +
                '</small>')(s.visibility[pid])
            : '') +
          (s.completion?.rows?.[pid]
            ? '<small class="evidence48">' + esc(s.completion.rows[pid].join(' · ')) + '</small>'
            : '') +
          (d
            ? '<small>' +
              esc(d.path) +
              '</small><small>Peak ' +
              pc(d.peak) +
              ' · ' +
              d.bursts +
              ' bursts · Δ ' +
              gb(d.growth) +
              ' · ' +
              esc(d.signature || 'Signature unchecked') +
              '</small><b class="amber">' +
              esc(d.flags.join(' · ')) +
              '</b>'
            : '') +
          (reason
            ? '<small>' + reason + '</small>'
            : '<div class="row">' +
              (managed
                ? "<button onclick=\"requestInferenceHold()\">" +
                  (s.held ? 'Resume' : 'Pause') +
                  ' model service</button>'
                : button(paused ? 'resume' : 'pause', paused ? 'Resume' : 'Pause')) +
              (paused ? '' : button('stop', app ? 'Quit' : 'Kill · TERM')) +
              (app && !paused ? button('restart', 'Restart') : '') +
              button('force', 'Force kill', 'danger') +
              (app ? button('hardRestart', 'Force restart', 'danger') : '') +
              button('signature', 'Check signature') +
              '</div>') +
          '</article>'
        )
      })
      .join('') +
    (a.length > max46 ? '<button onclick="max46+=30;list46()">Show more</button>' : '') +
    (!scope46 && sort === 2
      ? '<h2>Recent CPU bursts · read only</h2>' +
        (s.inventory?.recent || [])
          .map((x) => detail(stamp(x[0]) + ' · ' + x[1] + ' #' + x[2], pc(x[3])))
          .join('')
      : '')
}
$('body46').addEventListener('click', (e) => {
  const b = e.target.closest('[data-command]')
  if (!b) return
  const t = b.dataset.token,
    pid = +t.split('/')[0],
    r = s.jobs.find((r) => r[1] === pid),
    op = b.dataset.command
  if (
    !t ||
    busy43 ||
    !r ||
    s.portable ||
    token43(s.control, pid) !== t ||
    Math.abs(Date.now() / 1000 - s.ts) > 12 ||
    !window.webkit?.messageHandlers?.pulse
  ) {
    $('result46').textContent = 'Current native identity required.'
    return
  }
  if (op === 'signature') {
    send('signature', t)
    $('result46').textContent = 'Checking on-disk signature · PID ' + pid
    return
  }
  pending43 = t
  busy43 = true
  attempt43 = { t: s.ts, cpu: s.cpu, head: s.continuity.head, rate: s.liveRate, name: r[10] }
  $('result46').textContent = 'Checking ' + r[10] + ' · PID ' + Number(pid)
  send('recovery', op + '/' + t)
})
