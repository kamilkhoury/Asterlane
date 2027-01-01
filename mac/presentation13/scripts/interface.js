// Shortcuts use the existing inspector controls. They never invoke a worker.
const viewSections = {
  overview: ['sensors:Activity', 'memory:Memory', 'leaders:Workloads', 'space:Storage', 'insights:Findings'],
  map: ['mapInputs:Trace', 'mapBoard:Relationships', 'mapFacts:Evidence', 'actionHistory:Decisions'],
  signals: ['response121:Incidents', 'stats121:Statistics', 'permissions121:Access', 'thresholds:Limits', 'alarmControls:Delivery'],
  assistance: ['health122:Readiness', 'agent122:Agent access', 'usage122:Usage', 'recent122:Decisions'],
  history: ['historyTrace:Timeline', 'archive:Records', 'events:Events'],
  jobs: ['mix84:Top groups', 'list:Workloads', 'inspect:Selection'],
  inference: ['decode84:Performance', 'inferenceStats:Clients', 'routing:Routing', 'inferenceBody:Runtime'],
  downloads: ['ledger14:Records', 'mirror85:Models', 'browser85:Browser', 'bandwidth107:Bandwidth', 'watch86:Coverage', 'desk105:Decisions', 'receipt85:Manual checks', 'live131:Connections'],
  queue: ['queue84:Stages', 'queueBody:Work', 'policy:Pacing'],
  priorities: ['decision:Active policy', 'ranked:Candidates', 'changes:Changes'],
  ram: ['ramBalance:Capacity', 'ramHistory:Timeline', 'ramLoad:Processes', 'ramBatches:Waves'],
  system: ['chip120:Compute', 'groups120:Inventory', 'machine80:Hardware map', 'equipment:Components', 'energy:Power'],
  storage: ['volumes:Capacity', 'storageSMB138:SMB', 'detail95:Selection', 'traffic:Activity', 'auditDisk:Space accounting'],
  network: ['grid90:Map', 'sourceCoverage111:Coverage', 'networkSMB138:SMB', 'trail92:Trends', 'service125:Services', 'links82:Ports', 'devices51:Inventory', 'netBody:Interfaces'],
  iot: ['fieldMap10:Controllers', 'discovery10:Discovery', 'room96:Channels', 'help96:Setup'],
  radio: ['sourcesRF:Receivers', 'readoutRF:Spectrum', 'btRF:Bluetooth'],
  continuity: ['guardian:Protection', 'budgets:Headroom', 'admit:Admission', 'protection:Rules', 'timeline:Decisions'],
}
function inspectSection(id) {
  const target = $(id)
  if (!target || !$(tab).contains(target)) return
  if (tab === 'downloads' && target.closest('#transfers123,#integrity123')) {
    const integrity = $('integrity123').contains(target)
    if (integrity === $('integrity123').hidden) selectWorkspace123(integrity)
  }
  for (let p = target; p && p !== $(tab); p = p.parentElement) {
    if (p.tagName === 'DETAILS') p.open = true
  }
  if (!target.hasAttribute('tabindex') && target.tabIndex < 0) target.tabIndex = -1
  target.focus({ preventScroll: true })
  // A wrapped header can be taller than the standard disclosure inset.
  target.style.scrollMarginTop = Math.ceil($('head').getBoundingClientRect().bottom + 24) + 'px'
  target.scrollIntoView({ block: 'start' })
}

function setDensity(dense) {
  document.documentElement.classList.toggle('dense', dense)
  document.querySelectorAll('.densitySwitch').forEach(button => {
    button.setAttribute('aria-pressed', String(dense))
    button.title = dense ? 'Restore standard spacing' : 'Reduce row spacing'
  })
  try { localStorage.setItem('denseRows', dense ? '1' : '0') } catch {}
}

const sectionBars = new Map()
function buildSectionBar(root) {
  const heading = root.querySelector('h1')
  if (!heading) return
  const bar = document.createElement('div')
  bar.className = 'sectionLinks'
  bar.setAttribute('role', 'group')
  bar.setAttribute('aria-label', 'Inspect ' + heading.textContent)
  const entries = viewSections[root.id].map(item => {
    const [id, name] = item.split(':')
    const link = document.createElement('button')
    link.textContent = name
    link.setAttribute('aria-controls', id)
    link.type = 'button'
    link.onclick = () => inspectSection(id)
    bar.append(link)
    return {id, link}
  })
  const density = document.createElement('button')
  density.className = 'densitySwitch'
  density.innerHTML = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16"><path d="M1 3h14M1 8h14M1 13h14" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>Dense'
  density.onclick = () => setDensity(!document.documentElement.classList.contains('dense'))
  bar.append(density)
  const symbol = document.createElement('span')
  symbol.className = 'headingSymbol'
  symbol.innerHTML = icon(root.id)
  heading.prepend(symbol)
  const host = heading.parentElement === root ? heading : heading.parentElement
  if (root.id === 'downloads') {
    const links = document.createElement('details')
    links.id = 'transferNavigation'
    links.innerHTML = '<summary>Jump to</summary>'
    links.append(bar)
    host.append(links)
  } else host.after(bar)
  sectionBars.set(root.id, entries)
}
function refreshInterface() {
  if (compact || !s) return
  if (tab === 'overview') balance109()
  if (tab === 'history') alignHistory109()
  for (const {id, link} of sectionBars.get(tab) || []) {
    const block = $(id)
    const visible = block && !block.closest('[hidden]') &&
      (block.childElementCount || block.textContent.trim() || block.matches('input,button,select,canvas'))
    if (link.hidden === !!visible) link.hidden = !visible
  }
}
for (const key of Object.keys(viewSections)) buildSectionBar($(key))
try { setDensity(localStorage.getItem('denseRows') === '1') } catch { setDensity(false) }
// Keep the incident list and selected map in reach even with long diagnostic histories.
$('limits84').before($('response121'))
// Keep the first actionable evidence ahead of general guidance and tuning.
$('queueBody').after($('pacingPlan'))
$('mix84').before($('sample109'))
$('barinference').after($('decode84'))

// Keep source, time and map actions together. Historical charts follow the map.
const trends = document.createElement('div')
trends.className = 'routeTrends'
trends.innerHTML = '<h2>Link history</h2>'
$('note90').after(trends)
trends.append($('scope92').parentElement, $('trail92'), $('expand92'), $('access91'), $('explain91'))
trends.querySelector('h2').after($('duplex84'), $('barnetwork'))
// Show address evidence and its scope beside the map, before the longer trend history.
trends.before($('associationEvidence'))
