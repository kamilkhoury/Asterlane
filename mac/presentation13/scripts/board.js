// Paths describe functional groups, not a claim about traces on a circuit board.
const boardMap = (() => {
  let selected = 'board'
  const icons = {
    cpu:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
    gpu:'M2 5h19v12H2zM5 17v3h7m4-3v3M9 11a3 3 0 1 0-6 0 3 3 0 1 0 6 0m10 0a3 3 0 1 0-6 0 3 3 0 1 0 6 0',
    ram:'M2 6h20v11H2zM5 10v3m5-3v3m4-3v3m5-3v3M6 17v3m4-3v3m4-3v3m4-3v3',
    media:'M3 5h18v14H3zM10 9l5 3-5 3zM6 5v14m12-14v14',
    power:'M6 2v5m9-5v5M3 7h15v3a7.5 7.5 0 0 1-15 0zM10 18v4m12-12-3 4h3l-3 5',
    cooling:'M12 9a3 3 0 1 0 0 6 3 3 0 1 0 0-6M9 11Q1 6 10 2q4 0 2 6m3 3q6-7 7 2 0 4-6 0m-4 3q-1 9-8 3-2-4 5-5',
    disk:'M3 14l3-9h12l3 9v5H3zM3 14h18m-5 3h2M8 8h8',
    network:'M3 3h7v6H3zM14 15h7v6h-7zM7 9v9h7m-1-12h5v6',
  }
  const name = {board:'Logic board',cpu:'Processor',gpu:'Graphics',ram:'Memory',media:'Media & neural',
    power:'Power',cooling:'Cooling',disk:'Storage',network:'Network'}
  const finite = Number.isFinite
  const icon = key => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + icons[key] + '"/></svg>'
  const count = (v, unit) => Number.isInteger(v) && v > 0 ? v + ' ' + unit : 'Unreported'
  const labels = {ane:'Neural Engine',videoDecode:'Decoder',videoEncode:'Encoder',proRes:'ProRes',
    jpeg:'JPEG',secureEnclave:'Secure Enclave',nvme:'NVMe',thunderbolt:'Thunderbolt',
    usb:'USB',bluetooth:'Bluetooth',camera:'Camera',battery:'Battery'}
  function inspect(key) {
    if (!Object.hasOwn(name,key)) return
    selected = key
    draw80()
    const parent = $(tab === 'system' ? 'machine80' : 'body80')
    const target = parent.querySelector('.hm-inspector')
    if (target && target.getBoundingClientRect().bottom > innerHeight)
      target.scrollIntoView({block:'nearest'})
  }
  function open() {
    view80 = 0
    go('system')
    const region = $('machine80')
    region.style.scrollMarginTop = Math.ceil($('head').getBoundingClientRect().bottom+12)+'px'
    region.scrollIntoView({block:'start'})
    region.querySelector('.hm-node[aria-pressed=true]')?.focus({preventScroll:true})
  }
  function detail(index) {
    go('overview')
    open61(index)
    $('query61').focus({preventScroll:true})
  }
  // Diagrammatic component key, independent of inventory and package topology.
  function packageFace() {
    const pads = Array.from({length:13},(_,i)=>'M'+(28+i*8)+' 9v9').join('')
    const contacts = [0,90,180,270].map(a=>'<path transform="rotate('+a+' 76 76)" d="'+pads+'"/>').join('')
    const blocks = [
      ['cpu',30,30,50,45],['gpu',30,81,50,41],['ram',86,30,36,58],['media',86,94,36,28]
    ].map(([key,x,y,w,h])=>'<g class="hm-block" data-lit="'+(selected===key || selected==='board')+'">'+
      '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="4"/>'+
      '<path transform="translate('+(x+w/2-10)+' '+(y+h/2-10)+') scale(.83)" d="'+icons[key]+'"/></g>').join('')
    return '<svg class="hm-package" viewBox="0 0 152 152" aria-hidden="true">'+contacts+
      '<rect x="18" y="18" width="116" height="116" rx="11"/><circle cx="25" cy="25" r="1.5"/>'+blocks+'</svg>'
  }
  function dial(amount,cue) {
    const length = 30*Math.PI
    return '<svg class="hm-dial" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="15"/>'+
      '<circle cx="20" cy="20" r="15" transform="rotate(-90 20 20)" style="stroke:'+esc(cue.tone)+
      '" stroke-dasharray="'+(length*amount/100)+' '+length+'"/></svg>'
  }
  function render() {
    const f = s.fabric || {}, live = current85() && !s.frozen
    const validBoard = live && thermal142.fresh(f.scan,135) && !!f.board?.board
    const b = validBoard ? f.board : {}, platform = b.platform || {}, dev = platform.devices || {}
    const apple = b.sockets === 'SoC' && /Apple M/i.test(s.hw?.model || s.chip || '')
    const cards = live && thermal142.fresh(f.stamp,20) && Array.isArray(f.cards) ? f.cards : []
    const gpu = cards.length === 1 ? cards[0] : null
    const temp = k => live ? thermal142.current(k) : null
    const fans = [0,1,2,3].map(i=>temp('fan'+i)).filter(finite)
    const thermal = key => finite(temp(key)) ? deg81(temp(key)) : 'No sensor'
    const drivers = keys => keys.filter(k=>dev[k]===true).map(k=>labels[k])
    const media = drivers(['ane','videoDecode','videoEncode','proRes','jpeg'])
    const supply = power143.read()
    const ready = live && !supply.status
    const title = s.hw?.model || s.chip || b.processor || 'Host'
    const coreGroups = Array.isArray(platform.levels) ? platform.levels.slice(0,8) : []
    const cores = coreGroups.map(l=>l.physical+' '+(l.name || 'cores')).join(' · ')
    const gpuW = finite(gpu?.power) && gpu.power>=0 && thermal142.fresh(gpu.metricTimes?.power ?? f.stamp,20)
    const active = live && thermal142.fresh(s.gpuAt ?? s.ts,20)
    const utilization = value => live && finite(value) && value>=0 && value<=100
    const used = live && finite(s.continuity?.used) && s.continuity.used>=0 ? s.continuity.used : null
    const percent = (n,d) => finite(n) && finite(d) && d>0 && n>=0 && n<=d ? 100*n/d : null
    const speed = v => live && finite(v) && v>=0 ? rate(v) : 'Unknown'
    const estimate = live ? powerPaths.device('gpu') : null
    const gpuLabel = gpu?.coreConflict ? 'Core counts differ' : gpu ? count(gpu.cores,'GPU cores') : count(cards.length,'GPUs')
    const parts = {
      board:[title, [b.board,platform.target].filter(Boolean).join(' · ') || 'Model pending',
        'Hosts the processor, memory paths and device controllers. The platform target identifies a design family. It is not a board serial number.',
        [['PCIe entries',Array.isArray(b.pci) ? b.pci.length : 'Unreported'],['Board peak',thermal('board')],['Interfaces',drivers(['usb','thunderbolt','bluetooth']).join(' · ') || 'Unreported']],2],
      cpu:[utilization(s.cpu) ? pc(s.cpu) : 'Unknown',count(platform.physicalCores || s.cores,'cores')+' · '+thermal('cpu'),
        'Runs application threads and coordinates work sent to other engines. Utilization is for the host. Temperatures are sensor group peaks.',
        [['Core classes',cores || 'Unreported'],['Logical CPUs',platform.logicalCores || s.cores],['Cache line',count(platform.cacheLine,'bytes')]],null,0,'cpu',live ? s.cpu : null],
      gpu:[active && utilization(s.gpu) ? pc(s.gpu) : 'Unknown',gpuLabel+' · '+thermal('gpu')+(estimate && apple && !gpuW && cards.length<=1 ? ' · '+estimate : ''),
        'Renders the display and runs supported parallel compute. Activity is aggregate. Open Graphics to inspect individual devices.',
        [['Accelerator',gpu?.name || gpuLabel],['Device draw',gpuW ? w(gpu.power) : apple && cards.length<=1 && estimate ? estimate+' · estimated' : 'No device watts'],['Sensors',thermal('gpu')]],1,1,'gpu',active ? s.gpu : null],
      ram:[finite(used) ? gb(used) : 'Unknown',gb(s.ram)+(apple ? ' unified' : ' installed'),
        apple ? 'CPU and GPU share this physical pool. Graphics allocations are not extra RAM.' : 'Stores active code and data. Capacity and memory pressure are different signals.',
        [['In use',gb(used)],['Installed',gb(s.ram)],['OS pressure',live ? s.pressure : null]],3,5,'memory',percent(used,s.ram)],
      media:[media.length ? media.length+' drivers' : 'Unreported',dev.ane ? 'Neural Engine present' : 'Media services',
        'Engine drivers expose specialized work such as video codecs and inference. Registration does not establish utilization or current power.',
        [['Registered drivers',media.join(' · ') || 'Unreported'],['Camera driver',dev.camera ? 'Registered' : 'Unreported'],['Security processor',dev.secureEnclave ? 'Registered' : 'Unreported']]],
      power:[ready ? supply.load : 'Unknown',ready ? [powerPaths.current()?.name,'Flow '+supply.signed].filter(Boolean).join(' · ') : supply.age,
        'Demand covers the whole computer. Input is measured at the host. Negative flow draws from the battery. Individual device watts require separate counters.',
        [['Adapter input',ready ? supply.input : null],['System demand',ready ? supply.load : null],['Battery flow',ready ? supply.signed : null]],null,3],
      cooling:[fans.length ? Math.max(...fans)+' rpm' : thermal('board'),fans.length ? 'Fastest reported fan' : 'Board peak',
        'Fans move heat out of the chassis. Their speed can lag changes in workload. A stopped fan is distinct from a missing sensor.',
        [['Fan speeds',fans.length ? fans.join(' / ')+' rpm' : null],['Processor',thermal('cpu')],['Graphics',thermal('gpu')]],6],
      disk:[speed(s.read),'Read · '+speed(s.write)+' write',
        'Storage holds files, application data and swap. Rates are host disk totals. They do not establish which individual drive was busy.',
        [['Controller',dev.nvme ? 'NVMe driver' : 'Unreported'],['Reads',speed(s.read)],['Writes',speed(s.write)]],3,2],
      network:[speed(s.physicalRx),'In · '+speed(s.physicalTx)+' out',
        'Network controllers exchange data over active interfaces. The displayed rates are aggregate host traffic, including local transfers.',
        [['Received',speed(s.physicalRx)],['Sent',speed(s.physicalTx)],['Direction','Host perspective']],7,4],
    }
    const node = key => {
      const [value, note] = parts[key]
      const metric = parts[key][6], amount = parts[key][7]
      const meter = finite(amount) && amount>=0 && amount<=100
      const cue = meter ? signal115(metric,amount) : null
      const face = key === 'board' ? packageFace() : ''
      const dialValue = meter ? (key==='ram' ? 'Memory in use · ' : 'Activity · ') + pc(amount) + ' · ' + cue.label : ''
      return '<button type="button" class="hm-node hm-'+key+'" data-key="'+key+'" aria-pressed="'+(key===selected)+
        '" onclick="boardMap.inspect(\''+key+'\')">' + face + '<span>'+(face?'':icon(key))+name[key]+'</span><strong'+(key==='power' && ready ? power143.attrs(supply,'load') : '')+'>'+
        esc(value)+'</strong><small>'+esc(note)+'</small>'+(meter ?
          '<span class="hm-reading" title="'+esc(dialValue)+'">'+dial(amount,cue)+'<span>'+esc(dialValue)+'</span></span>' : '')+'</button>'
    }
    const [,,why,stats,tabIndex,resource] = parts[selected]
    const cache = selected==='cpu' ? coreGroups.map(l=>'<li>'+esc(l.name || 'CPU')+' · L1 instruction '+esc(count(l.l1i/1024,'KiB'))+
      ' · L1 data '+esc(count(l.l1d/1024,'KiB'))+' · L2 '+esc(count(l.l2/1048576,'MiB'))+' per '+esc(count(l.coresPerL2,'cores'))+'</li>').join('') : ''
    const detail = stats.map(([k,v],i)=>'<div><dt>'+esc(k)+'</dt><dd'+
      (selected==='power' && ready ? power143.attrs(supply,power143.metricKeys[i]) : '')+'>'+esc(v ?? 'Unreported')+'</dd></div>').join('')
    const traces = '<svg class="hm-traces" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'+
      [13.5,38,62,86.5].map((y,i)=>[1,-1].map(dx=>{
        const key=(dx===1?['power','cooling','disk','network']:['cpu','gpu','ram','media'])[i]
        const start = 41+i*6
        const turn=50+dx*(i===0 || i===3 ? 16.6 : 18.7)
        return '<path data-lit="'+(selected==='board'||selected===key)+'" d="M50 '+start+' H'+
          (turn-dx*2)+' L'+turn+' '+(start+(y<50?-3:3))+' V'+y+' H'+(50+dx*28)+'"/>'
      }).join('')).join('')+'</svg>'
    return '<div class="hm147"><div class="hm-caption"><b>Host hardware</b><small>'+
      esc(validBoard ? 'Inventory · '+stamp(f.scan) : 'Inventory unavailable')+'</small></div><div class="hm-field">'+traces+
      ['cpu','gpu','ram','media','board','power','cooling','disk','network'].map(node).join('')+
      '</div><small class="hm-caption150">Schematic · Lines show logical relationships. Watts describe the system unless labeled by device.</small>' +
      '<small class="hm-path150">' + (selected === 'board' ? 'Logic board · Select a component to inspect its role.' :
        'Logic board / ' + esc(name[selected]) + ' · Functional group') + ' Watts describe the system unless labeled by device.</small>'+
      '<div class="hm-inspector" data-key="'+selected+'"><strong>'+name[selected]+'</strong><p>'+esc(why)+'</p><dl>'+detail+'</dl>'+
      (cache?'<ul>'+cache+'</ul>':'')+'<div class="row">'+(tabIndex!=null?'<button onclick="choose80('+tabIndex+')">'+
      (['','Graphics','PCIe & slots','Health','','','Temperatures','Network hardware'][tabIndex])+' ↗</button>':'')+
      (resource!=null?'<button onclick="boardMap.detail('+resource+')">'+(resource===3?'Power signals':'Workload detail')+' ↗</button>':'')+'</div></div></div>'
  }
  return {render,open,inspect,detail}
})()
