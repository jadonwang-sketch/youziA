(() => {
  const panel = document.createElement('dialog');
  panel.className = 'call-panel';
  panel.innerHTML = `<h2 id="calltitle">通话</h2><video id="remote" autoplay playsinline></video><video id="local" autoplay muted playsinline></video><p id="callstate" role="status"></p><button id="acceptcall">接听</button><button id="mutecall">关闭麦克风</button><button id="endcall">挂断</button>`;
  document.body.append(panel);
  const el = id => panel.querySelector('#' + id);
  let active = null, cursor = 0, polling = false, initialized = false;
  const finished = new Set();
  async function signal(call, data) {
    const response = await fetch('/api/rtc', {method:'POST', body:JSON.stringify({...data, callId:call.id})});
    if (!response.ok) throw Error('通话信令发送失败，请检查连接');
  }
  function stop(call) {
    if (!call) return;
    call.cancelled = true;
    clearTimeout(call.timer);
    call.pc?.close();
    call.stream?.getTracks().forEach(t => t.stop());
    finished.add(call.id);
    if (finished.size > 200) finished.delete(finished.values().next().value);
    if (active !== call) return;
    active = null;
    window.dispatchEvent(new CustomEvent('chat-call-active',{detail:false}));
    el('local').srcObject = el('remote').srcObject = null;
    panel.close();
  }
  async function end(call=active) {
    if (!call) return;
    stop(call);
    try { await signal(call,{type:'end'}); } catch { document.querySelector('#status').textContent='已结束本地通话，对方将在超时后退出'; }
  }
  function show(call, title) {
    active=call;window.dispatchEvent(new CustomEvent('chat-call-active',{detail:true}));
    el('calltitle').textContent=title;
    el('callstate').textContent=call.offer?'对方正在呼叫你':'等待对方接听…';
    el('acceptcall').hidden=!call.offer;
    el('mutecall').textContent='关闭麦克风';
    el('mutecall').disabled=true;
    if (!panel.open) panel.showModal();
    call.timer=setTimeout(()=>end(call),60000);
  }
  async function setup(call) {
    if (!window.isSecureContext || !navigator.mediaDevices) throw Error('手机通话请使用HTTPS聊天地址');
    const r=await fetch('/api/rtc-config');
    if (!r.ok) throw Error('登录已过期，请重新登录');
    const config=await r.json();
    const stream=await navigator.mediaDevices.getUserMedia({audio:true,video:call.video?{width:{ideal:640},height:{ideal:480},frameRate:{ideal:20,max:24}}:false});
    if (call.cancelled) { stream.getTracks().forEach(t=>t.stop());return false; }
    call.stream=stream;
    el('local').srcObject=stream;
    el('mutecall').disabled=false;
    const pc=call.pc=new RTCPeerConnection(config);
    stream.getTracks().forEach(t=>pc.addTrack(t,stream));
    pc.ontrack=e=>{if(active===call){el('remote').srcObject=e.streams[0];el('remote').play().catch(()=>{el('callstate').textContent='点击远端画面开启声音'})}};
    pc.onicecandidate=e=>{if(e.candidate&&!call.cancelled){if(call.descriptionSent)signal(call,{type:'ice',candidate:e.candidate}).catch(()=>{});else call.outgoing.push(e.candidate)}};
    pc.onconnectionstatechange=()=>{
      if(active!==call)return;
      const state=pc.connectionState;
      el('callstate').textContent=({connected:'正在通话',connecting:'正在连接…',disconnected:'网络断开，正在尝试恢复…',failed:'连接失败：请挂断重试，检查网络或通话中继'})[state]||'正在协商连接…';
      if(state==='connected')clearTimeout(call.timer);
    };
    return true;
  }
  async function describe(call,type) {
    const pc=call.pc;
    await pc.setLocalDescription(type==='offer'?await pc.createOffer():await pc.createAnswer());
    if(call.cancelled)return;
    await signal(call,{type,sdp:pc.localDescription,video:call.video});
    call.descriptionSent=true;
    for(const candidate of call.outgoing)await signal(call,{type:'ice',candidate});
    call.outgoing=[];
  }
  async function candidates(call) {for(const c of call.queue)await call.pc.addIceCandidate(c);call.queue=[];}
  async function start(video) {
    if(active)return;
    if(window.chatMedia?.isBusy()){document.querySelector('#status').textContent='请先完成录音或上传再通话';return;}
    const call={id:crypto.randomUUID(),video,queue:[],outgoing:[]};
    show(call,video?'视频通话':'语音通话');
    try {if(await setup(call))await describe(call,'offer');} catch(e){await end(call);document.querySelector('#status').textContent=e.message;}
  }
  for(const [label,video] of [['☎ 语音通话',false],['▣ 视频通话',true]]) {
    const b=document.createElement('button');b.textContent=label;b.onclick=()=>start(video);document.querySelector('.tools').append(b);
  }
  document.querySelector('.tools').style.flexWrap='wrap';
  el('acceptcall').onclick=async()=>{
    const call=active;if(!call||call.accepting)return;call.accepting=true;el('acceptcall').hidden=true;
    try {if(!await setup(call))return;await call.pc.setRemoteDescription(call.offer);await candidates(call);await describe(call,'answer');}
    catch(e){await end(call);document.querySelector('#status').textContent=e.message;}
  };
  el('remote').onclick=()=>el('remote').play().catch(()=>{});
  el('mutecall').onclick=()=>active?.stream?.getAudioTracks().forEach(t=>{t.enabled=!t.enabled;el('mutecall').textContent=t.enabled?'关闭麦克风':'开启麦克风'});
  el('endcall').onclick=()=>end();
  panel.oncancel=e=>{e.preventDefault();end()};
  window.addEventListener('chat-logout',()=>{end();initialized=false;cursor=0});
  window.addEventListener('chat-login',()=>{initialized=false;cursor=0});
  async function poll() {
    if(polling||document.querySelector('#login').open)return;
    polling=true;
    try {
      if(!initialized){const r=await fetch('/api/me');if(!r.ok)return;cursor=(await r.json()).signalCursor;initialized=true;}
      const r=await fetch('/api/rtc?after='+cursor);if(!r.ok)return;
      const items=await r.json();
      // A cancelled call must not briefly reappear as an incoming call on reconnect.
      for(const item of items)if(item.payload.type==='end')finished.add(item.payload.callId);
      for(const item of items){
        cursor=item.id;const m=item.payload;
        if(m.type==='end'){if(active?.id===m.callId)stop(active);continue;}
        if(finished.has(m.callId))continue;
        if(m.type==='offer'){
          if(active||window.chatMedia?.isBusy()){if(active?.id!==m.callId)await signal({id:m.callId},{type:'end'});continue;}
          show({id:m.callId,video:m.video,offer:m.sdp,queue:[],outgoing:[]},m.video?'收到视频来电':'收到语音来电');
        }else if(active?.id===m.callId){
          const call=active;
          if(m.type==='answer'&&call.pc){await call.pc.setRemoteDescription(m.sdp);await candidates(call);}
          else if(m.type==='ice'){if(call.pc?.remoteDescription)await call.pc.addIceCandidate(m.candidate);else call.queue.push(m.candidate);}
        }
      }
    }catch(e){console.warn('call signaling',e);}finally{polling=false;}
  }
  poll();setInterval(poll,1000);
})();
