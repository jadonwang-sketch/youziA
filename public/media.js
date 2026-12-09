(() => {
  const $=id=>document.getElementById(id), MAX=25*1024*1024;
  let recorder=null, pendingFile=null, request=null, phaseTimer=null, callActive=false, uploadBusy=false;
  const transfers=document.createElement('div');transfers.className='transfer';transfers.hidden=true;
  transfers.innerHTML='<span id="transferlabel" role="status"></span><progress id="transferprogress" max="100" value="0" aria-label="上传进度"></progress><button id="retryupload" hidden>重新发送</button><button id="cancelupload">取消上传</button>';
  document.querySelector('.composer').append(transfers);
  const dialog=document.createElement('dialog');dialog.className='voice-dialog';
  dialog.innerHTML='<div class="mic-dot" aria-hidden="true">♫</div><h2>正在录音</h2><p id="voicetime" role="timer">00:00 / 01:00</p><p>最长60秒，结束后自动发送</p><button id="stopvoice">结束并发送</button><button id="cancelvoice" class="secondary">取消录音</button>';
  document.body.append(dialog);
  const v=id=>dialog.querySelector('#'+id),t=id=>transfers.querySelector('#'+id);
  function status(message){$('status').textContent=message;}
  function isBusy(){return uploadBusy||Boolean(recorder)||callActive||busy;}
  function updateButtons(){const locked=uploadBusy||Boolean(recorder)||callActive;for(const id of ['photoFile','cameraFile','file','record'])$(id).disabled=locked;for(const id of ['photo','camera','filebtn'])$(id).setAttribute('aria-disabled',String(locked));}
  function cleanRecording(job){clearInterval(job.timer);job.stream?.getTracks().forEach(track=>track.stop());if(recorder===job){recorder=null;dialog.close();updateButtons();}}
  function failUpload(message,retry=true){clearInterval(phaseTimer);phaseTimer=null;uploadBusy=false;busy=false;request=null;t('retryupload').hidden=!retry;t('cancelupload').textContent='关闭';t('transferlabel').textContent=message;updateButtons();status(message);}
  async function upload(file){
    if(isBusy()){status(busy&&!uploadBusy?'文字仍在发送，请稍等或刷新页面后重试':'请先结束当前录音、通话或上传任务');return;}
    if(!file?.size){status('没有录到内容，请重新录制');return;}
    if(file.size>MAX){status('视频或文件超过25MB，请缩短录制时间或降低相机画质后重试');return;}
    pendingFile=file;uploadBusy=true;busy=true;updateButtons();transfers.hidden=false;t('retryupload').hidden=true;t('cancelupload').textContent='取消上传';t('transferprogress').value=0;
    t('transferlabel').textContent='正在上传 '+file.name;status('正在上传，请保持页面打开');
    const started=Date.now();const xhr=request=new XMLHttpRequest();xhr.open('POST','/api/upload');xhr.timeout=600000;
    const uploadId=crypto.randomUUID();xhr.setRequestHeader('X-Upload-ID',uploadId);
    xhr.setRequestHeader('Content-Type',file.type||'application/octet-stream');xhr.setRequestHeader('X-File-Name',encodeURIComponent(file.name));
    async function complete(){
      if(request!==xhr)return;
      clearInterval(phaseTimer);phaseTimer=null;request=null;uploadBusy=false;busy=false;pendingFile=null;
      for(const id of ['photoFile','cameraFile','file'])$(id).value='';
      transfers.hidden=true;updateButtons();status('已发送');xhr.abort();await poll();$('messages').scrollTop=$('messages').scrollHeight;
    }
    function watchConfirmation(){
      if(phaseTimer)return;let checking=false;const waitingSince=Date.now();
      phaseTimer=setInterval(async()=>{
        if(checking||request!==xhr)return;checking=true;
        try{
          const {response,data}=await apiJson('/api/upload-status?id='+encodeURIComponent(uploadId),{},7000);
          if(request!==xhr)return;
          if(response.status===401){failUpload('登录已过期，请刷新后重新登录',false);xhr.abort();return;}
          if(!response.ok)return;
          if(data.state==='complete'){await complete();return;}
          if(data.state==='failed'){failUpload('服务器未能保存文件，请重试并告知提示');xhr.abort();return;}
          const seconds=Math.floor((Date.now()-waitingSince)/1000);
          t('transferlabel').textContent=data.state==='receiving'?`服务器已收到 ${(data.received/1048576).toFixed(1)}/${(data.total/1048576).toFixed(1)} MB`:data.state==='saving'?`服务器正在保存 · 已等待${seconds}秒`:`文件已交给网络，等待服务器确认接收 · ${seconds}秒`;
        }catch{if(request===xhr)t('transferlabel').textContent='正在核实服务器是否收到文件，请保持页面打开';}
        finally{checking=false;}
      },2000);
    }
    xhr.upload.onprogress=e=>{
      if(!e.lengthComputable)return;
      const percent=Math.round(e.loaded/e.total*100),elapsed=Math.max(.1,(Date.now()-started)/1000),speed=e.loaded/elapsed,seconds=speed?Math.ceil((e.total-e.loaded)/speed):0;
      const rate=speed>=1048576?(speed/1048576).toFixed(1)+' MB/s':Math.round(speed/1024)+' KB/s';
      t('transferprogress').value=percent;
      t('transferlabel').textContent=percent===100?'浏览器已发出，正在确认服务器是否收到…':`${percent}% · ${(e.loaded/1048576).toFixed(1)}/${(e.total/1048576).toFixed(1)} MB · ${rate} · 约剩${seconds}秒`;
      if(percent===100)watchConfirmation();
    };
    xhr.onload=async()=>{
      if(request!==xhr)return;let body={};try{body=JSON.parse(xhr.responseText);}catch{}
      if(xhr.status<200||xhr.status>=300){failUpload(body.error||(xhr.status===404?'服务器上传接口尚未更新':xhr.status===413?'文件过大，请选择25MB以内的视频':`上传失败（HTTP ${xhr.status}），请截图提示`),xhr.status!==401);if(xhr.status===401&&!$('login').open)$('login').showModal();return;}
      await complete();
    };
    xhr.onerror=()=>{if(request===xhr)failUpload('网络中断，文件保留在当前页面；重发前请确认聊天中没有收到，以免重复');};
    xhr.ontimeout=()=>{if(request===xhr)failUpload('传输超过10分钟仍未完成，请换Wi-Fi或降低视频画质；重发前查看是否已收到');};
    xhr.onabort=()=>{if(request===xhr)failUpload('已取消本次上传；若已传完，请查看聊天中是否已发送',false);};
    try{xhr.send(file);}catch{failUpload('无法上传，请重试');}
  }
  function closeTransfer(){if(request){request.abort();}pendingFile=null;transfers.hidden=true;}
  t('retryupload').onclick=()=>{if(pendingFile)upload(pendingFile);};t('cancelupload').onclick=closeTransfer;
  for(const id of ['photoFile','cameraFile','file']){
    const input=$(id);
    input.onchange=()=>{
      const file=input.files?.[0];
      if(!file){status('已取消选择');return;}
      upload(file);
    };
    input.addEventListener('cancel',()=>status('已取消选择'));
  }
  $('cameraFile').addEventListener('click',()=>status('录完视频并确认后自动上传，单段不超过25MB'));
  async function startVoice(){
    if(isBusy()){status('请先结束当前通话或发送任务');return;}
    if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){status('此浏览器无法直接录音，请使用HTTPS并在系统浏览器打开；也可通过文件按钮发送音频');return;}
    const job={stream:null,cancelled:false,chunks:[],started:0,timer:null,media:null};recorder=job;updateButtons();
    dialog.querySelector('h2').textContent='正在打开麦克风';v('voicetime').textContent='00:00 / 01:00';v('stopvoice').disabled=true;dialog.showModal();
    try{
      const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}});
      if(job.cancelled){stream.getTracks().forEach(track=>track.stop());return;}
      job.stream=stream;
      const mime=['audio/mp4','audio/webm;codecs=opus','audio/webm','audio/ogg;codecs=opus'].find(type=>MediaRecorder.isTypeSupported(type));
      const media=job.media=new MediaRecorder(stream,mime?{mimeType:mime,audioBitsPerSecond:64000}:{audioBitsPerSecond:64000});
      media.ondataavailable=e=>{if(e.data.size)job.chunks.push(e.data);};
      media.onstop=()=>{
        const cancelled=job.cancelled,type=media.mimeType||job.chunks[0]?.type||'audio/webm';const blob=new Blob(job.chunks,{type});cleanRecording(job);
        if(cancelled){status('已取消录音');return;}
        const suffix=type.includes('mp4')?'m4a':type.includes('ogg')?'ogg':'webm';
        upload(new File([blob],'语音-'+Date.now()+'.'+suffix,{type}));
      };
      media.onerror=()=>{job.cancelled=true;try{if(media.state!=='inactive')media.stop();}finally{cleanRecording(job);status('录音发生错误，请重新录制');}};
      media.start(1000);job.started=Date.now();dialog.querySelector('h2').textContent='正在录音';v('stopvoice').disabled=false;
      job.timer=setInterval(()=>{const seconds=Math.floor((Date.now()-job.started)/1000);v('voicetime').textContent=`00:${String(Math.min(seconds,59)).padStart(2,'0')} / 01:00`;if(seconds>=60)stopVoice(false);},250);
    }catch(error){if(job.cancelled)return;job.cancelled=true;cleanRecording(job);status(error.name==='NotAllowedError'?'麦克风未获授权，请在浏览器网站设置中允许后再试':error.name==='NotFoundError'?'没有找到可用麦克风':'无法开始录音，请检查麦克风是否被其他应用占用');}
  }
  function stopVoice(cancel){const job=recorder;if(!job)return;job.cancelled=cancel;if(job.media?.state==='recording'){v('stopvoice').disabled=true;job.media.stop();}else if(cancel){cleanRecording(job);status('已取消录音');}}
  $('record').onclick=startVoice;v('stopvoice').onclick=()=>stopVoice(false);v('cancelvoice').onclick=()=>stopVoice(true);dialog.oncancel=e=>{e.preventDefault();stopVoice(true);};
  window.addEventListener('chat-logout',()=>{stopVoice(true);closeTransfer();});
  window.addEventListener('chat-call-active',e=>{callActive=e.detail;updateButtons();});
  window.addEventListener('pagehide',()=>{stopVoice(true);if(request)request.abort();});
  window.chatMedia={upload,isBusy};
})();
