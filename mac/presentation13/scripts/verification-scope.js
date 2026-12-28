// Journal keys stay stable across remounts. Only the current observation names the volume.
function laneLabel(lane) {
  if (lane.name !== 'Drive 1') return lane.name
  if (lane.mount126) return lane.mount126
  return lane.mount126 === null ? 'Network storage · no mount' : 'Network storage'
}
function verificationScope126(w) {
  const lanes = w.lanes || []
  const nas = lanes.find(row => row.name === 'Drive 1')
  const roots = lanes.map(row => {
    const alias = row.mount126 ? '/AI/Weights' : ''
    const state = row.off ? 'offline' : row.accounting?.valid && currentIntegrity123(w) ? 'current' : 'awaiting inventory'
    return '<li>' + esc(laneLabel(row) + alias + ' · ' + state) + '</li>'
  })
  const providers = Object.entries(nas?.providers126 || {}).map(([name, state]) =>
    '<li>' + esc(name + ' · ' + (currentIntegrity123(w) && !nas.off ? state : 'unavailable')) + '</li>')
  return '<details data-key="scope126"><summary>Verification scope · ' + lanes.length +
    ' folders</summary><ul>' + roots.join('') + '</ul><strong>Advisory manifests</strong>' +
    (providers.length ? '<ul>' + providers.join('') + '</ul>' : '<p>Awaiting provider inventory</p>') +
    '<p>Only listed folders are monitored. A signature records local content. A receipt compares it with a separate download record. Command-line receipts are checked separately when a file is read.</p></details>'
}

function sourceStatus126(w, lane, row, model) {
  if (lane.name !== 'Drive 1') return ''
  if (lane.off || w.error || !currentIntegrity123(w)) return '<small>Receipt status unavailable</small>'
  if (row.conflicts > 0) return '<small>Receipt conflicts · ' + row.conflicts.toLocaleString() + '</small>'
  if (!model || row.receipts || !lane.providers126) return ''
  const state = Object.hasOwn(lane.providers126, row.name) ? lane.providers126[row.name] : 'Unsupported'
  return '<small>Advisory manifest · ' + esc(state === 'Available' ? 'No comparable SHA-256' : state) + '</small>'
}
