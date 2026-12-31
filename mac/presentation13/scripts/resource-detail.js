let resource61 = -1
function open61(i, query = '') {
  resource61 = i
  $('query61').value = query
  $('order61').value = 'usage'
  $('resource61').hidden = false
  render61()
  const panel = $('resource61')
  panel.style.scrollMarginTop = Math.ceil($('head').getBoundingClientRect().bottom + 12) + 'px'
  panel.scrollIntoView({ block: 'start' })
}
function activity61(i) {
  const o = s.origin || {},
    u = o.system || {},
    flows = u.flows?.rows || {},
    scores = s.gpuJobs?.scores || {}
  let jobs = new Map(s.jobs.map((r) => [r[1], r]))
  for (let id of Object.keys(i === 4 ? flows : i === 1 ? scores : {}))
    if (!jobs.has(+id)) jobs.set(+id, [+id === 0 ? 'Kernel traffic' : 'Unresolved process', +id])
  const sshOnly = i === 0 && $('query61').value.toLowerCase() === 'source:ssh'
  const matches = []
  for (const r of jobs.values()) {
    let pid = r[1],
      g = scores[pid],
      f = flows[pid],
      a = sshOnly ? r[4] : r[12] ?? r[4],
      v,
      text
    if (i === 0) {
      v = a
      text = num(a, 1, '%')
    }
    if (i === 1) {
      v = g?.[0]
      text = num(v, 2, ' ms/s') + ' · ' + (g?.[1] || []).join(', ')
    }
    if (i === 3) {
      v = r[13]
      text = num(v, 3, ' W estimated')
    }
    if (i === 2) {
      v = (r[7] || 0) + (r[8] || 0)
      text = 'R ' + rate(r[7]) + ' · W ' + rate(r[8])
    }
    if (i === 5) {
      let m = u.trends?.[pid]
      v = r[6] ?? r[5]
      text =
        (r[6] == null ? 'RSS ' : 'Footprint ') +
        bytes(v) +
        (m
          ? ' · ' +
            (m[0] > 0 ? '+' : '') +
            bytes(m[0]) +
            ' / ' +
            m[1] +
            's' +
            (m[2] ? ' · sustained growth' : '')
          : '')
    }
    if (i === 4 && f) {
      v = f[0] + f[1]
      text = '↓ ' + rate(f[0]) + ' × ' + f[2] + ' · ↑ ' + rate(f[1]) + ' × ' + f[3]
    }
    if (!(v > 0)) continue
    let label = o.rows?.[pid],
      name = r[0],
      job = label?.[1] || r[10] || 'Unknown',
      pri = s.priorities?.[pid]
    if (r[10] === 'WindowServer') job = 'Compositing windows and displays'
    else if (r[10] === 'llama-server') job = 'Local model server'
    else if (r[10] === 'sshd-session') job = 'SSH transport'
    const evidence = lineageRow112(r, s)
    const uid = owner112(r, s)
    const source = evidence
      ? 'SSH #' + evidence.session + ' · UID ' + evidence.uid + ' · ' + (evidence.peer || 'Peer unknown')
      : !s.lineage112 && label?.[2] && label[2] !== 'Unconfirmed' && current85() && o.socketState === 'Live'
        ? 'SSH · ' + label[2]
        : [originText112([r], s), uid == null ? '' : 'UID ' + uid].filter(Boolean).join(' · ')
    let state = (s.control.active || []).includes(String(pid))
      ? 'Reduced'
      : (s.control.pins || []).includes(pid)
        ? 'Pinned'
        : o.preferred?.includes(pid)
          ? 'Preferred SSH'
          : s.control.ids?.[pid]
            ? 'OS managed'
            : 'Observe only'
    matches.push({
      growth: u.trends?.[pid]?.[0] || 0,
      pid,
      name,
      job,
      pri,
      state,
      source,
      ssh: !!evidence,
      v,
      text,
      pp: r[2],
      mem: r[6],
      f,
    })
  }
  return matches.sort((a, b) => b.v - a.v)
}
function render61() {
  compositor62()
  let i = resource61
  if (i < 0 || !s || tab !== 'overview') return
  const energy = $('battery71')
  energy.hidden = i !== 3
  $('powerWork143').hidden = energy.hidden
  if (!energy.hidden) powerWork143.render()
  if (i === 3 && !energy.matches(':active')) {
    const selected = energy.contains(document.activeElement) ? document.activeElement.innerText : null
    const scroll = energy.querySelector('.scroll')?.scrollTop
    energy.innerHTML = powerBody71(s.power, s.chargePlan, true)
    if (scroll && energy.querySelector('.scroll')) energy.querySelector('.scroll').scrollTop = scroll
    if (selected)
      Array.from(energy.querySelectorAll('button'))
        .find((x) => x.innerText === selected)
        ?.focus({ preventScroll: true })
  }
  window.refreshPeers113?.()
  const q = $('query61').value.toLowerCase(),
    order = $('order61').value,
    all = activity61(i),
    list = all.filter((x) => q === "source:ssh" ? x.ssh : [x.name, x.job, x.pid, x.state, x.source].join(' ').toLowerCase().includes(q))
  if (order === 'growth') list.sort((a, b) => b.growth - a.growth)
  if (order === 'priority') list.sort((a, b) => (b.pri?.[0] ?? -1) - (a.pri?.[0] ?? -1))
  if (order === 'memory') list.sort((a, b) => (b.mem || 0) - (a.mem || 0))
  const f = s.origin?.system?.flows,
    sum = (n) => all.reduce((v, r) => v + (r.f?.[n] || 0), 0)
  $('title61').textContent = [
    'CPU · ' + pc(s.cpu),
    'GPU · ' + pc(s.gpu),
    'Disk · ' + rate(s.read) + ' read / ' + rate(s.write) + ' write',
    'Battery · ' + (powerStatus() || pc(s.power.level) + ' · ' + (s.power.now || 'Power status pending')),
    f
      ? 'Network · ↓ ' + sum(2) + ' receiving / ↑ ' + sum(3) + ' sending'
      : 'Network · awaiting flow counters',
    'Memory · ' + s.pressure + ' · ' + gb(s.continuity?.budget) + ' estimated above reserve',
  ][i]
  $('help61').textContent =
    [
      q === 'source:ssh' && !hasOrigins112(s) ? 'SSH ancestry unavailable for this sample.' : q === 'source:ssh'
        ? 'Incoming SSH · active CPU only. Session # is a server PID. UID is the local account. See Processes for idle jobs. Clear the filter to see all sources.'
        : '100% per logical core. System load is averaged across cores.',
      'GPU time in ms per second by API. Overlap and system work prevent an exact percentage split. WindowServer combines many windows. Metal routing · ' +
        (s.origin?.queue?.metal || 'unavailable'),
      'Process reads and writes can differ from physical disk activity due to caching and buffering.',
      'Per-process estimates use available energy counters. Display, peripherals and other system costs can be missing. These estimates do not add up to total battery draw.',
      f
        ? 'Active TCP/UDP flows over ' +
          f.interval +
          ' s, sampled ' +
          ago(f.ts) +
          '. At least 1 KiB/s per direction. Includes LAN. One connection can carry many transfers and count both ways.'
        : 'No recent connection sample.',
      'File-backed ' +
        gb(s.cached) +
        ' · Wired ' +
        gb(s.wired) +
        ' · Compressed ' +
        gb(s.compressed) +
        ' · Swap ' +
        gb(s.swap) +
        ' · Swap out ' +
        rate(s.swapOut) +
        ' · ' +
        (s.continuity?.stage || 'Unknown') +
        '. Trends cover 1–5 min of the same process. Growth alone does not prove a leak.',
    ][i] +
    ' PRI is the macOS scheduling snapshot. Higher values generally run first. NI is the nice adjustment. ' +
    list.length +
    ' active matches.'
  const max = all[0]?.v || 1
  if ($('table61').matches(':active') || $('table61').contains(document.activeElement)) return
  $('table61').innerHTML = list.length
    ? list
        .map(
          (x) =>
            '<tr><td><b>' +
            esc(x.name) +
            '</b><small>' +
            esc(x.job) +
            ' · PID ' +
            x.pid +
            (x.pp != null ? ' ← ' + x.pp : '') +
            ' ' +
            esc(x.source) +
            '</small></td><td>' +
            esc(x.text) +
            '<meter aria-label="Activity relative to busiest process" style="accent-color:var(--info102)" min="0" max="1" value="' +
            x.v / max +
            '" title="Activity relative to busiest process"></meter></td><td>' +
            esc(x.pri ? x.pri[0] + ' / ' + (x.pri[1] ?? '—') : '—') +
            '<small>' +
            esc(x.state) +
            '</small></td><td>' +
            gb(x.mem) +
            '</td><td>' +
            (s.control.ids?.[x.pid] && !s.portable ? act46([x.pid]) : '—') +
            '</td></tr>',
        )
        .join('')
    : '<tr><td colspan="5">No matching activity measured in this sample.</td></tr>'
}

// An SSH ancestor identifies the launch session, never the person using its credentials.
function hasOrigins112(ctx) {
  return !!ctx?.lineage112?.rows && ctx.processScanValid === true &&
    (ctx.frozen === true || live13(ctx.ts, Date.now() / 1000))
}
function lineageRow112(row, ctx) {
  const item = ctx?.lineage112?.rows?.[row[1]]
  if (!item || !hasOrigins112(ctx) || !Number.isSafeInteger(item.session) || item.session < 2 ||
      !Number.isSafeInteger(item.uid) || item.uid < 0 || !item.birth ||
      ctx.control?.ids?.[row[1]] !== item.birth) return null
  return item
}
function owner112(row, ctx) {
  const uid = ctx?.lineage112?.owners?.[row[1]]
  return Number.isSafeInteger(uid) && uid >= 0 && hasOrigins112(ctx) ? uid : null
}
function originText112(members, ctx) {
  const linked = members.filter(r => lineageRow112(r, ctx))
  const vm = members[0]?.[0] === 'Virtual machines'
  if (!linked.length) return vm ? 'Guest origin unknown' : ''
  const label = members.length === 1 ? 'SSH · UID ' + lineageRow112(linked[0], ctx).uid
    : 'SSH ' + linked.length + '/' + members.length
  return vm ? label + ' · host only' : label
}
function trendSSH112(pair) {
  const cpu = s.lineage112?.trendCPU
  return pair && hasOrigins112(s) && Number.isFinite(cpu) && cpu >= 0 && cpu <= pair[1]
    ? num(cpu, 1, '%') + ' of ' + num(pair[1], 1, '%') + ' · 100% per core'
    : 'Coverage incomplete'
}
function sshSummary112() {
  const target = $('sshLoad112')
  const available = hasOrigins112(s)
  const linked = available ? s.jobs.filter(r => lineageRow112(r, s)) : []
  const measured = linked.filter(r => Number.isFinite(r[4]) && r[4] >= 0)
  const cpu = measured.reduce((sum, r) => sum + r[4], 0)
  const partial = s.lineage112?.limited || measured.length !== linked.length
  const amount = !available || !measured.length ? '' : cpu > 0 && cpu < 1 ? '<0.01 cores' : (cpu / 100).toFixed(2) + ' cores'
  const text = !available ? 'SSH ancestry unavailable' : !linked.length ? 'No verified SSH jobs' :
    'SSH · ' + linked.length + (linked.length === 1 ? ' job' : ' jobs') + ' · ' + (amount || 'CPU unavailable')
  const caption = text + (available && partial ? ' · partial' : '') + '  ↗'
  if (target.textContent !== caption) target.textContent = caption
  target.setAttribute('aria-label', caption + ' · Inspect active CPU jobs with verified SSH ancestry')
}
function inspectSSH112() {
  open61(0, 'source:ssh')
  $('query61').focus({preventScroll:true})
  $('query61').select()
}

