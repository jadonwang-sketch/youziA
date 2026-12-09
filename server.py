import base64, hashlib, hmac, json, mimetypes, os, secrets, sqlite3, time
from http.cookies import SimpleCookie
from contextlib import contextmanager

@contextmanager
def database():
 connection=sqlite3.connect(ROOT/"data/chat.db")
 try:
  with connection: yield connection
 finally: connection.close()
from urllib.parse import urlsplit, unquote
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).parent
os.chdir(ROOT)
(ROOT/'data/files').mkdir(parents=True,exist_ok=True)
db=sqlite3.connect(ROOT/'data/chat.db')
db.execute('CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,user TEXT,text TEXT,file TEXT,name TEXT,mime TEXT,ts REAL)');db.close()
sessions={}
signals=[]
presence={}
session_expiry={}
login_attempts={}
upload_states={}
import threading
signal_lock=threading.Lock()
codes_path=ROOT/'data/codes.json'
if not codes_path.exists(): codes_path.write_text(json.dumps({u:secrets.token_hex(4) for u in ['哆啦A梦','细心的柚子']},ensure_ascii=False),encoding='utf-8')
codes=json.loads(codes_path.read_text(encoding='utf-8'))
class Handler(SimpleHTTPRequestHandler):
 def upload_file(self,length):
  u=self.user()
  if not u:return self.reply({'error':'请先登录'},401)
  max_body=(26 if self.headers.get('Content-Type','').lower().startswith('multipart/form-data') else 25)*1024*1024
  if not 0<length<=max_body:return self.reply({'error':'请选择25MB以内的文件'},413)
  import re
  upload_id=self.headers.get('X-Upload-ID','')
  if upload_id and not re.fullmatch(r'[A-Za-z0-9-]{8,100}',upload_id):return self.reply({'error':'上传标识无效'},400)
  key=(u,upload_id)
  if len(upload_states)>1000:
   for old in list(upload_states):
    if upload_states[old]['updated']<time.time()-3600:upload_states.pop(old,None)
  state={'state':'receiving','received':0,'total':length,'updated':time.time()}
  if upload_id:upload_states[key]=state
  mime=self.headers.get('Content-Type','application/octet-stream').split(';')[0].strip().lower()
  multipart=mime=='multipart/form-data';payload=None
  allowed={'image/png','image/jpeg','image/webp','image/gif','image/avif','video/mp4','video/webm','video/quicktime','audio/webm','audio/mp4','audio/mpeg','audio/ogg','audio/wav'}
  mime=mime if mime in allowed else 'application/octet-stream'
  name=Path(unquote(self.headers.get('X-File-Name','附件'))).name[:200]
  file_id=secrets.token_hex(16);path=ROOT/'data/files'/file_id
  try:
   # Bound stalled upstream reads; do not wait indefinitely for a missing body.
   if hasattr(self,'connection'):self.connection.settimeout(60)
   remaining=length
   if multipart:
    from email.parser import BytesParser
    from email.policy import default
    raw=self.rfile.read(length)
    if len(raw)!=length:raise ValueError('Incomplete multipart body')
    message=BytesParser(policy=default).parsebytes(b'Content-Type: '+self.headers['Content-Type'].encode('ascii')+b'\r\nMIME-Version: 1.0\r\n\r\n'+raw)
    parts=list(message.iter_parts())
    if len(parts)!=1 or parts[0].get_param('name',header='content-disposition')!='file':raise ValueError('Expected one file part')
    part=parts[0];payload=part.get_payload(decode=True)
    if payload is None or not 0<len(payload)<=25*1024*1024:raise ValueError('Invalid file size')
    mime=part.get_content_type();mime=mime if mime in allowed else 'application/octet-stream'
    name=Path(part.get_filename() or name).name[:200]
    state.update(received=len(payload),total=len(payload),updated=time.time())
    remaining=0
   elif length>25*1024*1024:raise ValueError('Invalid file size')
   with path.open('wb') as f:
    if payload is not None:f.write(payload)
    while remaining:
     chunk=self.rfile.read(min(65536,remaining))
     if not chunk:raise ValueError('Incomplete upload')
     f.write(chunk);remaining-=len(chunk);state.update(received=length-remaining,updated=time.time())
   state.update(state='saving',updated=time.time())
   if self.path=='/api/upload-check':
    digest=hashlib.sha256(path.read_bytes()).hexdigest();size=path.stat().st_size;path.unlink()
    state.update(state='complete',updated=time.time())
    return self.reply({'ok':True,'received':size,'sha256':digest,'diagnostic':True})
   with database() as con:con.execute('INSERT INTO messages(user,text,file,name,mime,ts) VALUES(?,?,?,?,?,?)',(u,'',file_id,name,mime,time.time()))
  except Exception as error:
   path.unlink(missing_ok=True)
   state.update(state='failed',updated=time.time())
   print(f'upload_failed {upload_id or "legacy"} {type(error).__name__} received={state["received"]} expected={length}',flush=True)
   return self.reply({'error':'上传未完成，请重试'},400)
  state.update(state='complete',file=file_id,updated=time.time())
  return self.reply({'ok':True,'file':file_id})
 def translate_path(self,path):
  decoded=unquote(urlsplit(path).path)
  target=(ROOT/decoded.lstrip('/')).resolve()
  allowed=[(ROOT/'public').resolve()] if decoded.startswith('/public/') else [(ROOT/'data/files').resolve()] if decoded.startswith('/data/files/') else []
  if '\\' in decoded or not any(target.is_relative_to(p) for p in allowed):
   return str(ROOT/'public/__not_found__')
  return str(target)
 def list_directory(self,path):
  self.send_error(404);return None
 def do_HEAD(self):
  self.send_error(405)
 def reply(self,obj,status=200):
  body=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
 def user(self):
  cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''))
  token=cookie['session'].value if 'session' in cookie else ''
  if token and session_expiry.get(token,0)<time.time():
   sessions.pop(token,None);session_expiry.pop(token,None)
  return sessions.get(token)
 def do_GET(self):
  if urlsplit(self.path).path=='/api/upload-status':
   u=self.user()
   if not u:return self.reply({'error':'请先登录'},401)
   from urllib.parse import parse_qs
   upload_id=parse_qs(urlsplit(self.path).query).get('id',[''])[0]
   return self.reply(upload_states.get((u,upload_id),{'state':'waiting'}))
  if self.path=='/api/health':return self.reply({'ok':True,'mode':os.environ.get('CHAT_MODE','private-network')})
  if self.path=='/api/me':
   u=self.user()
   if not u:return self.reply({'error':'请先登录'},401)
   presence[u]=time.time();peer=next(x for x in codes if x!=u)
   return self.reply({'user':u,'peer':peer,'peerOnline':time.time()-presence.get(peer,0)<15,'signalCursor':signals[-1]['id'] if signals else 0})
  if self.path.startswith('/api/rtc'):
   u=self.user()
   if not u:return self.reply({'error':'请先登录'},401)
   if self.path=='/api/rtc-config':
    secret_path=ROOT/'data/turn-secret'
    if secret_path.exists():
     username=f'{int(time.time())+3600}:{u}'
     credential=base64.b64encode(hmac.new(secret_path.read_bytes().strip(),username.encode(),hashlib.sha1).digest()).decode()
     host=os.environ.get('TURN_HOST','165.154.159.162')
     return self.reply({'iceServers':[{'urls':f'stun:{host}:3478'},{'urls':[f'turn:{host}:3478?transport=udp',f'turn:{host}:3478?transport=tcp'],'username':username,'credential':credential}], 'iceTransportPolicy':'relay' if os.environ.get('CHAT_FORCE_RELAY')=='1' else 'all'})
    p=ROOT/'data/ice.json'
    return self.reply(json.loads(p.read_text()) if p.exists() else {'iceServers':[]})
   from urllib.parse import urlparse,parse_qs
   try:after=int(parse_qs(urlparse(self.path).query).get('after',['0'])[0])
   except ValueError:return self.reply({'error':'无效游标'},400)
   with signal_lock: result=[s for s in signals if s['to']==u and s['id']>after and s['ts']>time.time()-90]
   return self.reply(result)
  if self.path.startswith('/api/messages'):
   if not self.user(): return self.reply({'error':'请先登录'},401)
   with database() as con:
    con.row_factory=sqlite3.Row; rows=con.execute('SELECT * FROM (SELECT * FROM messages ORDER BY id DESC LIMIT 500) ORDER BY id').fetchall()
   return self.reply([dict(r) for r in rows])
  if self.path.startswith('/files/'):
   if not self.user(): return self.reply({'error':'请先登录'},401)
   import re
   if not re.fullmatch(r'/files/[a-f0-9]{32}',self.path):return self.reply({'error':'附件不存在'},404)
   return self.send_attachment(self.path.rsplit('/',1)[1])
  elif self.path=='/': self.path='/public/index.html'
  elif not self.path.startswith('/public/'): return self.reply({'error':'不存在'},404)
  return super().do_GET()
 def send_attachment(self,file_id):
  path=ROOT/'data/files'/file_id
  if not path.is_file():return self.reply({'error':'附件不存在'},404)
  size=path.stat().st_size;start=0;end=size-1;status=200
  value=self.headers.get('Range')
  if value:
   import re
   match=re.fullmatch(r'bytes=(\d*)-(\d*)',value)
   try:
    if not match or not any(match.groups()):raise ValueError()
    a,b=match.groups()
    if a:start=int(a);end=min(int(b),end) if b else end
    else:start=max(0,size-int(b))
    if start>end or start>=size:raise ValueError()
   except ValueError:
    self.send_response(416);self.send_header('Content-Range',f'bytes */{size}');self.end_headers();return
   status=206
  self.send_response(status);self.send_header('Content-Type',self.guess_type(path));self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(max(0,end-start+1)))
  if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
  self.end_headers()
  with path.open('rb') as f:
   f.seek(start);remaining=end-start+1
   while remaining>0:
    chunk=f.read(min(65536,remaining))
    if not chunk:break
    self.wfile.write(chunk);remaining-=len(chunk)
 def do_POST(self):
  try:
   origin=self.headers.get('Origin')
   if origin and urlsplit(origin).netloc!=self.headers.get('Host'):return self.reply({'error':'来源无效'},403)
   length=int(self.headers.get('Content-Length',0))
   if self.path in ('/api/upload','/api/upload-check'):return self.upload_file(length)
   if not 0<length<=36*1024*1024:return self.reply({'error':'请求大小无效'},413)
   body=json.loads(self.rfile.read(length))
   if not isinstance(body,dict):return self.reply({'error':'请求无效'},400)
   if self.path=='/api/login':
    ip=self.headers.get('X-Real-IP',self.client_address[0]) if self.client_address[0] in ('127.0.0.1','::1') else self.client_address[0]
    attempts=[t for t in login_attempts.get(ip,[]) if t>time.time()-60]
    login_attempts[ip]=attempts
    if len(attempts)>=10:return self.reply({'error':'尝试过多，请一分钟后重试'},429)
    u=body.get('user');code=body.get('code','')
    if not isinstance(code,str) or u not in codes or not secrets.compare_digest(codes[u],code):
     attempts.append(time.time());return self.reply({'error':'登录码不正确'},403)
    token=secrets.token_hex(32);sessions[token]=u;session_expiry[token]=time.time()+7*86400;presence[u]=time.time()
    secure='; Secure' if os.environ.get('CHAT_SECURE_COOKIE')=='1' else ''
    self.send_response(200);self.send_header('Set-Cookie',f'session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800{secure}');self.end_headers();return
   u=self.user()
   if not u:return self.reply({'error':'请先登录'},401)
   if self.path=='/api/logout':
    cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''));token=cookie['session'].value;sessions.pop(token,None);session_expiry.pop(token,None)
    self.send_response(200);self.send_header('Set-Cookie','session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/');self.end_headers();return
   if self.path=='/api/rtc':
    if not isinstance(body.get('callId'),str) or not 1<=len(body['callId'])<=100:return self.reply({'error':'无效通话标识'},400)
    if body.get('type') not in ['offer','answer','ice','end']:return self.reply({'error':'无效信令'},400)
    peer=next(x for x in codes if x!=u)
    with signal_lock:
     signals.append({'id':signals[-1]['id']+1 if signals else 1,'to':peer,'ts':time.time(),'payload':body})
     if len(signals)>2000:del signals[:1000]
    return self.reply({'ok':True})
   if self.path!='/api/send':return self.reply({'error':'不存在'},404)
   text=str(body.get('text',''))[:4000];file='';name='';mime=''
   if body.get('data'):
    raw=base64.b64decode(body['data'],validate=True)
    if len(raw)>25*1024*1024:return self.reply({'error':'文件不能超过25MB'},413)
    name=Path(str(body.get('name','附件'))).name[:200];mime=str(body.get('mime','application/octet-stream'))
    allowed={'image/png','image/jpeg','image/webp','image/gif','image/avif','video/mp4','video/webm','video/quicktime','audio/webm','audio/mp4','audio/mpeg','audio/ogg','audio/wav'}
    mime=mime.split(';')[0].strip().lower();mime=mime if mime in allowed else 'application/octet-stream'
    file=secrets.token_hex(16);(ROOT/'data/files'/file).write_bytes(raw)
   if not text and not file:return self.reply({'error':'消息为空'},400)
   with database() as con:con.execute('INSERT INTO messages(user,text,file,name,mime,ts) VALUES(?,?,?,?,?,?)',(u,text,file,name,mime,time.time()))
   self.reply({'ok':True})
  except Exception: self.reply({'error':'请求无效'},400)
 def end_headers(self):
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Content-Type-Options','nosniff');super().end_headers()
 def guess_type(self,path):
  if Path(path).parent.resolve()==(ROOT/'data/files').resolve():
   with database() as con:r=con.execute('SELECT mime FROM messages WHERE file=?',(Path(path).name,)).fetchone()
   return r[0] if r and r[0].split('/')[0] in ('image','video','audio') and r[0]!='image/svg+xml' else 'application/octet-stream'
  return super().guess_type(path)
if __name__=='__main__':
 print('爱心粑粑柑已启动。登录码保存在data/codes.json，请仅私下交给本人。',flush=True)
 ThreadingHTTPServer((os.environ.get('CHAT_HOST','127.0.0.1'),int(os.environ.get('CHAT_PORT','8080'))),Handler).serve_forever()
