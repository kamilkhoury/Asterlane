// Evidence describes a feature's last observation, never an inferred OS grant.
// Mount once so open sections, keyboard focus and scroll survive each sample.
function permissions121(s) {
  const root = document.getElementById('permissions121')
  if (!root || !s) return
  const portable = !!s.portable
  const now = Date.now() / 1000
  const recent = (t, n) => Number.isFinite(t) && t > 0 && now - t >= -3 && now - t <= n
  const fresh = recent(s.ts, 17)
  const radio = s.radio10,
    files = s.downloads85,
    hub = s.devices96,
    board = s.board121
  const hasFiles = recent(files?.ts, 20)
  const hasNetwork = recent(hub?.ads?.at, 150) && !hub.ads.error && hub.ads.services?.length > 0
  const bridge =
    board?.mode === 'off'
      ? 'Off'
      : board?.mode === 'read'
        ? 'Read only'
        : board?.mode === 'guard'
          ? 'Read and request holds'
          : 'Unknown'
  const server =
    board?.status === 'Qwen 35B enabled · local server listening'
      ? 'Local server listening'
      : board?.status === 'Qwen 35B enabled · local server unavailable'
        ? 'Local server unavailable'
        : board?.status === 'Local advice unavailable · check configuration'
          ? 'Check configuration'
          : board?.status === 'Local advice off'
            ? 'Local advice off'
            : 'Server unverified'
  const rows = [
    [
      'files',
      'Files and Folders',
      !hasFiles
        ? 'No recent folder check'
        : files.flags?.includes('Downloads folder unavailable')
          ? 'Downloads unavailable'
          : files.browser?.length
            ? 'Download activity observed'
            : 'No active downloads observed',
      'For copies, choose just the files and destination you need. If Downloads is unavailable, check Asterlane under Files and Folders, then retry. An empty list can also mean nothing is downloading.',
      'downloads',
      'Downloads',
    ],
    [
      'network',
      'Local Network',
      hasNetwork
        ? 'Service announcements observed'
        : hub?.online === true && recent(hub.ts, 45)
          ? 'Hub response observed'
          : 'No recent service evidence',
      'For nearby devices, join the same trusted network. Open Sensors & IoT and allow local network access if prompted. Discovery can take two minutes. A device listing does not authorize control.',
      'iot',
      'Sensors & IoT',
    ],
    [
      'bluetooth',
      'Bluetooth',
      radio?.state === 'Bluetooth permission denied'
        ? 'Access denied at last scan'
        : radio?.state === 'Listening'
          ? 'Scanning'
          : radio?.state === 'Bluetooth unavailable'
            ? 'Unavailable at last check'
            : radio?.state === 'Scan complete'
              ? 'Last scan completed'
              : 'No scan confirmed',
      'For nearby accessories, turn on Bluetooth. Open Radio and choose Scan Bluetooth LE. Allow access if prompted, then wait 12 seconds. Scanning does not pair devices.',
      'radio',
      'Radio',
    ],
    [
      'hub',
      'Home Assistant',
      hub?.online === true && recent(hub.ts, 45)
        ? 'Hub responded'
        : hub?.online === false
          ? 'Connection unavailable'
          : hub?.host
            ? 'Awaiting a fresh response'
            : 'No session observed',
      'Optional. In Sensors & IoT, choose Home Assistant. Use a trusted local HTTPS address and a dedicated non-admin token in the connection dialog. Disconnect to end this session. Revoke the token at the hub to remove future access.',
      'iot',
      'Sensors & IoT',
    ],
    [
      'schedule',
      'Background scheduling',
      s.control?.errors?.length
        ? 'Priority check failed'
        : s.control?.enabled === true
          ? 'Automatic mode selected'
          : s.control?.enabled === false
            ? 'Observe only'
            : 'Unknown',
      'Review the scheduling mode and protect important work in Priorities. Choose Turn off &amp; restore to end automatic priority changes. An automatic setting alone does not confirm that priorities changed.',
      'priorities',
      'Priorities',
    ],
    [
      'bridge',
      'Local AI bridge',
      bridge,
      'Use the bridge controls above. Off stops publishing local snapshots. Read only shares resource readings and incident summaries with programs running under your account. Guard also allows one 60-second hold request per eligible critical incident for new coordinated background jobs. A request still needs validation.',
    ],
    [
      'advice',
      'Automatic AI advice',
      board?.direct === true ? 'Enabled · ' + server : board?.direct === false ? 'Off' : 'Unknown',
      'This switch is separate from the bridge. Enable it above only if you trust the local model server. Check that the server is listening. A request can load the model into memory. The model receives the incident category, severity and state. Check its suggestion before acting. Turn automatic advice off separately to stop new requests.',
    ],
  ]
  if (root.dataset.checklist !== String(portable)) {
    root.dataset.checklist = String(portable)
    root.innerHTML =
      '<h2>Permissions checklist</h2><p>' +
      (portable
        ? 'The portable viewer is read only. Use the Mac app for setup.'
        : 'Enable only the features you use. These readings show recent activity. Your current OS grants are unknown here. Check macOS grants in System Settings → Privacy &amp; Security. If Asterlane is missing, try the feature first.') +
      '</p><p data-fresh121 role="status"></p>' +
      rows
        .map(([id, label, , instructions, page, link]) => {
          const settings = ['files', 'network', 'bluetooth'].includes(id)
          return (
            '<details><summary onclick="event.stopPropagation()"><b>' +
            label +
            '</b> · <span data-evidence121="' +
            id +
            '"></span></summary><p>' +
            instructions +
            '</p>' +
            (portable
              ? ''
              : '<div class="row">' +
                (settings
                  ? '<button type="button" data-setting121="' +
                    id +
                    '">Open ' +
                    label +
                    ' settings ↗</button>'
                  : '') +
                (page
                  ? '<button type="button" data-page121="' + page + '">Open ' + link + ' ↗</button>'
                  : '') +
                '</div>') +
            '</details>'
          )
        })
        .join('')
    for (const button of root.querySelectorAll('[data-setting121]')) {
      const key = button.dataset.setting121
      if (['files', 'network', 'bluetooth'].includes(key)) button.onclick = () => send('permission121', key)
    }
    for (const button of root.querySelectorAll('[data-page121]')) {
      const page = button.dataset.page121
      if (['downloads', 'iot', 'radio', 'priorities'].includes(page)) button.onclick = () => go(page)
    }
  }
  const update = (element, value) => {
    if (element.textContent !== value) element.textContent = value
  }
  update(
    root.querySelector('[data-fresh121]'),
    fresh ? '' : 'Readings are stale. Recheck after monitoring resumes.',
  )
  for (const [id, , status] of rows) {
    update(
      root.querySelector('[data-evidence121="' + id + '"]'),
      portable ? 'Mac app required' : fresh ? status : 'Unknown',
    )
  }
}
