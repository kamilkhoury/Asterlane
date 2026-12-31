function listMode150(button) {
  const list = $('grid90').classList.toggle('asList150')
  button.setAttribute('aria-pressed', String(list))
}
function draw90(force = false) {
  window.renderSockets125?.()
  if (s && tab === 'network') map10('network10')
  if (compact || tab !== 'network' || drag90) return
  const a = s.network90 || {},
    live = a.live || {},
    v = target90 ? (a.target === target90 ? a.past : null) : live
  const stamp = (t) => new Date(t * 1000).toLocaleString(),
    fmt = (x) => (x == null ? '—' : x.toLocaleString() + ' B/s')
  const slider = $('time90')
  slider.min = a.first || s.ts
  slider.max = s.ts
  slider.value = target90 || s.ts
  slider.disabled = !a.first || s.ts === a.first
  $('forward90').disabled = !target90
  $('back90').disabled = !a.first || (target90 || s.ts) - 60 < a.first
  $('clock90').textContent =
    (target90 ? 'Replay  ' : 'Sample  ') + (v?.ts ? stamp(v.ts) : target90 ? stamp(target90) : 'Waiting')
  const k = [
    v?.ts,
    v?.nas && !target90 ? Math.floor((s.ts - v.nas) / 5) : 0,
    target90,
    a.target,
    a.error,
    !target90 && sessionEvidence82(s.fabric?.network82),
    !!(v?.ts && s.ts - v.ts > 30),
  ].join('/')
  if (!force && k === key90) return
  key90 = k
  draw93(v)
  draw94(v)
  const oldScroll = $('detail90').scrollTop,
    oldFocus = document.activeElement?.closest('#scene90 [data-focus120]')?.dataset.focus120
  view91(v)
  trail92(v)
  const rows = v?.rows || [],
    alerts = v?.alerts || [],
    nas = (n) => n.sessions.some((x) => x[0] === 'NAS' || x[0] === 'Client'),
    active = (n) => n.sessions.length
  const stale = !target90 && !fresh95(v?.ts, 30)
  const partialLAN = !target90 && !sessionEvidence82(s.fabric?.network82)
  const tag = (a, b) => '<div><small>' + esc(a) + '</small><b>' + esc(b) + '</b></div>'
  $('coverage90').innerHTML =
    tag('Address entries', v ? rows.length : '—') +
    tag('With sessions', v && !stale ? partialLAN ? (rows.filter(active).length || '—') + ' · partial' : rows.filter(active).length : '—') +
    tag(
      'NAS sample',
      v?.nas
        ? new Date(v.nas * 1000).toLocaleTimeString() +
            ((target90 ? v.ts : s.ts) - v.nas > 20 ? ' · delayed' : '')
        : 'Unavailable',
    ) +
    tag('Switch ports', switchReading90(v)) +
    tag('Log feeds', Object.keys(v?.audit91 || {}).length + ' / 2') +
    tag('Review', v ? alerts.length : '—')
  const term = $('find90').value.toLowerCase(),
    mode = $('lens90').selectedIndex
  const exact = exact120 && $('find90').value === exact120.ip && !mode ? exact120 : null
  const filtered = exact
    ? rows.filter((n) => n.ip === exact.ip && scopeMap120(v) === exact.scope)
    : rows.filter(
        (n) =>
          [
            true,
            active(n),
            nas(n),
            n.events.length,
            alerts.some((x) => x[0] === n.ip),
            n.radio91?.medium === 'Wired',
            onBand13(n, '2.4 GHz'),
            onBand13(n, '5 GHz'),
            !!n.radio91,
            n.events.some((x) => x[1] === 'upload'),
            wireless13(n),
            !!n.printer,
          ][mode] && (JSON.stringify(n) + ' ' + identity92(v, n)).toLowerCase().includes(term),
      )
  // Group all printer endpoints before paging, including those with known radios.
  if ([0, 5, 6, 7, 10, 11].includes(mode))
    filtered.sort(
      (a, b) =>
        Number(!!b.printer) - Number(!!a.printer) ||
        Number(operatorWifi13(b)) - Number(operatorWifi13(a)) ||
        (a.printer && b.printer ? String(a.printer.queue).localeCompare(String(b.printer.queue)) : 0),
    )
  const chosen = selected90 ? filtered.findIndex((row) => row.ip === selected90) : -1
  if (chosen >= 0) page90 = Math.floor(chosen / 7)
  page90 = Math.max(0, Math.min(page90, Math.ceil(filtered.length / 7) - 1))
  display90 = filtered.slice(page90 * 7, page90 * 7 + 7)
  $('page90').textContent = filtered.length
    ? page90 * 7 + 1 + '–' + (page90 * 7 + display90.length) + ' / ' + filtered.length
    : '0'
  $('prev90').disabled = !page90
  $('next90').disabled = (page90 + 1) * 7 >= filtered.length
  const n = filtered[chosen] || display90[0]
  if (n) selected90 = n.ip
  const h = Math.max(320, display90.length * 64 + 26),
    mid = h / 2
  let edges = '',
    boxes = ''
  function box(x, y, w, title, sub, color, i, icon) {
    return (
      '<g transform="translate(' +
      x +
      ' ' +
      (y - 25) +
      ')" ' +
      (i >= 0
        ? 'role="button" tabindex="0" aria-label="' +
          esc(title + ' · ' + sub) +
          '" aria-pressed="' +
          (display90[i].ip === selected90) +
          '" data-index="' +
          i +
          '"'
        : 'role="link" tabindex="0" data-hub="' + (-1 - i) + '" aria-label="' + esc(title) + '"') +
      '><title>' +
      esc(title + ' · ' + sub) +
      '</title><rect width="' +
      w +
      '" height="50" rx="10" fill="' +
      (i >= 0 && display90[i].ip === selected90 ? '#274354' : '#142a38') +
      '" stroke="' +
      color +
      '"/><path d="' +
      icon +
      '" transform="translate(10 15) scale(.85)" stroke="' +
      color +
      '" fill="none" stroke-width="1.6" stroke-linejoin="round"/><text x="36" y="20">' +
      esc(title) +
      '</text><text class="caption90" x="36" y="36">' +
      esc(sub) +
      '</text></g>'
    )
  }
  const nasIcon = 'M1 1H22V21H1ZM1 11H22M5 6H9M5 16H9',
    macIcon = 'M1 3H22V17H1ZM0 21H23',
    peerIcon = 'M11 1L21 6V16L11 21L1 16V6ZM1 6L11 11L21 6M11 11V21'
  const wire91 = 'M4 3H20V15H16V19H8V15H4ZM8 3V9M12 3V9M16 3V9M12 19V23',
    wifi91 = 'M1 7Q12 -2 23 7M4 11Q12 4 20 11M7 15Q12 10 17 15M11 19H13'
  const hubs = [
    ['This Mac', v?.profiles92?.host?.model?.[0] || v?.route || 'Computer', '#89c4ff', macIcon],
    [v?.profiles92?.storage?.[0]?.name || 'Storage', v?.profiles92?.storage?.[0] ? 'NAS · storage' : 'No profile', '#6ce0be', nasIcon],
    [
      v?.router?.model ? 'Starlink ' + v.router.model : 'Router',
      v?.gateway || 'No feed',
      '#9dafbe',
      peerIcon,
    ],
    ['Records', 'Cache / logs', '#9dafbe', peerIcon],
  ]
  const links = []
  display90.forEach((r, i) => {
    const directions = []
    let y = 38 + 64 * i,
      seen = []
    if (r.sessions.some((x) => x[0] === 'Mac')) seen.push(0)
    if (nas(r)) seen.push(1)
    if (r.radio91) seen.push(2)
    else if (!seen.length) seen.push(3)
    for (const j of seen) {
      const set = j >= 2 ? [] : r.sessions.filter((x) => (j === 0 ? x[0] === 'Mac' : x[0] === 'NAS'))
      const rx = set.some((x) => x[5] > 0),
        tx = set.some((x) => x[6] > 0)
      directions.push({hub:j, arrow:rx && tx ? '⇄' : rx ? '→' : tx ? '←' : '·'})
      const path = (offset, rev, move) => {
        const target = mid + (j - 1.5) * 78 + offset
        const yy = y + offset
        const d = rev
          ? 'M368 ' + target + ' C300 ' + target + ' 310 ' + yy + ' 244 ' + yy
          : 'M244 ' + yy + ' C310 ' + yy + ' 300 ' + target + ' 368 ' + target
        return (
          '<path d="' +
          d +
          '" fill="none" stroke="' +
          hubs[j][2] +
          '" opacity="' +
          (selected90 === r.ip ? 1 : 0.68) +
          '" stroke-width="' +
          (selected90 === r.ip ? 2.5 : 1.5) +
          '" ' +
          (j >= 2
            ? 'stroke-dasharray="2 5"'
            : move && !target90 && !stale && (j === 0 || s.ts - v.nas <= 20)
              ? 'class="flow90"'
              : '') +
          '/>' +
          (move
            ? '<path d="M' +
              (rev ? 257 : 355) +
              ' ' +
              ((rev ? yy : target) - 5) +
              'l' +
              (rev ? -10 : 10) +
              ' 5 ' +
              (rev ? 10 : -10) +
              ' 5Z" fill="' +
              hubs[j][2] +
              '"/>'
            : '')
        )
      }
      const label =
        (r.name || r.ip) +
        ' · ' +
        hubs[j][0] +
        (rx ? ' · to ' + hubs[j][0] : '') +
        (tx ? ' · from ' + hubs[j][0] : '')
      const hit =
        'M244 ' + y + ' C310 ' + y + ' 300 ' + (mid + (j - 1.5) * 78) + ' 368 ' + (mid + (j - 1.5) * 78)
      edges +=
        '<g tabindex="0" role="link" data-edge="' +
        j +
        '" data-peer="' +
        i +
        '" aria-label="' +
        esc(label) +
        '"><title>' +
        esc(label) +
        '</title><path class="hot92" d="' +
        hit +
        '" fill="none" stroke="transparent" stroke-width="15" pointer-events="stroke"/>' +
        (rx || tx
          ? (rx ? path(-5, false, true) : '') + (tx ? path(5, true, true) : '')
          : path(0, false, false)) +
        '</g>'
    }
    links.push({row:r,directions})
    const warn = alerts.some((x) => x[0] === r.ip)
    boxes += box(
      12,
      y,
      232,
      identity92(v, r),
      r.ip === 'Unattributed'
        ? 'NAS log group'
        : (warn ? '! ' : '') +
            (operatorWifi13(r)
              ? 'Wi-Fi · band unknown'
              : (r.radio91 ? r.radio91.medium + ' · ' : '') +
                (r.events.length
                  ? r.events.length + ' log events'
                  : r.sessions.length
                    ? [...new Set(r.sessions.map((x) => x[1]))].join(' · ')
                    : r.via[0])),
      warn ? '#ffc17a' : hubs[seen[0]][2],
      i,
      r.radio91?.medium === 'Wired'
        ? wire91
        : wireless13(r)
          ? wifi91
          : r.via.includes('NAS endpoint')
            ? nasIcon
            : peerIcon,
    )
  })
  $('scene90').innerHTML = display90.length
    ? '<svg viewBox="0 0 540 ' +
      h +
      '">' +
      edges +
      boxes +
      hubs
        .map(([title, sub, c, icon], j) => box(368, mid + (j - 1.5) * 78, 160, title, sub, c, -1 - j, icon))
        .join('') +
      '</svg>'
    : '<p style="padding:16px">' +
      esc(
        target90 && !v
          ? 'No saved reading at this time.'
          : !live.ts
            ? 'Waiting for collector…'
            : 'No matching addresses.',
      ) +
      '</p>'
  const pathRow = ({row, directions}, i) =>
    '<div><button data-route-node="' + i + '" aria-pressed="' + (row.ip === selected90) + '">' +
    esc(identity92(v,row)) + '<small>' + esc(row.ip + ' · ' + (knownLink13(row) || wireless13(row) ? linkLabel13(row) : 'Link unknown')) + '</small></button>' +
    directions.map(({hub, arrow}) => '<button data-route-peer="' + i + '" data-route-edge="' + hub +
      '" aria-label="' + esc('Inspect ' + row.ip + (arrow === '→' ? ' sending to ' : arrow === '←' ? ' receiving from ' :
        arrow === '⇄' ? ' exchanging data with ' : ' linked with ') + hubs[hub][0]) + '">' +
      arrow + ' ' + esc(hubs[hub][0]) + '</button>').join('') + '</div>'
  const pathHTML = links.length ? links.map(pathRow).join('') + '<div>' +
    hubs.map(([label], i) => '<button data-route-hub="' + i + '">' + esc(label) + ' ↗</button>').join('') +
    '</div>' : ''
  const list = $('pathList109')
  if (!list.matches(':active')) mount84('pathList109',pathHTML)
  list.onclick = (event) => {
    const button = event.target.closest('button')
    if (!button || list.dataset.render !== pathHTML) return
    const { routeNode, routeHub, routePeer, routeEdge } = button.dataset
    const selector = routeNode !== undefined ? '[data-index="' + routeNode + '"]'
      : routeHub !== undefined ? '[data-hub="' + routeHub + '"]'
      : '[data-peer="' + routePeer + '"][data-edge="' + routeEdge + '"]'
    $('scene90').querySelector(selector)?.onclick()
    $('detail90').focus({ preventScroll:true })
    $('detail90').scrollIntoView({block:'nearest'})
  }
  $('focusRoute109').textContent = n ? [
    target90 ? 'Replay' : stale ? 'Last known' : 'Selected',
    identity92(v,n), n.ip, knownLink13(n) ? n.radio91.medium : wireless13(n) ? 'Wireless · unknown band' : 'Link unknown',
    partialLAN && !n.sessions.length ? 'Session count unknown' : n.sessions.length + ' session records'
  ].join(' · ') : 'No selected address'
  const medium = mapMedia[mode - 5]
  if (medium) {
    const separate = rows.filter(
      (row) =>
        row.printer &&
        !knownLink13(row) &&
        !row.printer.wireless &&
        (JSON.stringify(row) + ' ' + printerName13(row.printer)).toLowerCase().includes(term),
    )
    if (separate.length) {
      const strip = printerStrip13(separate, 'Band unknown · separate from ' + medium + ' clients', v)
      $('scene90').prepend(strip)
    }
  }
  fit92($('scene90'))
  const nodes = $('scene90').querySelectorAll('[data-edge],[data-index],[data-hub],.printerStrip13 button')
  let restored = false
  for (const el of nodes) {
    const d = el.dataset
    d.focus120 = JSON.stringify([
      scopeMap120(v),
      d.address || display90[d.index ?? d.peer]?.ip,
      d.edge,
      d.hub,
      !!d.address,
    ])
    if (d.focus120 === oldFocus) {
      el.focus({ preventScroll: true })
      restored = true
    }
  }
  if (oldFocus && !restored) $('find90').focus({ preventScroll: true })
  $('scene90')
    .querySelectorAll('[data-edge]')
    .forEach((el) => {
      el.onclick = () => {
        hub92 = -1
        selected90 = edgeIP92 = display90[+el.dataset.peer].ip
        edge92 = +el.dataset.edge
        $('detail90').scrollTop = 0
        draw90(true)
        $('detail90').focus({ preventScroll: true })
      }
      el.onkeydown = (e) => {
        if (['Enter', ' '].includes(e.key)) {
          e.preventDefault()
          el.onclick()
        }
      }
    })
  $('scene90')
    .querySelectorAll('[data-index]')
    .forEach((el) => {
      el.onclick = () => {
        hub92 = -1
        edge92 = -1
        selected90 = display90[+el.dataset.index].ip
        $('detail90').scrollTop = 0
        draw90(true)
      }
      el.onkeydown = (e) => {
        if (['Enter', ' '].includes(e.key)) {
          e.preventDefault()
          el.onclick()
        }
      }
    })
  $('note90').textContent = [
    stale ? 'Stale network sample' : '',
    partialLAN ? 'Host LAN sessions unavailable · other sources may still report activity' : '',
    target90 ? 'Historical snapshot' : a.error,
    alerts
      .filter((x) => !x[0])
      .map((x) => x[1])
      .join(' · '),
    v?.gateway ? 'Gateway ' + v.gateway : '',
    a.first ? 'Archive from ' + stamp(a.first) : '',
    'Select a line to inspect both directions',
  ]
    .filter(Boolean)
    .join('   ·   ')
  const panel = $('detail90')
  $('scene90')
    .querySelectorAll('[data-hub]')
    .forEach((el) => {
      el.onclick = () => {
        hub92 = +el.dataset.hub
        draw90(true)
        panel.focus({ preventScroll: true })
      }
      el.onkeydown = (e) => {
        if (['Enter', ' '].includes(e.key)) {
          e.preventDefault()
          el.onclick()
        }
      }
    })
  if (hub92 >= 0 && v && display90.length) {
    const key = 'hub' + hub92,
      keep = panel.dataset.peer === key
    panel.dataset.peer = key
    panel.innerHTML =
      '<button onclick="hub92=-1;draw90(true)">← Address details</button><h3>' +
      esc(hubs[hub92][0]) +
      '</h3>' +
      profile92(v, null, hub92)
    panel.scrollTop = keep ? oldScroll : 0
    return
  }
  hub92 = -1
  const same = panel.dataset.peer === n?.ip
  const prior = (key) => (same ? panel.querySelector('#' + key)?.open : null)
  const fold = (key, label, html, start) =>
    html
      ? '<details id="' +
        key +
        '" ' +
        ((prior(key) ?? start) ? 'open' : '') +
        '><summary onclick="event.stopPropagation()">' +
        esc(label) +
        '</summary>' +
        html +
        '</details>'
      : ''
  const inspect = edgeIP92 === n?.ip ? edge92 : -1
  panel.dataset.peer = n?.ip || ''
  $('detail90').innerHTML = n
    ? '<span class="label92">Selected address</span><h3>' +
      esc(identity92(v, n)) +
      '</h3>' +
      (n.name ? esc(n.ip) + '<br>' : '') +
      edgeInfo92(n, inspect) +
      esc(n.via.join(' · ')) +
      (n.radio91
        ? '<br>' +
          esc(
            [
              n.radio91.signal != null ? n.radio91.signal + ' dBm' : '',
              n.radio91.lease ? 'Active DHCP lease' : '',
            ]
              .filter(Boolean)
              .join(' · '),
          )
        : '') +
      (n.radio91?.bps
        ? '<br><small>Router → client ' +
          mb92(n.radio91.bps[0]) +
          '<br>Client → router ' +
          mb92(n.radio91.bps[1]) +
          '</small>'
        : '') +
      '<br><small>First this run · ' +
      esc(stamp(n.first)) +
      '</small>' +
      alerts
        .filter((x) => x[0] === n.ip)
        .map((x) => '<article><em>' + esc(x[1]) + '</em></article>')
        .join('') +
      fold(
        'identity92',
        n.ip === 'Unattributed' ? 'Why is the source missing?' : 'Hardware & identity',
        profile92(v, n, -1),
        inspect < 0 && mode !== 9,
      ) +
      fold(
        'events92',
        mode === 9 ? 'Upload events' : 'Service events · ' + n.events.length,
        n.events
          .filter((x) => mode !== 9 || x[1] === 'upload')
          .map((x) => auditRow92(x, stamp))
          .join(''),
        mode === 9 || mode === 3 || !active(n),
      ) +
      fold(
        'links92',
        'Session details · ' + n.sessions.length,
        n.sessions
          .map(
            ([side, app, p, who, count, rx, tx, retry, ms]) =>
              '<article><b>' +
              esc(side + ' · ' + app + (count > 1 ? ' × ' + count : '')) +
              '</b>' +
              esc([p, who].filter(Boolean).join(' · ')) +
              '<br>' +
              esc((side === 'Mac' ? 'Mac' : 'NAS') + ' ↓ ' + fmt(rx) + '　↑ ' + fmt(tx)) +
              '<br><small>' +
              esc(
                [
                  ms != null ? 'RTT ' + ms + ' ms' : '',
                  retry != null ? 'Retransmit ' + fmt(retry) : '',
                  rx == null ? 'Rate unavailable' : '',
                ]
                  .filter(Boolean)
                  .join(' · '),
              ) +
              '</small></article>',
          )
          .join(''),
        true,
      ) +
      (!active(n)
        ? '<article>No observed session. This entry alone does not establish activity.</article>'
        : '') +
      '<button onclick="go(\'downloads\', \'integrity\')">Inspect integrity ↗</button>'
    : exact
      ? 'Address unavailable on this network. Clear the search to browse.'
      : selected90 && v
        ? 'Pinned address absent. Select another node.'
        : 'Select an address to inspect its sources.'
  $('detail90').scrollTop = same ? oldScroll : 0
}
function quality90() {
  if (tab !== 'overview' || compact || !s.quality90) return
  const rows = s.quality90.map(([name, method, state, t, expiry]) => {
    let old = t && s.ts - t > expiry,
      flag = old || ['Review', 'Conflict', 'Unavailable', 'Delayed'].includes(state)
    return (
      '<tr><td>' +
      esc(name) +
      '</td><td>' +
      esc(method) +
      '</td><td style="color:' +
      (flag ? 'var(--warm101)' : 'var(--sub101)') +
      '">' +
      esc(old ? 'Stale' : state) +
      '</td><td>' +
      esc(t ? new Date(t * 1000).toLocaleTimeString() : '—') +
      '</td></tr>'
    )
  })
  $('checks90').innerHTML = rows.join('')
}
function icon91(k) {
  const d = {
    printer: 'M6 8V3H18V8M6 17H2V8H22V17H18M6 14H18V21H6ZM17 11H19',
    wan: 'M2 12H22M12 2C5 7 5 17 12 22C19 17 19 7 12 2M22 12A10 10 0 1 0 2 12A10 10 0 1 0 22 12',
    router: 'M4 13V4M20 13V4M2 13H22V20H2ZM5 16.5H7M10 16.5H12M9 7Q12 4 15 7M11 10Q12 9 13 10',
    ports: 'M1 5H23V19H1ZM4 9H8V14H4ZM10 9H14V14H10ZM16 9H20V14H16Z',
    wire: 'M4 3H20V15H16V19H8V15H4ZM8 3V9M12 3V9M16 3V9M12 19V23',
    wifi: 'M1 7Q12 -2 23 7M4 11Q12 4 20 11M7 15Q12 10 17 15M11 19H13',
    log: 'M4 2H16L21 7V22H4ZM8 8H12M8 12H17M8 16H17',
  }[k]
  return (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" d="' +
    d +
    '"/></svg>'
  )
}
