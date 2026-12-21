// Two app instances with mocked audio devices, DOM and an HTML preview.
// Uses the production scripts. This does not test a browser or physical audio.
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'..','ChirpNote.html'),'utf8');
const script=id=>html.split('<script id="'+id+'">')[1].split('</script>')[0];
class Element {
  constructor(tag) {
    Object.assign(this,{tag,children:[],className:'',textContent:'',value:'',hidden:false,
      classList:{toggle(){}},style:{},clientWidth:320,clientHeight:60});
  }
  setAttribute(name,x){this[name]=x;}
  append(...items){for(const item of items){this.children.push(item);item.parent=this;}}
  prepend(item){this.children.unshift(item);item.parent=this;}
  remove(){if(this.parent) this.parent.children=this.parent.children.filter(x=>x!==this);}
  replaceChildren(){this.children=[];}
  add(option){this.append(option);if(this.children.length===1)this.value=option.value;}
  getContext(){return {setTransform(){},clearRect(){},fillRect(){}};}
  querySelectorAll(query) {
    return this.children.flatMap(c=>
      (c.tag===query||c.className.split(' ').includes(query.slice(1))&&query[0]==='.'?[c]:[]).concat(c.querySelectorAll(query)));
  }
}
function app(gateway) {
  const nodes=Object.fromEntries([...html.matchAll(/<(\w+)\b[^>]*\bid="([\w-]+)"/g)].map(m=>[m[2],new Element(m[1])]));
  const a={nodes,source:null,worklet:null,fetchCount:0};
  nodes.draft.value='Hello!'; nodes.counter.textContent='0';
  const document={getElementById:id=>nodes[id],body:{dataset:{gateway}},
    createElement:tag=>new Element(tag),querySelectorAll:q=>nodes.feed.querySelectorAll(q)};
  class AudioNode { connect(){} disconnect(){} getByteFrequencyData(){} }
  class AudioWorkletNode extends AudioNode {
    constructor(){super(); this.port={close(){}}; a.worklet=this;}
  }
  class AudioContext {
    constructor(){
      this.sampleRate=48000; this.currentTime=10; this.state='running';
      this.audioWorklet={addModule:async url=>{
        let proc;
        const code=await (await fetch(url)).text();
        vm.runInNewContext(code,{AudioWorkletProcessor:class {},registerProcessor:(name,Audio)=>{proc=new Audio();}});
        proc.port={postMessage:buffer=>a.worklet.port.onmessage({data:buffer.slice()})};
        a.proc=proc;
      }};
      a.ctx=this;
    }
    createBufferSource(){
      const n=new AudioNode();
      n.start=()=>{a.source=n;}; n.stop=()=>n.onended();return n;
    }
    createBuffer(c,len,rate){return {duration:len/rate,copyToChannel(x){this.samples=x;}};}
    createMediaStreamSource(){return new AudioNode();}
    createGain(){return {gain:{},connect(){},disconnect(){}};}
    createAnalyser(){return new AudioNode();}
    async resume(){}
  }
  const track={stop(){}};
  const sandbox={document,AudioWorkletNode,AudioContext,navigator:{mediaDevices:{
    getUserMedia:async()=>({getAudioTracks:()=>[track],getTracks:()=>[track]})}},
    requestAnimationFrame:()=>1,cancelAnimationFrame(){},addEventListener(){},
    crypto:require('node:crypto').webcrypto,TextEncoder,TextDecoder,URL,Blob,AbortController,setTimeout,clearTimeout,
    Option:class extends Element{constructor(name,value){super('option');this.value=value;}},
    fetch:async(url,req)=>{
      a.fetchCount++; assert.equal(url,'/preview');
      assert.equal(JSON.parse(req.body).url,'https://example.com/');
      assert.equal(req.headers['X-ChirpNote'],gateway);
      return {ok:true,json:async()=>({text:'Example Domain • response text'})};
    }};
  sandbox.window=sandbox;
  vm.runInNewContext(script('modem')+'\n'+script('app'),sandbox);
  return a;
}
async function play(sender,receiver,button) {
  const prev=sender.source;
  assert.equal(button.disabled,false);
  button.onclick();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(sender.source && sender.source!==prev,'no audio produced');
  const x=sender.source.buffer.samples;
  // Simulated 48 kHz microphone with an arbitrary start offset and delayed echo.
  const mic=Float32Array.from({length:x.length*3+3072},(_,i)=>{
    const j=Math.floor((i-1664)/3);return .24*(x[j]||0)+.09*(x[j-281]||0);
  });
  for(let i=0;i<mic.length;i+=128) receiver.proc.process([[mic.subarray(i,i+128)]]);
  sender.source.onended();sender.ctx.currentTime+=5;receiver.ctx.currentTime+=5;
}
async function run(){
  const a=app(''),b=app('abc');
  a.nodes.test.onclick(); assert.match(a.nodes.testResult.textContent,/passed/);
  await a.nodes.listen.onclick(); await b.nodes.listen.onclick();
  assert.ok(a.proc && b.proc, 'worklet could not start');
  await play(a,b,a.nodes.send);
  assert.equal(b.nodes.feed.querySelectorAll('p')[0].textContent,'Hello!');
  await play(a,b,a.nodes.retry);
  assert.equal(b.nodes.counter.textContent,'1');
  a.nodes.web.onclick();
  await play(a,b,a.nodes.send);
  assert.equal(b.fetchCount,0);
  const preview=b.nodes.feed.querySelectorAll('button')[0];
  await preview.onclick(); assert.equal(b.fetchCount,1);
  const reply=b.nodes.feed.querySelectorAll('.reply')[0];
  await play(b,a,reply);
  assert.equal(a.nodes.feed.querySelectorAll('p')[0].textContent,'Example Domain • response text');
  a.nodes.clear.onclick();assert.equal(a.nodes.feed.children.length,0);
  await b.nodes.listen.onclick(); assert.equal(b.nodes.mode.textContent,'Microphone off');
  console.log('PASS simulated app flow: self-test, microphone, send, replay, request, preview, reply and clear');
}
run().catch(e=>{console.error(e);process.exitCode=1;});
