// Run with node tests/history.test.js from the Mac source directory.
const fs = require('node:fs')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const context = vm.createContext({ performance, edges: [], send(op, v) { context.edges.push([op,v]) } })
function load(name, a, b) {
  const src = fs.readFileSync(__dirname + '/../presentation13/scripts/' + name + '.js','utf8')
  assert.ok(src.includes(a) && src.includes(b))
  vm.runInContext(src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a))), context)
}
load('shell','let cursor130','function ingest83')
load('workloads','function historyBreak115','function graph(')
load('resource-colors','function checkedBand116','let series116')
vm.runInContext('const pc = String, rate = String', context)
load('episodes','const thresholds43', "$('incidentType').innerHTML")
const columns = 'min,minAt,max,maxAt,count,mean,gaps,seconds,first,last'.split(',')
function packet(seq, full) {
  return {
    ts:112, range:'1h', events:['live'],
    historyWire:{epoch:'0123456789abcdef',base:seq-1,seq,size:1,full,remove:[],
      rows:[[112, {cpu:0}, [[101,{cpu:42}], [112,{cpu:0, cuts:['cpu']}]]]]},
    history130:{status:'ready', columns, asOf:112, metrics:{cpu:[0,112,42,101,2,21,1,0,101,112]}},
  }
}
let s = packet(1, true)
context.restoreHistory130(s)
context.s = s
const points = context.series('cpu')
assert.equal(points[0][1],42)
assert.equal(points.summary.min,0)
assert.equal(context.break130(points,1),true)
const repeat = packet(1, true)
context.restoreHistory130(repeat)
assert.strictEqual(repeat.history, s.history)
const good = packet(2, false)
context.restoreHistory130(good)
assert.equal(good.history.length,1)
const skipped = packet(4,false)
context.restoreHistory130(skipped)
assert.equal(skipped.history.length,0)
assert.deepEqual(skipped.events,['live'])
assert.deepEqual(context.edges, [['history130','reset']])
const reset = packet(5,true)
context.restoreHistory130(reset)
assert.equal(reset.history.length,1)
const invalid = packet(6,false)
invalid.historyWire.rows[0][2] = [[500,{}]]
context.restoreHistory130(invalid)
assert.equal(invalid.history130.status, 'recovering')
const restart = packet(1,true)
restart.historyWire.epoch = '1234567890000000'
context.restoreHistory130(restart)
assert.equal(restart.history.length,1)
const ordinary = {history:[[111,{cpu:17}]]}
context.restoreHistory130(ordinary)
assert.equal(ordinary.history[0][1].cpu,17)
const frame = (t,code) => ({t,host:{cpu:99,gpu:100,disk:5000000000,
  band:[1,code.repeat(14),Array(12).fill(null)]}})
const two = (a,b) => [frame(10,a),frame(12,b)]
assert.equal(context.episodes43(two('6','6'),'disk').length,0)
assert.equal(context.episodes43(two('a','a'),'disk').length,1)
assert.equal(context.episodes43(two('1','1'),'cpu').length,0)
assert.equal(context.episodes43(two('2','3'),'gpu').length,1)
assert.equal(context.episodes43(two('3','0'),'gpu').length,0)
assert.equal(context.episodes43([frame(1,'5'),frame(30,'5')],'cpu').length,0)
const ended = context.episodes43([...two('2','3'),frame(14,'1')],'cpu')[0]
assert.equal(ended.end.t,14)
console.log('History replay, missing packets, reset, calibrated episodes and clock gaps passed')
