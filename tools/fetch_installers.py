"""Fetch original installers and verify upstream SHA-256 before publishing manifest."""
import concurrent.futures,hashlib,json,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'download-site'
VERSION='1.106.4'
PACKAGES={'android':f'tailscale-android-universal-{VERSION}.apk','windows':f'tailscale-setup-full-{VERSION}.exe'}
def fetch(item):
 device,name=item;url='https://dl.tailscale.com/stable/'+name
 expected=urllib.request.urlopen(url+'.sha256',timeout=30).read().decode().split()[0].lower()
 if len(expected)!=64:raise ValueError('Invalid upstream checksum')
 target=ROOT/'files'/name;part=target.with_suffix(target.suffix+'.part');h=hashlib.sha256()
 try:
  with urllib.request.urlopen(url,timeout=30) as r,part.open('wb') as f:
   while chunk:=r.read(1024*1024):f.write(chunk);h.update(chunk)
  if h.hexdigest()!=expected:raise ValueError('Checksum mismatch: '+name)
  part.replace(target)
 finally:
  if part.exists():part.unlink()
 print('VERIFIED',device,target.stat().st_size,flush=True)
 return device,{'version':VERSION,'url':'files/'+name,'source':url,'sha256':expected,'size':target.stat().st_size}
if __name__=='__main__':
 (ROOT/'files').mkdir(exist_ok=True,parents=True)
 path=ROOT/'downloads.json';data=json.loads(path.read_text(encoding='utf-8-sig'));errors=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
  jobs=[pool.submit(fetch,item) for item in PACKAGES.items()]
  for job in concurrent.futures.as_completed(jobs):
   try:
    device,info=job.result();data['packages'][device]=info
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(path)
   except Exception as e:errors.append(str(e));print('FAILED',str(e),flush=True)
 print('Manifest saved; installers are not executed.')
 if errors:raise SystemExit(1)
