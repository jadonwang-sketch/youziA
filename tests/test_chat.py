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
  server.codes={'哆啦A梦':'test-a','细心的柚子':'test-b'};server.sessions.clear();server.signals.clear()
  with server.database() as c:c.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY,user TEXT,text TEXT,file TEXT,name TEXT,mime TEXT,ts REAL)')
  cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);cls.port=cls.http.server_port
  cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
 @classmethod
 def tearDownClass(cls):
  cls.http.shutdown();cls.http.server_close();cls.thread.join();server.ROOT=cls.oldroot;server.codes=cls.oldcodes;server.sessions.clear();server.signals.clear();cls.temp.cleanup()
 def request(self,path,body=None,cookie=None):
  c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=5);headers={'Cookie':cookie} if cookie else {}
  c.request('GET' if body is None else 'POST',path,body=None if body is None else json.dumps(body),headers=headers)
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
  status,headers,data=self.request('/files/'+messages[-1]['file'],cookie=b);self.assertEqual(data,raw);self.assertEqual(headers['Content-type'],'application/octet-stream')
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
 def test_assets(self):
  for p in ['/','/public/icon.svg','/public/garden.png','/public/sky.png','/public/calls.js']:self.assertEqual(self.request(p)[0],200)
if __name__=='__main__':unittest.main()
