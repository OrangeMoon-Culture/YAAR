// Node 22+ host to the production C engine compiled into the offline web application.
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {Bench,chooseBadge,DEFAULT_CFG} from '../web/device.js'
import {WireError,Session,DeviceError,OP,configBytes,ownerCode,hex,unhex,unb64,crc32,bytes,
  verifyImage,receiptOf,SERVICE,CONTROL,utf8} from '../web/wire.js'
const binary=readFileSync(new URL('../web/bench.wasm',import.meta.url))
const bench=(model='AK50',nv=null)=>Bench.create(model,nv,binary)
const code='0102030405060708090a0b0c0d0e0f10'
const key=unhex(code)
const illustration=Uint8Array.from({length:5000},(_,i)=>(i*51)&255)

test('wire primitives and ownership QR match the factory encoding',()=>{
  assert.equal(crc32(utf8('123456789')),0xcbf43926)
  assert.deepEqual(ownerCode('YAAR1:EF47:'+code.toUpperCase()),{model:'EF47',key})
  for(const s of [code.slice(2),'f'.repeat(32),'0'.repeat(32),'12zz',code+'!', 'YAAR1:BAD:'+code])
    assert.throws(()=>ownerCode(s))
  assert.equal(hex(configBytes(DEFAULT_CFG)),'028e120000000119000000')
  assert.throws(()=>configBytes({...DEFAULT_CFG,mode:4,team:0}))
})
for(const model of ['AK50','EF47']){
  test(model+' · handshake, applied on close, durable configuration, 20-byte transport',async()=>{
    const b=await bench(model)
    await assert.rejects(Session.connect(b.transport(),key,model==='AK50'?'EF47':'AK50'),/板型/)
    await assert.rejects(Session.connect(b.transport(),new Uint8Array(16)),WireError)
    const s=await b.connect(true)
    assert.equal(s.model,model)
    assert.equal(s.state.unit.length,24)
    if(model==='AK50')assert.equal(s.state.unit,'ca1363310df006d51527f237')
    assert.equal((await s.discoverySeed()).length,64)
    assert.equal(s.state.count,0)
    assert.equal(await s.download(),null)
    const cfg={...DEFAULT_CFG,mode:3,options:4,timer:120,effect:1}
    assert.deepEqual((await s.configure(cfg)).cfg,cfg)
    assert.equal(b.state().mode,2)
    s.close()
    assert.equal(b.state().mode,3)
    const c=await bench(model,b.nv.slice())
    const w=await c.connect(true)
    assert.deepEqual(w.state.cfg,cfg)
    let calls=0
    await w.putCard(1,illustration,()=>calls++)
    assert.equal(calls,Math.ceil(5000/11))
    assert.deepEqual(await w.getCard(1),illustration)
    w.close()
  })
  test(model+' · two-way intent, per-peer deduplication, bad receipt, reset, durable clear',async()=>{
    const b=await bench(model)
    b.link(0,1,-40)
    b.press(0,0);b.press(1,0)
    b.advance(4900)
    assert.equal(b.state().confirmed,0)
    assert.equal(b.state().count,1)
    b.advance(1900)
    assert.ok(b.state().confirmed&&b.state(1).confirmed)
    let s=await b.connect()
    const batch=await s.download()
    assert.equal(batch.count,1)
    assert.equal(unb64(batch.data)[17],2)
    const r=await receiptOf(batch)
    for(const k of Object.keys(r)){
      await assert.rejects(s.ack(batch,{...r,[k]:null}),/回执/)
      assert.equal((await s.info()).count,1)
    }
    await assert.rejects(s.call(OP.RELEASE,utf8('DROP')),DeviceError)
    b.boot()
    await assert.rejects(s.ack(batch,r),WireError)
    s=await b.connect()
    assert.deepEqual(await s.download(),batch)
    b.link(0,2,-55)
    b.advance(2000)
    assert.equal(b.state().count,1) // scanning suspended while linked
    assert.equal((await s.ack(batch,r)).count,0)
    s.close()
    b.boot()
    assert.equal(b.state().count,0)
  })
}
test('three similar-strength participants veto the touch, ordinary encounters remain',async()=>{
  const b=await bench()
  for(let i=0;i<3;i++){
    b.press(i,0)
    for(let j=i+1;j<3;j++)b.link(i,j,-40-i)
  }
  b.advance(9500)
  for(let i=0;i<3;i++)assert.equal(b.state(i).confirmed,0)
  assert.equal(b.state().count,2)
  const raw=unb64((await (await b.connect()).download()).data)
  assert.deepEqual([raw[17],raw[37]],[1,1])
})
test('team-only relay carries a signal across two intermediaries, expires and warns on separation',async()=>{
  const b=await bench()
  for(let i=0;i<4;i++){
    b.configure(i,{mode:4,options:154,team:i===3?89:88})
    if(i)b.link(i-1,i,-52)
  }
  b.advance(1000);b.press(0,6);b.advance(2000)
  assert.equal(b.state(2).signal,2)
  assert.equal(b.state(3).signal,0)
  b.configure(3,{mode:4,options:154,team:88})
  b.advance(12000)
  b.press(0,4);b.advance(3000)
  assert.equal(b.state(3).signal,3)
  b.link(2,3,-127);b.advance(47000)
  assert.equal(b.state(3).signal,0)
  assert.equal(b.state(3).guard,2)
  assert.equal(b.state(3).trend,0)
})
test('pause, inactivity, wake by USB, bookmark, timer and lighthouse',async()=>{
  const b=await bench()
  b.link(0,3,-73);b.press(0,5);b.advance(5000)
  assert.equal(b.state().count,0)
  b.press(0,5);b.advance(5000)
  b.press(0,4);b.press(0,4)
  const s=await b.connect()
  await s.call(OP.TIMER,bytes(1));s.close()
  b.advance(62000)
  assert.equal(b.state().timer,0)
  for(let i=0;i<3;i++)b.power(0,3300)
  assert.equal(b.state().asleep,1)
  await assert.rejects(b.connect(),/唤醒/)
  b.power(0,3670,true)
  const v=await b.connect()
  const data=unb64((await v.download()).data)
  assert.deepEqual([data[17],data[37],data[57]],[4,5,6])
  assert.equal(data[18]+data[19]*256,1008)
  assert.equal(v.state.usb,true)
})
test('cancelled card write keeps old image, display needs panel enabled, release rotates unit',async()=>{
  const b=await bench()
  let s=await b.connect()
  const unit=s.state.unit
  await s.putCard(0,illustration)
  await assert.rejects(s.call(OP.SHOW,bytes(0)),DeviceError)
  const ac=new AbortController()
  await assert.rejects(s.putCard(0,new Uint8Array(5000),()=>ac.abort(),ac.signal),/取消/)
  assert.deepEqual(await s.getCard(0),illustration)
  await s.call(OP.PANEL,bytes(1))
  await s.call(OP.SHOW,bytes(0))
  assert.equal((await s.info()).screen,3)
  await s.call(OP.RELEASE,utf8('DROP'))
  s.close();b.boot()
  s=await b.connect()
  assert.equal(s.state.bound,false)
  await s.call(OP.BIND)
  assert.notEqual((await s.info()).unit,unit)
  assert.equal(s.state.cards,0)
  assert.equal(s.state.panel,false)
})
test('Web Bluetooth API adapter handles busy responses, DataView offsets and disconnect',async()=>{
  const b=await bench()
  const w=b.transport()
  let reply=await w.read(), busy=true,drops=0,writes=0
  const ch={async readValue(){
    if(busy){busy=false;return new DataView(new ArrayBuffer(1))}
    return new DataView(bytes(0,...reply,0).buffer,1,reply.length)
  },async writeValueWithResponse(v){writes++;reply=await w.exchange(v)}}
  const device=new EventTarget()
  device.gatt={async connect(){return this},async getPrimaryService(uuid){
    assert.equal(uuid,SERVICE)
    return {async getCharacteristic(u){assert.equal(u,CONTROL);return ch}}
  },disconnect(){w.close()}}
  const bt={async requestDevice(opts){assert.deepEqual(opts,{filters:[{services:[SERVICE]}]});return device}}
  globalThis.isSecureContext=true
  const s=await chooseBadge({key},false,()=>drops++,bt)
  assert.equal(s.state.model,'AK50')
  assert.equal(writes,3)
  device.dispatchEvent(new Event('gattserverdisconnected'))
  assert.equal(drops,1)
  await assert.rejects(s.info(),WireError)
})
test('reply corruption closes a session before a destructive action can follow',async()=>{
  const b=await bench()
  const s=await b.connect()
  const exchange=s.link.exchange
  s.link.exchange=async v=>{
    const out=await exchange(v);out[10]^=1;return out
  }
  await assert.rejects(s.info(),WireError)
  assert.equal(s.closed,true)
  await assert.rejects(s.call(OP.RELEASE,utf8('DROP')),WireError)
  assert.equal((await b.connect()).state.bound,true)
})
if(process.env.YAAR_IMAGES)for(const model of ['AK50','EF47']){
  test(model+' · actual signed image preflight and wrong target, downgrade, damage rejection',async()=>{
    const folder=process.env.YAAR_IMAGES+'/'+model+'/'
    const m=JSON.parse(readFileSync(folder+'manifest.json','utf8'))
    const img=new Uint8Array(readFileSync(folder+'update.bin'))
    await verifyImage(model,'0.1.0',m,img)
    await assert.rejects(verifyImage(model,m.version,m,img))
    await assert.rejects(verifyImage(model==='AK50'?'EF47':'AK50','0.1.0',m,img))
    img[1000]^=2
    await assert.rejects(verifyImage(model,'0.1.0',m,img))
  })
}
