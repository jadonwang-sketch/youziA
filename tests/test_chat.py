"""Isolated integration checks; never write to the real chat database."""
import base64, http.client, json, shutil, sqlite3, sys, tempfile, threading, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

class ChatTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();cls.oldroot=server.ROOT;cls.oldcodes=server.codes
  server.ROOT=Path(cls.temp.name);(server.ROOT/'data/files').mkdir(parents=True)
  shutil.copytree(cls.oldroot/'public',server.ROOT/'public')
  server.codes={'哆啦A梦':'test-a','细心的柚子':'test-b'};server.sessions.clear();server.session_expiry.clear();server.login_attempts.clear();server.signals.clear()
  with server.database() as c:c.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY,user TEXT,text TEXT,file TEXT,name TEXT,mime TEXT,ts REAL)')
  cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);cls.port=cls.http.server_port
  cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
 @classmethod
 def tearDownClass(cls):
  cls.http.shutdown();cls.http.server_close();cls.thread.join();server.ROOT=cls.oldroot;server.codes=cls.oldcodes;server.sessions.clear();server.session_expiry.clear();server.login_attempts.clear();server.signals.clear();cls.temp.cleanup()
 def request(self,path,body=None,cookie=None,extra=None):
  c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=5);headers={'Cookie':cookie} if cookie else {}
  headers.update(extra or {})
  c.request('GET' if body is None else 'POST',path,body=None if body is None else body if isinstance(body,bytes) else json.dumps(body),headers=headers)
  r=c.getresponse();status=r.status;headers=dict(r.getheaders());data=r.read();c.close();return status,headers,data
 def login(self,user='哆啦A梦',code='test-a'):
  status,headers,_=self.request('/api/login',{'user':user,'code':code});self.assertEqual(status,200);return headers['Set-Cookie'].split(';')[0]
 def test_unauthorized(self):
  for path in ['/api/messages','/api/me','/api/rtc','/files/'+'a'*32]:self.assertEqual(self.request(path)[0],401)
 def test_identity_logout(self):
  cookie=self.login();self.assertEqual(json.loads(self.request('/api/me',cookie='extra=1; '+cookie)[2])['user'],'哆啦A梦')
  self.assertEqual(self.request('/api/logout',{},cookie)[0],200);self.assertEqual(self.request('/api/me',cookie=cookie)[0],401)
 def test_bad_login(self):self.assertEqual(self.request('/api/login',{'user':'哆啦A梦','code':'wrong'})[0],403)
 def test_message_attachment(self):
  a=self.login();b=self.login('细心的柚子','test-b')
  self.assertEqual(self.request('/api/send',{'text':'你好，柚子'},a)[0],200)
  raw=b'private attachment';self.assertEqual(self.request('/api/send',{'data':base64.b64encode(raw).decode(),'name':'test.txt','mime':'text/html'},a)[0],200)
  messages=json.loads(self.request('/api/messages',cookie=b)[2]);self.assertEqual(messages[-2]['text'],'你好，柚子')
  status,headers,data=self.request('/files/'+messages[-1]['file'],cookie=b);self.assertEqual(data,raw);self.assertEqual(headers['Content-Type'],'application/octet-stream')
  status,headers,data=self.request('/files/'+messages[-1]['file'],cookie=b,extra={'Range':'bytes=0-6'});self.assertEqual(status,206);self.assertEqual(data,raw[:7])
  self.assertEqual(self.request('/public/../data/files/'+messages[-1]['file'])[0],404)
 def test_traversal(self):
  a=self.login()
  for path in ['/public/../data/codes.json','/public/%2e%2e/data/chat.db','/files/../codes.json','/public/..%5cdata/codes.json']:
   self.assertEqual(self.request(path,cookie=a)[0],404,path)
 def test_signal_isolation(self):
  a=self.login();b=self.login('细心的柚子','test-b');body={'type':'offer','callId':'unit-test','sdp':{'type':'offer','sdp':'test'}}
  self.assertEqual(self.request('/api/rtc',body,a)[0],200)
  self.assertTrue(any(x['payload']['callId']=='unit-test' for x in json.loads(self.request('/api/rtc',cookie=b)[2])))
  self.assertFalse(any(x['payload']['callId']=='unit-test' for x in json.loads(self.request('/api/rtc',cookie=a)[2])))
  self.assertEqual(self.request('/api/rtc?after=bad',cookie=b)[0],400)
 def test_empty_message(self):self.assertEqual(self.request('/api/send',{},self.login())[0],400)
 def test_origin_rejected(self):
  self.assertEqual(self.request('/api/login',{'user':'哆啦A梦','code':'test-a'},extra={'Origin':'https://evil.example'})[0],403)
 def test_expired_session(self):
  cookie=self.login();token=cookie.split('=',1)[1];server.session_expiry[token]=0
  self.assertEqual(self.request('/api/me',cookie=cookie)[0],401)
 def test_turn_credentials(self):
  import hmac,hashlib
  p=server.ROOT/'data/turn-secret';p.write_text('unit-secret')
  try:
   cookie=self.login();data=json.loads(self.request('/api/rtc-config',cookie=cookie)[2]);turn=data['iceServers'][1]
   expected=base64.b64encode(hmac.new(b'unit-secret',turn['username'].encode(),hashlib.sha1).digest()).decode()
   self.assertEqual(turn['credential'],expected);self.assertNotIn('unit-secret',json.dumps(data))
  finally:p.unlink()
 def test_multipart_over_real_http(self):
  import hashlib
  cookie=self.login();raw=b'\x00\xffraw-video-data'*(16*1024)
  body=b'--upload-boundary\r\nContent-Disposition: form-data; name="file"; filename="probe.bin"\r\nContent-Type: application/octet-stream\r\n\r\n'+raw+b'\r\n--upload-boundary--\r\n'
  status,_,data=self.request('/api/upload-check',body,cookie,{'Content-Type':'multipart/form-data; boundary=upload-boundary'})
  result=json.loads(data);self.assertEqual(status,200);self.assertEqual(result['received'],len(raw));self.assertEqual(result['sha256'],hashlib.sha256(raw).hexdigest())
 def test_assets(self):
  for p in ['/','/public/icon.svg','/public/garden.png','/public/sky.png','/public/calls.js']:self.assertEqual(self.request(p)[0],200)
if __name__=='__main__':unittest.main()
