const levels = {
  red: '! Critical',
  amber: '▲ Watch',
  violet: '⇄ Related',
  blue: '● Busy',
  green: '✓ Normal',
  gray: '— Unknown',
}
const badge = (l) => '<span class="tag ' + l + '">' + levels[l] + '</span>'
const when = (t) => (t ? new Date(t * 1000).toLocaleString() : '—')
const speed = (v) => num(v, 2, ' t/s')
function hotcell(k, x) {
  if (x == null) return ''
  const scale = {
    4: [100, 250],
    5: [s.ram * 0.1, s.ram * 0.25],
    6: [s.ram * 0.1, s.ram * 0.25],
    7: [50e6, 250e6],
    8: [50e6, 250e6],
    11: [25e6, 100e6],
  }[k]
  if (!scale || !scale[0] || x < scale[0]) return ''
  return x >= scale[1] ? 'heat2' : 'heat1'
}
// A healthy or collecting row is status, not an outstanding finding.
function assessment() {
  const items = s.diagnosis.findings || []
  const rows = items.filter((x) => x.key !== 'ok')
  const lead = rows[0] || items[0] || {
    key: 'ok',
    level: 'gray',
    title: 'Assessment unavailable',
    why: 'No assessment was returned for this sample.',
    action: 'Review the available readings.',
    page: 'system',
  }
  const count = rows.length || (lead.level === 'green' ? 0 : null)
  return { rows, lead, count }
}
function signals() {
  const { lead } = assessment(),
    m = s.speed.latest,
    rec = s.speed.records?.[m?.model],
    live = inferenceDisplay(s).rate
  $('summary').className = 'hero ' + lead.level
  $('speedstrip').innerHTML =
    '<div class="spread"><h2>Local model output</h2><button onclick="go(&quot;inference&quot;)">All records →</button></div><div class="strip">' +
    [
      ['Live · 3 sec', speed(live)],
      ['Weighted average', speed(rec?.decode?.avg)],
      ['Best ≥ 60 sec', speed(rec?.sustained?.peak[0])],
      ['Peak · 3 sec', speed(rec?.burst?.peak[0])],
    ]
      .map(([k, v]) => '<div><small>' + k + '</small><strong>' + v + '</strong></div>')
      .join('') +
    '</div><small>' +
    esc(m?.model || 'No model with timed output') +
    ' · ' +
    (rec?.decode?.count || 0) +
    ' timed runs · ' +
    (s.clients == null ? 'Client activity unavailable' : s.wait ? 'Hermes silent ≥ ' + s.wait + ' s' : 'All clients combined') +
    '</small>'
}
function showBannerTest() {
  const message = s?.portable ? '' : s?.bannerTest || ''
  for (const id of ['bannerReceipt', 'labReceipt']) {
    const node = $(id)
    if (node.textContent !== message) node.textContent = message
    node.hidden = !message
    let details = document.getElementById(id + 'Evidence')
    const rows = Array.isArray(s?.bannerEvidence) ? s.bannerEvidence.slice(0, 5) : []
    if (!details && rows.length) {
      details = document.createElement('details')
      details.id = id + 'Evidence'
      const title = document.createElement('summary')
      title.onclick = (event) => event.stopPropagation()
      title.textContent = 'Timing and audio'
      details.append(title, document.createElement('pre'))
      details.lastChild.style.cssText = 'white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;font-variant-numeric:tabular-nums'
      node.after(details)
    }
    if (details) {
      const lines = rows.join('\n')
      if (details.lastChild.textContent !== lines) details.lastChild.textContent = lines
      details.hidden = !message || !lines
    }
  }
}
function dashboardSignals() {
  showBannerTest()
  let d = s.diagnosis
  const { rows, lead } = assessment()
  mount84('signalsBody', (rows.length ? rows : [lead]).map(x =>
    '<div class="sourceReading ' + x.level + '">' + badge(x.level) +
    '<span>' + esc(x.title) + '</span></div>').join(''))
  const form = $('thresholds')
  const feedback = () => $('feedback')
  const field = k => $('limit' + k)
  const setMessage = text => {
    if (feedback().textContent !== text) feedback().textContent = text
  }
  const same = (a, b) => Object.keys(a).every(k => a[k] === b[k])
  const write = values => {
    for (const [key, value] of Object.entries(values)) {
      const el = field(key)
      if (el.type === 'checkbox') el.checked = !!value
      else el.value = value
    }
    form.applied = { ...values }
    form.dirty = false
    field('urgent').removeAttribute('aria-invalid')
    if ($('reloadLimits')) $('reloadLimits').hidden = true
  }
  const finish = text => {
    clearTimeout(form.timeout)
    form.request = null
    for (const input of form.elements) input.disabled = !!s.portable
    setMessage(text)
  }
  if (!$('thresholds').children.length) {
    $('thresholds').innerHTML =
      '<strong class="limitTitle">Resource thresholds</strong>' +
      [
        ['cpu', 'CPU % · 60–99', 60, 99],
        ['wait', 'No reply · 10–300 s', 10, 300],
        ['drain', 'AC deficit · 2–60 W', 2, 60],
        ['wifi', 'Wi-Fi · −90 to −45 dBm', -90, -45],
        ['low', 'Low battery % · 5–80', 5, 80],
        ['urgent', 'Urgent % · 1–40', 1, 40],
        ['diskGB', 'Free GB · 0 auto, up to 10,000', 0, 10000],
      ]
        .map(
          ([k, name, lo, hi]) =>
            '<label>' +
            name +
            '<input id="limit' +
            k +
            '" required type="number" min="' +
            lo +
            '" max="' +
            hi +
            '" value="' +
            d.limits[k] +
            '"></label>',
        )
        .join('') +
      '<strong class="limitTitle">Delivery</strong><label>Repeat minutes · 1–60<input type="number" id="limitrepeat" min="1" max="60" required></label>' +
      ['sound', 'extra']
        .map(
          (k) =>
            '<label><input type="checkbox" style="width:auto;display:inline" id="limit' +
            k +
            '" ' +
            (d.limits[k] ? 'checked' : '') +
            '> ' +
            (k === 'sound' ? 'Play system sound' : 'Include red CPU and client waits') +
            '</label>',
        )
        .join('') +
      '<button id="saveLimits">Save alerts</button><span id="feedback" role="status"></span>'
    form.after(Object.assign(document.createElement('button'), {
      id: 'reloadLimits', type: 'button', textContent: 'Discard draft and load current values',
      hidden: true, onclick: () => {
        if (form.request || !current85()) return
        write(s.diagnosis.limits)
        setMessage('Loaded current values.')
      },
    }))
    write(d.limits)
    form.oninput = () => {
      form.dirty = true
      field('urgent').removeAttribute('aria-invalid')
      $('reloadLimits').hidden = false
      setMessage('Unsaved changes')
    }
    form.onsubmit = e => {
      e.preventDefault()
      if (s.portable || form.request) return
      if (!current85()) return setMessage('Waiting for a fresh reading.')
      const limits = s.diagnosis.limits
      const values = {}
      for (const k of Object.keys(limits)) {
        const input = field(k)
        values[k] = input.type === 'checkbox' ? +input.checked : +input.value
      }
      if (values.urgent >= values.low) {
        field('urgent').setAttribute('aria-invalid', 'true')
        field('urgent').focus()
        return setMessage('Urgent must be lower than Low.')
      }
      if (same(values, limits)) {
        write(limits)
        return setMessage('No changes')
      }
      if (!same(form.applied, limits)) return setMessage('Settings changed elsewhere. Reload before saving.')
      const id = Array.from(crypto.getRandomValues(new Uint8Array(16)),
        n => n.toString(16).padStart(2, '0')).join('')
      form.request = { id, values }
      for (const el of form.elements) el.disabled = true
      $('reloadLimits').hidden = true
      setMessage('Saving and checking the file…')
      form.timeout = setTimeout(() => {
        finish('Outcome unconfirmed. Review applied values before retrying.')
        $('reloadLimits').hidden = false
      }, 15000)
      send('thresholds', JSON.stringify({ ...values, _request: id, _expected: form.applied }))
    }
  }
  $('alarmControls').hidden = !!s.portable
  const receipt = d.preferenceReceipt
  if (form.request && receipt?.request === form.request.id && current85()) {
    if (receipt.state === 'saved' && same(form.request.values, d.limits)) {
      write(d.limits)
      finish('Saved and verified')
    } else if (receipt.state !== 'saved') {
      finish(receipt.state === 'conflict' ? 'Settings changed elsewhere. Reload before saving.' :
        receipt.state === 'rejected' ? 'Save rejected. Check the limits or file access.' :
          'Outcome unconfirmed. Review applied values before retrying.')
      $('reloadLimits').hidden = false
    }
  }
  if (!form.request) {
    for (const input of form.elements) input.disabled = !!s.portable
    if (!same(form.applied, d.limits)) {
      if (form.dirty) setMessage('Settings changed elsewhere. Reload before saving.')
      else {
        write(d.limits)
        setMessage('Current settings updated.')
      }
    }
  }
  $('reloadLimits').disabled = s.portable || !current85() || !!form.request
  $('alarmLog').innerHTML = details((s.alerts || []).slice(0, 6).map((r) => [stamp(r.time), r.text]))
  $('applied').innerText =
    (s.portable
      ? 'Visual dashboard only'
      : 'Active · ' +
        (d.limits.sound ? 'Sound on' : 'Visual only') +
        ' · ' +
        d.limits.repeat +
        ' min reminders') +
    ' · Battery ' +
    d.limits.low +
    '% / ' +
    d.limits.urgent +
    '% · ' +
    d.limits.cpu +
    '% CPU · ' +
    d.limits.wait +
    ' s wait · ' +
    d.limits.drain +
    ' W · ' +
    d.limits.wifi +
    ' dBm · Storage ' + (d.limits.diskGB ? d.limits.diskGB + ' GB' : 'automatic') +
    ' · Extra alerts ' + (d.limits.extra ? 'on' : 'off')
  $('log').innerHTML =
    d.incidents
      .map(
        ([t, l, x]) =>
          '<div class="spread detail">' +
          badge(l) +
          '<b>' +
          esc(x) +
          '</b><small>' +
          when(t) +
          '</small></div>',
      )
      .join('') || '<p>No transitions recorded yet.</p>'
}
