const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
function setup(){
 const nodes=new Map();const node=id=>{if(!nodes.has(id))nodes.set(id,{id,hidden:false,disabled:false,textContent:'',value:'',files:[],open:false,click(){this.clicked=true},removeAttribute(){},setAttribute(){},addEventListener(type,fn){this["on"+type]=fn},append(){},querySelector(selector){return node(selector)},showModal(){this.open=true},close(){this.open=false}});return nodes.get(id)};
 const events={};const requests=[];let resolvePermission;const intervals=[];const tracks=[{stopped:false,stop(){this.stopped=true}}];
 class FakeFile extends Blob{constructor(parts,name,opts={}){super(parts,opts);this.name=name;}}
 class XHR{constructor(){requests.push(this);this.upload={};this.status=200;this.responseText='{"ok":true}';}open(method,url){this.url=url;}setRequestHeader(){}send(form){this.file=form.file;}abort(){this.onabort?.();}}
 class Recorder{static isTypeSupported(type){return type==='audio/mp4'}constructor(stream,options){this.mimeType=options?.mimeType||'audio/webm';this.state='inactive';}start(){this.state='recording'}stop(){this.state='inactive';this.ondataavailable?.({data:new Blob(['voice'],{type:this.mimeType})});this.onstop?.();}}
 const window={isSecureContext:true,MediaRecorder:Recorder,addEventListener(type,fn){events[type]=fn}};
 const context={FormData:class{append(key,file){this.file=file;}},crypto:require('node:crypto'),apiJson:async()=>({response:{ok:true},data:{state:'waiting'}}),document:{getElementById:node,createElement:node,querySelector:node,body:{append(){}}},window,navigator:{mediaDevices:{getUserMedia(){return new Promise(r=>resolvePermission=r)}}},MediaRecorder:Recorder,Blob,File:FakeFile,XMLHttpRequest:XHR,busy:false,poll:async()=>{},setInterval(fn){intervals.push(fn);return intervals.length},clearInterval(){},Date,console};
 vm.createContext(context);vm.runInContext(fs.readFileSync('public/media.js','utf8'),context);
 return {node,window,requests,events,FakeFile,tracks,intervals,grant(){resolvePermission({getTracks:()=>tracks})},context};
}
(async()=>{
 let s=setup();const html=fs.readFileSync('public/index.html','utf8');assert.match(html,/<label[^>]*id="camera"[^>]*>[\s\S]*?<input[^>]*id="cameraFile"[^>]*capture="environment"/);assert(!html.includes('id="cameraFile" accept="video/*" capture="environment" hidden'));s.node('cameraFile').value='native-camera-file';
 s.node('cameraFile').files=[new s.FakeFile(['video'],'clip.mp4',{type:'video/mp4'})];s.node('cameraFile').onchange();assert.equal(s.requests[0].url,'/api/upload');assert.equal(s.requests[0].file.name,'clip.mp4');assert.equal(s.node('cameraFile').value,'native-camera-file');assert.equal(s.context.busy,true);
 s.requests[0].upload.onprogress({lengthComputable:true,loaded:50,total:100});assert.equal(s.node('#transferprogress').value,50);assert.match(s.node('#transferlabel').textContent,/约剩/);assert.equal(s.requests[0].timeout,600000);await s.requests[0].onload();assert.equal(s.context.busy,false);assert.equal(s.node('cameraFile').value,'');
 s=setup();await s.window.chatMedia.upload(new s.FakeFile(['video'],'ack-lost.mp4'));s.context.apiJson=async()=>({response:{ok:true},data:{state:'complete'}});s.requests[0].upload.onprogress({lengthComputable:true,loaded:5,total:5});await s.intervals[0]();assert.equal(s.context.busy,false);assert.equal(s.node('status').textContent,'已发送');
 s=setup();await s.window.chatMedia.upload({size:26*1024*1024,name:'huge.mp4'});assert.equal(s.requests.length,0);assert.match(s.node('status').textContent,/25MB/);
 s=setup();let start=s.node('record').onclick();s.grant();await start;assert.equal(s.node('record').disabled,true);s.node('#stopvoice').onclick();assert.equal(s.tracks[0].stopped,true);assert.equal(s.requests.length,1);assert.match(s.requests[0].file.name,/\.m4a$/);
 s=setup();start=s.node('record').onclick();s.node('#cancelvoice').onclick();s.grant();await start;assert.equal(s.requests.length,0);assert.equal(s.tracks[0].stopped,true);
 s=setup();await s.window.chatMedia.upload(new s.FakeFile(['video'],'clip.mp4'));s.requests[0].onerror();assert.equal(s.node('#retryupload').hidden,false);s.node('#retryupload').onclick();assert.equal(s.requests.length,2);s.node('#cancelupload').onclick();assert.equal(s.context.busy,false);
 s=setup();s.events['chat-call-active']({detail:true});await s.node('record').onclick();assert.equal(s.requests.length,0);assert.match(s.node('status').textContent,/通话/);
 console.log('PASS: native camera, automatic upload, progress, oversized video, recorded audio, pending-permission cancellation, retry/cancel, call exclusion');
})().catch(e=>{console.error(e);process.exitCode=1});
