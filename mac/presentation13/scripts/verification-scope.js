// Journal keys stay stable across remounts. Only the current observation names the volume.
function remoteLane130(lane) {
  return lane.name === 'Drive 1' || lane.remote130 === true
}

function laneLabel(lane) {
  if (!remoteLane130(lane)) return lane.name
  if (lane.mount126) return lane.mount126
  return lane.mount126 === null ? 'Network storage · no mount' : 'Network storage'
}

function scopedPath130(w, key) {
  const slash = key.indexOf('/')
  const name = slash < 0 ? key : key.slice(0, slash)
  const lane = w.lanes?.find(x => x.name === name)
  const label = lane ? laneLabel(lane)
    : /^NAS [a-f0-9]{64}$/.test(name) ? 'Unselected share · ' + name.slice(4, 16) : name
  return label + (slash < 0 ? '' : key.slice(slash))
}

function libraryStatus130(w) {
  const row = w.library130
  if (!row) return ''
  const age = Date.now() / 1000 - row.updated
  const state = age > 360 || age < -2 || !currentIntegrity123(w) ? 'stale' : row.state
  const labels = {
    ok: 'Up to date', running: 'Updating', stale: 'Awaiting fresh status',
    review: 'Review needed', partial: 'Some shares offline', retry: 'Retry pending',
    'waiting for drives': 'Waiting for drives', 'slow write': 'Waiting for storage',
    invalid: 'Invalid status', unavailable: 'No status available',
  }
  const last = Number.isSafeInteger(row.last) && row.last > 0 ? ' · Last success ' + when(row.last) : ''
  return '<p class="spread"><strong>Model catalog</strong><span>' +
    esc((labels[state] || 'Unknown') + last) + '</span></p>'
}

function verificationScope126(w) {
  const lanes = w.lanes || []
  const nas = lanes.find(row => row.name === 'Drive 1')
  const remote = lanes.filter(remoteLane130)
  let current = 0
  const roots = lanes.map(row => {
    const alias = row.mount126 ? '/AI/Weights' : ''
    const active = !row.off && !w.error && row.accounting?.valid === true && currentIntegrity123(w)
    if (active) current++
    const state = row.off ? 'offline or inaccessible' : active ? 'inventory current' : 'awaiting inventory'
    const role = row.mount126 ? (row.primary130 ? ' · primary checkpoint location' : ' · read-only share') : ''
    return '<li>' + esc(laneLabel(row) + alias + role + ' · ' + state) + '</li>'
  })
  const providers = Object.entries(nas?.providers126 || {}).map(([name, state]) =>
    '<li>' + esc(name + ' · ' + (currentIntegrity123(w) && !nas.off && !w.error ? state : 'unavailable')) + '</li>')
  const count = remote.length ? remote.length + ' network ' + (remote.length === 1 ? 'share' : 'shares')
    : 'No network shares selected'
  const blocked = w.rejected130 ? '<p role="status">' + esc(w.rejected130) +
    ' invalid or conflicting selections excluded. Review the local verification settings.</p>' : ''
  return libraryStatus130(w) + blocked +
    '<details data-key="scope126"><summary>Verification scope · ' + current + ' of ' + lanes.length +
    ' inventories current · ' + count + '</summary><ul>' + roots.join('') +
    '</ul><p>Only listed folders are monitored. Additional shares require an explicit binding with matching public anchors.</p>' +
    (nas ? '<strong>Advisory manifests · ' + esc(laneLabel(nas)) + '</strong>' +
      (providers.length ? '<ul>' + providers.join('') + '</ul>' : '<p>Awaiting provider inventory</p>') : '') +
    '<p>A current model catalog shows publication status. Signed fingerprints record content on this Mac. A receipt is a separate comparison against a download record.</p></details>'
}

function sourceStatus126(w, lane, row, model) {
  if (!remoteLane130(lane)) return ''
  if (lane.name !== 'Drive 1' && !row.receipts) return '<small>Local fingerprints only · No advisory manifest</small>'
  if (lane.off || w.error || !currentIntegrity123(w)) return '<small>Receipt status unavailable</small>'
  if (row.conflicts > 0) return '<small>Receipt conflicts · ' + row.conflicts.toLocaleString() + '</small>'
  if (!model || row.receipts || !lane.providers126) return ''
  const state = Object.hasOwn(lane.providers126, row.name) ? lane.providers126[row.name] : 'Unsupported'
  return '<small>Advisory manifest · ' + esc(state === 'Available' ? 'No comparable SHA-256' : state) + '</small>'
}
