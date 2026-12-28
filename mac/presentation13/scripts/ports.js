;(() => {
  const root = document.createElement('div')
  root.id = 'service125'
  root.className = 'card'
  $('atlas90').after(root)
  root.innerHTML =
    '<header><div><h2>Ports &amp; services</h2><small>Process · socket · peer device</small></div><button id="toggle125">Show live map</button></header><div id="body125" hidden><div class="filter125"><input type="search" id="find125" aria-label="Search sockets" placeholder="App, PID, address, service or port"><select aria-label="Socket group" id="group125"><option value="">All sockets</option><option>LISTEN</option><option>ESTABLISHED</option><option>BOUND</option><option>TCP</option><option>UDP</option></select></div><output id="count125"></output><div id="focus125"></div><div id="list125"></div><div class="row"><button id="prev125">Previous</button><output id="page125"></output><button id="next125">Next</button></div></div><small id="help125">On demand · Current account on this Mac. Live map clears on close. Optional connection history retains endpoint metadata separately. Port names are hints. Thread ownership and remote process identity are unavailable.</small>'
  const button = $('toggle125'),
    body = $('body125'),
    find = $('find125'),
    group = $('group125')
  let page = 0,
    selected = '',
    next = 0,
    key = '',
    on = false
  const peerButton = $('sshPeers113'), peerResult = $('sshPeersBody113')
  let started = 0
  function routes121(v, socket) {
    if (!Array.isArray(v.sshForwards) || v.error) return ''
    const links = v.sshForwards.filter(x=>x && [x.client,x.session,x.ssh,x.port].every(n=>Number.isSafeInteger(n)&&n>0)
      && x.port<=65535 && (x.lima==null || Number.isSafeInteger(x.lima)&&x.lima>0)
      && (!socket || (x.client===socket.pid && x.port===socket.remote) ||
        (x.ssh===socket.pid && x.port===socket.port)))
    return (links.length && v.partial ? 'Partial coverage · observed links only · ' : '') + links.slice(0,4).map(x=>'SSH session ' + x.session + ' → PID ' + x.client +
      ' → local SSH ' + x.ssh + ' on TCP ' + x.port +
      (x.lima ? ' · connected to Lima ' + x.lima : '') + ' · guest workload unconfirmed').join(' / ')
  }
  function peerText(value) {
    if (peerResult.textContent !== value) peerResult.textContent = value
  }
  window.endPeers113 = () => { if (started) closeSockets125() }
  window.refreshPeers113 = () => {
    const valid = s && !s.portable && !compact && tab === 'overview' && resource61 === 0 &&
      !$('resource61').hidden && $('query61').value.toLowerCase() === 'source:ssh' && !document.hidden
    $('peerArea113').hidden = !valid
    if (!started) return
    const now = Date.now(), left = Math.ceil((started + 45000 - now)/1000)
    if (!valid || !current85() || !hasOrigins112(s) || left <= 0 || now < started) return closeSockets125()
    peerButton.textContent = 'Stop & clear · ' + left + 's'
    const v = s.sockets125
    if (!v || !Number.isFinite(v.ts) || v.ts * 1000 <= started || now/1000 - v.ts > 15 || v.ts > now/1000 + 2)
      return peerText('Waiting for a fresh account reading…')
    if (v.partial || v.error) {
      const paths = routes121(v)
      return peerText('Incomplete socket data · peers unconfirmed' + (paths ? ' · ' + paths : ''))
    }
    const hosts = new Map()
    for (const row of s.jobs) {
      const item = lineageRow112(row, s)
      const host = item && v.sshPeers?.[item.session]
      if (!host || !(row[4] > 0)) continue
      const group = hosts.get(host) || {count:0, cpu:0, sessions:new Set()}
      group.sessions.add(item.session)
      group.count++
      group.cpu += row[4]
      hosts.set(host, group)
    }
    const paths = routes121(v)
    const summary = [...hosts].sort((a,b) => b[1].cpu-a[1].cpu).map(([host,g]) =>
      host + ' · ' + g.count + ' active · ' + num(g.cpu/100,2,' cores') + ' · #' + [...g.sessions].sort((a,b)=>a-b).join(', #')).join('  /  ') || 'No peer confirmed for active jobs'
    peerText(paths ? summary + ' · ' + paths : summary)
  }
  peerButton.onclick = () => {
    if (started) return closeSockets125()
    refreshPeers113()
    if ($('peerArea113').hidden || !current85() || !hasOrigins112(s)) return peerText('Fresh process data required')
    started = Date.now()
    on = true
    next = started + 5000
    send('sockets125', 'on')
    refreshPeers113()
  }
  const id = (r) => JSON.stringify([r.pid, r.birth, r.fd, r.proto, r.local, r.port, r.peer, r.remote])
  const endpoint = (addr, n) => esc((addr.includes(':') ? '[' + addr + ']' : addr) + ':' + n)
  const icon = (d) => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>'
  const wire = icon('M2 12h20M4 9v6m16-6v6')
  const chip = icon('M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3')
  const port = icon('M3 5h18v12h-5v3H8v-3H3zM7 9v3m3-3v3m4-3v3m3-3v3')
  const device = icon('M3 4h18v13H3zM9 17v3m6-3v3M6 20h12')
  function clear() {
    key = ''
    selected = ''
    page = 0
    for (const name of ['count125', 'focus125', 'list125', 'page125']) $(name).replaceChildren()
  }
  window.closeSockets125 = () => {
    if (!routing119 && route119?.owner === 'service125') closeTrace119()
    if (on) send('sockets125', 'off')
    on = false
    started = 0
    peerText('')
    peerButton.textContent = 'Show SSH peers · 45s'
    body.hidden = true
    find.value = group.value = ''
    button.textContent = 'Show live map'
    clear()
    if (s) delete s.sockets125
  }
  function paint125() {
    if (started) return refreshPeers113()
    if (!s) return
    const blocked = s.portable || compact || tab !== 'network' || target90 || document.hidden
    button.disabled = !!blocked
    if (blocked) {
      if (on) closeSockets125()
      button.textContent = s.portable ? 'Mac app required' : target90 ? 'Live view only' : 'Show live map'
      return
    }
    if (!on) {
      button.textContent = 'Show live map'
      return
    }
    const now = Date.now(),
      v = s.sockets125
    if (!current85() || !v || v.error || now / 1000 - v.ts > 15 || now / 1000 < v.ts - 2) {
      clear()
      $('count125').textContent = v?.error
        ? 'Collection unavailable · retrying'
        : !current85()
          ? 'Waiting for fresh telemetry'
          : 'Waiting for a current socket sample'
      return
    }
    const q = find.value.trim().toLowerCase(),
      rows = v.rows.filter(
        (r) =>
          (!group.value || [r.proto, r.state].includes(group.value)) &&
          [r.name, r.pid, r.local, r.port, r.peer, r.remote, r.service].join(' ').toLowerCase().includes(q),
      )
    const live = s.network90?.live
    const pages = Math.max(1, Math.ceil(rows.length / 10))
    page = Math.min(page, pages - 1)
    const visible = rows.slice(page * 10, page * 10 + 10)
    $('count125').textContent =
      rows.length +
      ' / ' +
      v.rows.length +
      ' visible sockets · ' +
      new Date(v.ts * 1000).toLocaleTimeString() +
      (v.partial ? ' · Partial · ' + v.omitted + ' omitted' : ' · Current account')
    const sig = JSON.stringify([v.ts, q, group.value, page, selected, visible, live?.ts, v.partial, v.sshForwards])
    if (sig === key) return
    key = sig
    const r = selected ? rows.find((x) => id(x) === selected) : visible[0]
    const match =
      r?.peer && live && s.ts >= live.ts && s.ts - live.ts <= 18 && live.rows?.find((x) => x.ip === r.peer)
    const peer = r?.peer ? endpoint(r.peer, r.remote) : 'No peer'
    const preserve = $('inspectSocket119') && document.activeElement === $('inspectSocket119') &&
      r && $('inspectSocket119').dataset.token === id(r)
    $('focus125').innerHTML = r
      ? '<div class="route125"><div>' +
        chip +
        '<b>' +
        esc(r.name) +
        '</b><small>PID ' +
        r.pid +
        ' · FD ' +
        r.fd +
        '</small></div>' +
        wire +
        '<div>' +
        port +
        '<b>' +
        r.proto +
        ' · ' +
        r.port +
        '</b><small>' +
        esc(r.local) +
        ' · ' +
        esc(r.state) +
        '</small></div>' +
        wire +
        '<div>' +
        device +
        '<b>' +
        peer +
        '</b><small>' +
        esc(r.service ? 'Port hint · ' + r.service : 'Service unconfirmed') +
        '</small>' +
        (match ? '<button id="peer125">Locate address ↗</button>' : '') +
        (r.peer ? '<button id="inspectSocket119">Inspect connection ↗</button>' : '') +
        '</div></div>'
      : selected
        ? '<p>Selected socket closed or no longer visible. Select another row.</p>'
        : ''
    const loopback = addr=>addr==='::1' || /^127(?:\.\d{1,3}){3}$/.test(addr)
    const path = r && r.proto==='TCP' && r.state==='ESTABLISHED' &&
      loopback(r.local) && loopback(r.peer) && routes121(v,r)
    if (path) {
      const note = document.createElement('p')
      note.textContent = "Process context · reciprocal local connections for this PID and port · " + path
      $('focus125').append(note)
    }
    if (match) $('peer125').onclick = () => select93(r.peer)
    if (r?.peer) {
      const inspect = $('inspectSocket119')
      inspect.dataset.token = id(r)
      inspect.onclick = () => {
        const now = s.sockets125
        if (on && !target90 && !now?.error && recent119(now || {}) && Date.now()/1000-now.ts <= 15 &&
          now.rows?.some(row => id(row) === id(r))) socket119(r,now.ts,id(r))
        else paint125()
      }
      if (preserve) inspect.focus({preventScroll:true})
    }
    const list = $('list125'),
      active = list.contains(document.activeElement) ? document.activeElement.dataset.token : null
    list.replaceChildren()
    for (const x of visible) {
      const b = document.createElement('button')
      b.className = 'conn125'
      b.dataset.token = id(x)
      b.setAttribute('aria-pressed', String(x === r))
      b.innerHTML =
        '<b>' +
        esc(x.name) +
        '<small>PID ' +
        x.pid +
        '</small></b><span>' +
        x.proto +
        ' · ' +
        x.port +
        '<small>' +
        esc(x.local) +
        '</small></span><span>' +
        (x.peer ? endpoint(x.peer, x.remote) : 'No peer') +
        '<small>' +
        esc(x.service ? 'Hint · ' + x.service : '—') +
        '</small></span><strong>' +
        esc(x.state) +
        '</strong>'
      b.onclick = () => {
        selected = id(x)
        paint125()
      }
      list.append(b)
      if (active === id(x)) b.focus({ preventScroll: true })
    }
    $('page125').textContent = page + 1 + ' / ' + pages
    $('prev125').disabled = !page
    $('next125').disabled = page + 1 >= pages
  }
  button.onclick = () => {
    if (on) return closeSockets125()
    on = true
    body.hidden = false
    button.textContent = 'Stop & clear'
    next = Date.now() + 5000
    send('sockets125', 'on')
    paint125()
  }
  find.oninput = group.onchange = () => {
    page = 0
    selected = ''
    paint125()
  }
  for (const [k, n] of [
    ['prev125', -1],
    ['next125', 1],
  ])
    $(k).onclick = () => {
      page = Math.max(0, page + n)
      selected = ''
      paint125()
    }
  window.renderSockets125 = paint125
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) closeSockets125()
  })
  setInterval(() => {
    if (!on) return
    if (started) refreshPeers113()
    else paint125()
    if (on && Date.now() >= next) {
      next = Date.now() + 5000
      send('sockets125', 'on')
    }
  }, 1000)
})()
