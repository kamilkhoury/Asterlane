// Separate clocks for charge, pack health, configured policies and active OS state.
function powerSignals(r) {
  const {b, status} = r
  const now = Math.max(s.ts, Date.now() / 1000)
  const fresh = (t, limit) => !s.frozen && !s.portable && live13(s.ts, now) &&
    Number.isFinite(t) && t > 0 && t <= now && now - t <= limit
  const e = b.electrical || {}
  const observed = fresh(e.stamp, 90) && e.stamp === b.stamp
  const pack = observed ? e.pack || {} : {}
  const adapter = observed && !status && b.ac === true ? e.adapter || {} : {}
  const health = fresh(b.healthAt, 300)
  const profiles = fresh(e.profiles?.at, 90) ? e.profiles : {}
  const system = s.completion?.system
  const holds = fresh(system?.at, 90) ? system.sleepHolds || {} : {}
  const measurement = (x, unit, places = 0) => Number.isFinite(x) ? x.toFixed(places) + unit : 'Unknown'
  const flag = (x, yes = 'Yes', no = 'No') => x === true ? yes : x === false ? no : 'Unknown'
  const observedAt = t => t ? 'Sampled ' + stamp(t) : 'Awaiting sample'
  const line = (name, value) => '<div><dt>' + esc(name) + '</dt><dd>' + esc(value ?? 'Unknown') + '</dd></div>'
  const meter = (label, value, unit, limit = 100) => {
    const known = Number.isFinite(value) && value >= 0 && Number.isFinite(limit) && limit > 0
    const width = known ? Math.min(100, 100 * value / limit) : 0
    return '<div class="ps-meter"><span>' + esc(label) + '</span><b>' +
      esc(known ? Math.round(value) + unit : 'Unknown') + '</b><span aria-hidden="true" class="ps-scale">' +
      (known ? '<i style="width:' + width + '%"></i>' : '') + '</span></div>'
  }
  const block = (name, body) => '<div class="ps-block"><h3>' + name + '</h3>' + body + '</div>'
  const osPct = health && /^\d{1,3}%$/.test(b.maximum) ? parseInt(b.maximum, 10) : null
  const cycles = observed && Number.isFinite(b.cycles) ? b.cycles : null
  const charge = observed && !powerStatus() ? b.level : null
  const flow = !status && b.load > 0 && b.ac === true && b.net <= 0 && b.input <= b.load && b.input - b.net > 0
  const share = flow ? 100 * b.input / (b.input - b.net) : null
  const time = x => x === 0 ? 'Off' : measurement(x, ' min')
  const profile = (key, name) => {
    const p = profiles[key] || {}
    return block(name, '<dl>' + line('Energy mode', ({automatic:'Automatic',low:'Low',high:'High'})[p.mode]) +
      line('Display sleep', time(p.displaysleep)) + line('System sleep', time(p.sleep)) +
      line('Disk sleep', time(p.disksleep)) + line('Power Nap', flag(p.powernap)) +
      line('Wake on network', flag(p.womp)) + line('TCP keepalive', flag(p.tcpkeepalive)) + '</dl>')
  }
  const reason = !observed ? 'Waiting for pack data' : pack.critical === true ? 'Critical battery flag' :
    pack.charging === true ? 'Charging flag on' : pack.fullyCharged === true ? 'Full charge flag on' :
    pack.charging === false ? 'Charging flag off' : 'State unknown'
  const controller = '<div class="ps-grid">' +
    block('Charge & health', meter('Charge now', charge, '%') +
      meter('OS maximum', osPct > 100 ? null : osPct, '%') +
      (pack.cycleLimit ? meter('Cycles / design count', cycles, ' / ' + pack.cycleLimit, pack.cycleLimit) : '<dl>' + line('Cycles', cycles) + '</dl>') +
      '<dl>' + line('Condition', health ? b.condition : null) +
      line('Battery sensor', observedAt(observed && e.stamp)) +
      line('Health report', observedAt(health && b.healthAt)) + '</dl>') +
    block('Battery pack', '<dl>' + line('Controller', reason) +
      line('Temperature', pack.tempC == null ? 'Not reported' : measurement(pack.tempC, ' °C', 1)) +
      line('Pack voltage', measurement(pack.volts, ' V', 2)) +
      line('Current', measurement(pack.amps, ' A', 2)) +
      line('Stored · estimate', measurement(pack.remainingWh, ' Wh', 1)) +
      line('Full · estimate', measurement(pack.fullWh, ' Wh', 1)) +
      line('Full / design', measurement(pack.fullDesignPct, '%', 1)) +
      line('Charge capable', flag(pack.chargeCapable)) + '</dl>') +
    block('External supply', '<dl>' +
      line('Connection', status ? 'Unconfirmed' : flag(b.ac, 'Attached', 'Detached')) +
      line('Selected rating', !status && b.ac && b.rated > 0 ? w(b.rated) : null) +
      line('Voltage', measurement(adapter.volts, ' V', 2)) +
      line('Current', measurement(adapter.amps, ' A', 2)) +
      line('Voltage × current', measurement(adapter.computedW, ' W', 1)) +
      line('Difference vs input', measurement(adapter.deltaW, ' W', 3)) +
      line('UPS detected', flag(health ? b.upsInstalled : null)) +
      line('OS low power', flag(fresh(b.lowPowerAt, 15) ? b.lowPower : null, 'Active', 'Off')) + '</dl>') +
    '</div>'
  const settings = '<details data-key="policy"><summary>Sleep, wake & energy modes</summary>' +
    '<p>Configured profiles · ' + esc(observedAt(profiles.at)) + '. An active sleep hold can override a timer.</p>' +
    '<div class="ps-grid">' + profile('ac','On adapter') + profile('battery','On battery') +
    (profiles.ups ? profile('ups','On UPS') : '') + block('Sleep holds','<dl>' +
      line('System', flag(holds.system)) + line('Idle system', flag(holds.idle)) +
      line('Display', flag(holds.display)) + line('Internal display', flag(holds.internalDisplay)) +
      line('Last check', observedAt(fresh(system?.at, 90) && system.at)) + '</dl>') + '</div></details>'
  return '<div class="ps146"><div class="ps-head"><h3>Power signals</h3>' +
    (s.portable || s.frozen ? '' : '<button onclick="send(\'batterySettings\')">Battery settings ↗</button>') +
    '</div><div class="ps-share">' +
    (share == null ? '<small>' + (status ? 'Waiting for aligned input and demand.' :
      b.net > 0 ? 'Surplus input is charging the battery.' : b.ac === false ? 'Running on battery.' :
      'Source split unavailable.') + '</small>' :
      '<div>Adapter <b>' + Math.round(share) + '%</b><span>Share of demand</span>Battery <b>' +
      (100 - Math.round(share)) + '%</b></div><div class="ps-track" aria-hidden="true"><i style="width:' +
      share + '%"></i></div>') + '</div>' + controller +
    '<small>Charge is relative to today’s full capacity. OS maximum estimates health. The cycle count is a reference, not a replacement date. Stored energy uses pack voltage at measurement time. Input is measured at the Mac, not the wall.</small>' +
    settings + '<details data-key="diagnostics"><summary>Charging diagnostics & estimates</summary><dl>' +
    line('Time to full', measurement(status ? null : pack.minutesToFull, ' min')) +
    line('Time to empty', measurement(status ? null : pack.minutesToEmpty, ' min')) +
    line('Power telemetry errors', measurement(adapter.errors,'')) +
    line('Inhibit code', measurement(adapter.notChargingCode,'')) +
    line('Slow charge code', measurement(adapter.slowChargingCode,'')) +
    '</dl><small>Raw codes are controller reports. A nonzero value alone does not establish a hardware fault. Asterlane recovery targets control workload pacing. macOS manages charging.</small></details></div>'
}
