"""Compare authenticated upload parsing locally and through Nginx, without chat messages."""
import hashlib,http.client,json,secrets,socket,ssl,time
from pathlib import Path
IP='165.154.159.162'
class LocalTLS(http.client.HTTPSConnection):
 def connect(self):
  self.sock=self._context.wrap_socket(socket.create_connection(('127.0.0.1',443),self.timeout),server_hostname=self.host)
def connection(tls=False):return LocalTLS(IP,timeout=20) if tls else http.client.HTTPConnection('127.0.0.1',8080,timeout=20)
def request(path,body,headers,tls=False):
 c=connection(tls);started=time.monotonic()
 try:
  c.request('POST',path,body=body,headers=headers);r=c.getresponse();data=r.read();return r.status,dict(r.getheaders()),data,time.monotonic()-started
 finally:c.close()
if __name__=='__main__':
 codes=json.loads((Path('/opt/heart-citrus/app/data/codes.json')).read_text());user=next(iter(codes))
 status,headers,data,_=request('/api/login',json.dumps({'user':user,'code':codes[user]}).encode(),{'Content-Type':'application/json'})
 if status!=200:raise SystemExit('PROBE_LOGIN_FAILED HTTP '+str(status))
 cookie=headers['Set-Cookie'].split(';')[0]
 raw=secrets.token_bytes(200*1024);expected=hashlib.sha256(raw).hexdigest()
 boundary='citrus-'+secrets.token_hex(8)
 body=('--'+boundary+'\r\nContent-Disposition: form-data; name="file"; filename="probe.bin"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+raw+('\r\n--'+boundary+'--\r\n').encode()
 try:
  for tls,label in [(False,'LOCAL_BACKEND'),(True,'NGINX_HTTPS')]:
   try:
    status,_,data,elapsed=request('/api/upload-check',body,{'Cookie':cookie,'Content-Type':'multipart/form-data; boundary='+boundary,'X-Upload-ID':secrets.token_hex(16)},tls)
    result=json.loads(data)
    if status!=200 or result.get('sha256')!=expected:raise ValueError('HTTP '+str(status)+' payload mismatch')
    print(label,'PASS',result['received'],'bytes',round(elapsed,3),'seconds')
   except Exception as e:print(label,'FAILED',type(e).__name__);raise
 finally:request('/api/logout',b'{}',{'Cookie':cookie,'Content-Type':'application/json'})
 print('NO_CHAT_MESSAGES_CREATED')
