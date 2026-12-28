const mapMedia = ['Wired', '2.4 GHz', '5 GHz']
function printerName13(service) {
  const model = service.title.match(/\bCW[ _-]?C(6[05]00)([AP])([UE])?\b/i)
  return model
    ? 'ColorWorks CW-C' + model[1] + model[2].toUpperCase() + (model[3] || '').toLowerCase()
    : service.title
}
function knownLink13(row) {
  const link = row.radio91?.medium
  return link && link !== 'Unknown'
}
function operatorWifi13(row) {
  return !!row.printer?.wireless && !knownLink13(row)
}
function wireless13(row) {
  return operatorWifi13(row) || !!row.radio91?.medium?.endsWith('GHz')
}
// A band view retains marked printers for context. Never count them in router totals.
function onBand13(row, medium) {
  return row.radio91?.medium === medium || operatorWifi13(row)
}
function linkLabel13(row) {
  return operatorWifi13(row)
    ? 'Wi-Fi · user confirmed · band unknown'
    : knownLink13(row)
      ? row.radio91.medium
      : 'Band unknown'
}
function selectPrinter13(row) {
  const mode = $('lens90').selectedIndex
  const keep =
    mode === 11 ||
    (mode === 5 && row.radio91?.medium === 'Wired') ||
    (mode === 10 && wireless13(row)) ||
    ([6, 7].includes(mode) && onBand13(row, mapMedia[mode - 5]))
  $('lens90').selectedIndex = keep ? mode : wireless13(row) ? 10 : 0
  $('find90').value = ''
  exact120 = null
  hub92 = edge92 = -1
  selected90 = row.ip
  page90 = 0
  draw90(true)
  $('detail90').scrollIntoView({ block: 'nearest' })
  $('detail90').focus({ preventScroll: true })
}
function printerStrip13(printers, title, view) {
  const strip = document.createElement('div')
  strip.className = 'printerStrip13'
  const caption = document.createElement('strong')
  caption.textContent = title
  strip.append(caption)
  for (const row of printers) {
    const button = document.createElement('button')
    button.type = 'button'
    button.dataset.address = row.ip
    button.onclick = () => selectPrinter13(row)
    const label = document.createElement('b')
    label.textContent = printerName13(row.printer)
    const note = document.createElement('small')
    const status = target90 ? 'Replay' : s.ts - view.ts > 30 ? 'Last known' : ''
    note.textContent = [row.ip, linkLabel13(row), status].filter(Boolean).join(' · ') + ' ↗'
    button.append(label, note)
    strip.append(button)
  }
  return strip
}
function showBandEvidence(view, medium) {
  const root = $('associationEvidence')
  const rows = view?.rows || []
  const router = view?.router
  const historical = !!target90
  const queues = historical ? [] : (s.inventory120?.rows || []).filter((row) => row.group === 'Printers')
  const printers = rows.filter((row) => row.printer)
  const selected = $('lens90').selectedIndex
  const unresolved = (router?.unresolved || []).filter((row) => !medium || row.medium === medium)
  const open = root.dataset.medium === (medium || '') ? root.querySelector('details')?.open : undefined
  root.dataset.medium = medium || ''
  const position = root.querySelector('ul')?.scrollTop || 0
  const focus = document.activeElement?.closest('#associationEvidence button')
  const focused = focus?.dataset.address
  const summaryFocus = document.activeElement === root.querySelector('summary')
  const fragment = document.createDocumentFragment()
  const make = (tag, label) => {
    const node = document.createElement(tag)
    if (label) node.textContent = label
    return node
  }
  const card = (list, title, detail, address) => {
    const entry = make('li')
    const label = make(address ? 'button' : 'b', title)
    if (address) {
      label.dataset.address = address
      label.onclick = () => selectPrinter13(printers.find((row) => row.ip === address))
    }
    entry.append(label, make('small', detail))
    list.append(entry)
  }
  if ([6, 7].includes(selected) && printers.some(operatorWifi13))
    fragment.append(
      make(
        'small',
        'User-confirmed Wi-Fi printers with unknown bands appear for context and are excluded from this band’s count.',
      ),
    )
  if (printers.length) fragment.append(printerStrip13(printers, 'Printers · all links', view))
  const gap =
    medium && Number.isInteger(router?.counts?.[selected - 5])
      ? router.counts[selected - 5] - rows.filter((row) => row.radio91?.medium === medium).length
      : 0
  if (unresolved.length || gap || router?.truncated) {
    const section = make('div')
    section.className = 'radioGap'
    const reason = unresolved.length
      ? 'Unmapped router records · ' + unresolved.length
      : 'Partial router coverage'
    const total = router?.counts?.[selected - 5]
    const summary =
      medium && Number.isInteger(total) && gap >= 0
        ? medium + ' · ' + total + ' reported · ' + (total - gap) + ' addressed · ' + gap + ' unresolved'
        : reason
    section.append(make('strong', summary))
    const notes = []
    if (gap < 0)
      notes.push(
        'More addresses than reported clients. Counts and association records can change between readings.',
      )
    if (gap > unresolved.length) notes.push('Some reported clients have no matching record in this snapshot.')
    if (router?.truncated) notes.push('The client inventory reached its reporting limit.')
    if (unresolved.length)
      notes.push('An address is needed to map a client. A shared vendor cannot identify the device.')
    section.append(make('div', notes.join(' ')))
    const list = make('ul')
    for (const row of unresolved) {
      card(
        list,
        row.name || row.vendor || 'Unnamed client',
        [row.medium, row.reason, row.name && row.vendor, Number.isFinite(row.signal) && row.signal + ' dBm']
          .filter(Boolean)
          .join(' · '),
      )
    }
    if (list.children.length) section.append(list)
    fragment.append(section)
  }
  if (printers.length || queues.length) {
    const box = make('details')
    const unknown = printers.filter((row) => !knownLink13(row) && !row.printer.wireless).length
    const title = [
      printers.length + (printers.length === 1 ? ' printer service address' : ' printer service addresses'),
      !historical && s.inventory120 && queues.length + ' Mac queues',
      unknown && unknown + ' without a confirmed link',
    ]
      .filter(Boolean)
      .join(' · ')
    const heading = make('summary', title)
    heading.onclick = (event) => event.stopPropagation()
    box.append(heading)
    box.open = open ?? !printers.length
    box.append(
      make(
        'div',
        'Across all links. Select a printer address to reveal it on the map. A configured queue alone cannot confirm a live device.',
      ),
    )
    const list = make('ul')
    for (const row of printers) {
      const p = row.printer
      card(
        list,
        p.title + ' · ' + row.ip,
        [
          linkLabel13(row),
          p.host,
          p.queue && 'Queue ' + p.queue,
          p.ts && new Date(p.ts * 1000).toLocaleTimeString(),
        ]
          .filter(Boolean)
          .join(' · '),
        row.ip,
      )
    }
    for (const q of queues) {
      if (!printers.some((row) => row.printer.queue === q.label))
        card(list, q.label, q.live ? 'Queue only · no matching service' : 'Queue record · delayed')
    }
    box.append(list)
    fragment.append(box)
  }
  root.replaceChildren(fragment)
  if (root.querySelector('ul')) root.querySelector('ul').scrollTop = position
  if (focused)
    Array.from(root.querySelectorAll('button'))
      .find(
        (btn) => btn.dataset.address === focused && !!btn.closest('details') === !!focus.closest('details'),
      )
      ?.focus({ preventScroll: true })
  if (summaryFocus) root.querySelector('summary')?.focus({ preventScroll: true })
}
