"""Exercise binary upload handlers without opening sockets or touching real data."""
import io,json,sqlite3,sys,tempfile,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
class UploadTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=server.ROOT;server.ROOT=Path(self.tmp.name)
  (server.ROOT/'data/files').mkdir(parents=True)
  with server.database() as db:db.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY,user TEXT,text TEXT,file TEXT,name TEXT,mime TEXT,ts REAL)')
  server.sessions['upload-test']='哆啦A梦';server.session_expiry['upload-test']=time.time()+60
 def tearDown(self):
  server.upload_states.clear();server.sessions.pop('upload-test',None);server.session_expiry.pop('upload-test',None);server.ROOT=self.root;self.tmp.cleanup()
 def run_upload(self,data,mime='video/mp4',length=None,cookie=True):
  h=server.Handler.__new__(server.Handler);h.headers={'Content-Type':mime,'X-File-Name':'record.mp4','X-Upload-ID':'test-upload-1234'}
  if cookie:h.headers['Cookie']='session=upload-test'
  h.path='/api/upload';h.rfile=io.BytesIO(data);h.wfile=io.BytesIO();h.code=None;h.reply_headers={}
  h.send_response=lambda code:setattr(h,'code',code)
  h.send_header=lambda key,value:h.reply_headers.update({key:value})
  h.end_headers=lambda:None
  h.upload_file(len(data) if length is None else length)
  return h.code,json.loads(h.wfile.getvalue())
 def test_video_saved_as_playable_message(self):
  code,body=self.run_upload(b'video-data');self.assertEqual(code,200)
  self.assertEqual((server.ROOT/'data/files'/body['file']).read_bytes(),b'video-data')
  with server.database() as db:row=db.execute('SELECT user,mime FROM messages').fetchone()
  self.assertEqual(row,('哆啦A梦','video/mp4'))
  self.assertEqual(server.upload_states[('哆啦A梦','test-upload-1234')]['state'],'complete')
  self.assertEqual(server.upload_states[('哆啦A梦','test-upload-1234')]['received'],10)
 def test_audio_codec_normalized(self):
  self.assertEqual(self.run_upload(b'audio','audio/webm;codecs=opus')[0],200)
  with server.database() as db:self.assertEqual(db.execute('SELECT mime FROM messages').fetchone()[0],'audio/webm')
 def test_multipart_preserves_binary_exactly(self):
  raw=b'\x00\xffimage\r\nbytes\x80'
  body=b'--test-boundary\r\nContent-Disposition: form-data; name="file"; filename="camera.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'+raw+b'\r\n--test-boundary--\r\n'
  code,result=self.run_upload(body,'multipart/form-data; boundary=test-boundary')
  self.assertEqual(code,200);self.assertEqual((server.ROOT/'data/files'/result['file']).read_bytes(),raw)
  with server.database() as db:self.assertEqual(db.execute('SELECT mime FROM messages').fetchone()[0],'image/jpeg')
 def test_requires_auth(self):self.assertEqual(self.run_upload(b'video',cookie=False)[0],401)
 def test_rejects_oversize_before_read(self):self.assertEqual(self.run_upload(b'x',length=26*1024*1024)[0],413)
 def test_partial_upload_cleans_file_and_message(self):
  self.assertEqual(self.run_upload(b'partial',length=100)[0],400)
  self.assertEqual(server.upload_states[('哆啦A梦','test-upload-1234')]['state'],'failed')
  self.assertEqual(list((server.ROOT/'data/files').iterdir()),[])
  with server.database() as db:self.assertEqual(db.execute('SELECT count(*) FROM messages').fetchone()[0],0)
if __name__=='__main__':unittest.main()
