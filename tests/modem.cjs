// Node 18+. Exercise the exact modem shipped inside ChirpNote.html.
'use strict';
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'..','ChirpNote.html'),'utf8');
const src=html.split('<script id="modem">')[1].split('</script>')[0];
const M=new Function(src+'\nreturn Modem;')();
const {pack,render,Receiver,Inbox,Resampler,RATE}=M;
let passed=0, seed=77122;
const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
function test(title,fn) { fn(); console.log('PASS',title); passed++; }
function decode(sound) {
  const msgs=[],bad=[], packets=[], box=new Inbox();
  const rx=new Receiver(p=>{
    packets.push(p);
    const msg=box.accept(p); if(msg.body) msgs.push(msg);
  },err=>bad.push(err));
  for(let i=0;i<sound.length;) {
    const end=i+1+Math.floor(random()*2600);
    rx.push(sound.subarray(i,end)); i=end;
  }
  return {msgs,bad,packets};
}
function one(sound,word) {
  const result=decode(sound);
  assert.deepEqual(result.bad,[]);
  assert.equal(result.msgs.length,1);
  assert.equal(result.msgs[0].body,word);
  return result.msgs[0];
}
test('ASCII, UTF-8 and multibyte characters split between packets',()=>{
  for(const word of ['A','Hello!','नमस्ते 🌎','a'.repeat(94)+'👋','ありがとう'.repeat(38)]) {
    const packets=pack(0,word,0xcad1), signal=render(packets);
    assert.equal(signal.length/RATE,M.duration(packets));
    one(signal,word);
  }
});
test('Every packet size and shortened error-correction block',()=>{
  for(let n=1;n<=M.CHUNK;n++) {
    const word='Z'.repeat(n);
    one(render(pack(2,word,42)),word);
  }
});
test('Size limits and invalid message kinds',()=>{
  assert.throws(()=>pack(0,'',0)); assert.throws(()=>pack(0,'a'.repeat(571),0));
  assert.throws(()=>pack(3,'Bad',0));
});
test('Out-of-order and repeated packets with one replay',()=>{
  const word='hey '.repeat(96), p=pack(0,word,65535);
  const x=render([p[3],p[0],p[2],p[0],p[4],p[1],p[1]]);
  one(x,word);
  assert.equal(decode(render([p[3],p[0],p[1]])).msgs.length,0);
});
test('Two fully erased sound slots in each of the header and body',()=>{
  const word='Can the lost tones be repaired?';
  const x=render(pack(0,word,17));
  for(const slot of [0,1,7,9]) {
    const offset=3200+1920+slot*1280;
    x.fill(0,offset,offset+1280);
  }
  assert.ok(one(x,word).corrected>0);
});
test('Corrupt data rejected even with a perfectly modulated waveform',()=>{
  const p=pack(0,'Body CRC should fail',87);
  p[0].body[3]^=0xff;
  const r=decode(render(p));
  assert.equal(r.msgs.length,0);
  assert.match(r.bad[0],/checksum/i);
  p[0].header[3]^=255;
  assert.match(decode(render(p)).bad[0],/header/i);
});
test('Random noise and silence do not create any messages',()=>{
  const x=Float32Array.from({length:RATE*3},()=>random()-.5);
  assert.equal(decode(x).msgs.length,0);
  assert.equal(decode(new Float32Array(30*RATE)).msgs.length,0);
});
test('Resynchronization after a truncated packet',()=>{
  const x=render(pack(0,'cut off',122)).slice(0,7500);
  const word='This message survives';
  const next=render(pack(0,word,71));
  const y=new Float32Array(x.length+next.length); y.set(x); y.set(next,x.length);
  assert.equal(decode(y).msgs[0].body,word);
});
test('Immediate replay after a cancelled long packet',()=>{
  const p=pack(0,'Hello'.repeat(19),71);
  const complete=render(p);
  const x=new Float32Array(35000+complete.length);
  x.set(complete.slice(0,35000)); x.set(complete,35000);
  assert.equal(decode(x).msgs[0].body,'Hello'.repeat(19));
});
test('Noise, echoes, 44.1/48 kHz, clock drift and arbitrary input boundaries',()=>{
  for(const hz of [44100,48000]) for(const drift of [-0.00045,0.00045]) {
    const word='https://example.com/?q='+'a'.repeat(140);
    const x=render(pack(1,word,184));
    function sample(t) {
      const i=Math.floor(t), f=t-i;
      return (x[i]||0)*(1-f)+(x[i+1]||0)*f;
    }
    const input=Float32Array.from({length:Math.ceil(x.length*hz/RATE)+12345},(_,i)=>{
      const t=(i-6895)*(1+drift)*RATE/hz;
      return .2*sample(t)+.07*sample(t-223)-.038*sample(t-577)+.006*(random()-.5);
    });
    const convert=new Resampler(hz), y=new Float32Array(x.length+16000);
    let offset=0;
    for(let i=0;i<input.length;i+=1024) {
      const part=convert.push(input.subarray(i,i+1024)); y.set(part,offset); offset+=part.length;
    }
    assert.equal(one(y,word).kind,1);
  }
});
test('16-bit PCM WAV round trip',()=>{
  const word='Hello from ChirpNote!';
  const raw=M.wav(render(pack(0,word,992)));
  const d=new DataView(raw);
  assert.equal(d.getUint32(24,true),RATE);assert.equal(d.getUint16(34,true),16);
  const samples=Float32Array.from({length:(raw.byteLength-44)/2},(_,i)=>d.getInt16(44+i*2,true)/32768);
  one(samples,word);
  if(process.argv[2]) fs.writeFileSync(process.argv[2],Buffer.from(raw));
});
console.log(passed+' modem tests passed.');
