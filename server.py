import base64, hashlib, json, mimetypes, os, secrets, sqlite3, time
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
import threading
signal_lock=threading.Lock()
codes_path=ROOT/'data/codes.json'
if not codes_path.exists(): codes_path.write_text(json.dumps({u:secrets.token_hex(4) for u in ['哆啦A梦','细心的柚子']},ensure_ascii=False),encoding='utf-8')
codes=json.loads(codes_path.read_text(encoding='utf-8'))
class Handler(SimpleHTTPRequestHandler):
 def translate_path(self,path):
  decoded=unquote(urlsplit(path).path)
  target=(ROOT/decoded.lstrip('/')).resolve()
  allowed=[(ROOT/'public').resolve(),(ROOT/'data/files').resolve()]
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
  return sessions.get(cookie['session'].value) if 'session' in cookie else None
 def do_GET(self):
  if self.path=='/api/health':return self.reply({'ok':True,'mode':'private-network'})
  if self.path=='/api/me':
   u=self.user()
   if not u:return self.reply({'error':'请先登录'},401)
   presence[u]=time.time();peer=next(x for x in codes if x!=u)
   return self.reply({'user':u,'peer':peer,'peerOnline':time.time()-presence.get(peer,0)<15,'signalCursor':signals[-1]['id'] if signals else 0})
  if self.path.startswith('/api/rtc'):
   u=self.user()
   if not u:return self.reply({'error':'请先登录'},401)
   if self.path=='/api/rtc-config':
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
   self.path='/data'+self.path
  elif self.path=='/': self.path='/public/index.html'
  elif not self.path.startswith('/public/'): return self.reply({'error':'不存在'},404)
  return super().do_GET()
 def do_POST(self):
  try:
   length=int(self.headers.get('Content-Length',0))
   if length>40*1024*1024:return self.reply({'error':'文件不能超过25MB'},413)
   body=json.loads(self.rfile.read(length))
   if not isinstance(body,dict):return self.reply({'error':'请求无效'},400)
   if self.path=='/api/login':
    u=body.get('user');code=body.get('code','')
    if u not in codes or not secrets.compare_digest(codes[u],code):return self.reply({'error':'登录码不正确'},403)
    token=secrets.token_hex(32);sessions[token]=u;presence[u]=time.time();self.send_response(200);self.send_header('Set-Cookie',f'session={token}; HttpOnly; SameSite=Strict; Path=/');self.end_headers();return
   u=self.user()
   if not u:return self.reply({'error':'请先登录'},401)
   if self.path=='/api/logout':
    cookie=SimpleCookie();cookie.load(self.headers.get('Cookie',''));sessions.pop(cookie['session'].value,None)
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
 print('爱心粑粑柑：http://localhost:8080\n两位用户的登录码（请私下分别交给本人）：',codes,flush=True)
 ThreadingHTTPServer((os.environ.get('CHAT_HOST','127.0.0.1'),int(os.environ.get('CHAT_PORT','8080'))),Handler).serve_forever()
