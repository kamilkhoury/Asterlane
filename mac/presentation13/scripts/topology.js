const scopeMap120 = (v) => JSON.stringify([v?.network, v?.gateway, v?.route])
let exact120 = null
let page90 = 0,
  selected90 = '',
  key90 = '',
  target90 = 0,
  display90 = [],
  drag90 = false
function jump90(t) {
  target90 = Math.max(0, Math.floor(t))
  send('network90', target90)
  page90 = 0
  draw90(true)
}
$('time90').oninput = (e) => {
  drag90 = true
  $('clock90').textContent = new Date(+e.target.value * 1000).toLocaleString()
}
$('time90').onchange = (e) => {
  drag90 = false
  jump90(e.target.value)
}
$('now90').onclick = () => jump90(0)
$('back90').onclick = () => jump90((target90 || s.ts) - 60)
$('forward90').onclick = () => jump90(target90 + 60 >= s.ts ? 0 : target90 + 60)
$('prev90').onclick = () => {
  page90--
  selected90 = ''
  draw90(true)
}
$('next90').onclick = () => {
  page90++
  selected90 = ''
  draw90(true)
}
for (const id of ['find90', 'lens90'])
  $(id).oninput = () => {
    exact120 = null
    page90 = 0
    selected90 = ''
    draw90(true)
  }
