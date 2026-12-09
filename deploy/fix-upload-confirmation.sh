#!/usr/bin/env bash
set -euo pipefail
cd /opt/heart-citrus/app
printf '\n=== Upload diagnostic (no account codes or message content) ===\n'
df -h /opt/heart-citrus
sudo systemctl is-active heart-citrus nginx
sudo journalctl -u heart-citrus --since '20 minutes ago' --no-pager | grep -E 'upload_failed|PermissionError|OperationalError|timed out|POST /api/upload' | tail -n 15 || true
BACKUP="/opt/heart-citrus/upload-ack-$(date +%Y%m%d-%H%M%S).tar.gz"
tar -czf "$BACKUP" server.py public
chmod 600 "$BACKUP"
git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch --depth 1 origin main
git archive FETCH_HEAD server.py public tests | tar -x
python3 -m py_compile server.py
python3 tests/test_upload.py
sudo cp /etc/nginx/conf.d/heart-citrus-download.conf /etc/nginx/conf.d/heart-citrus-download.conf.before-ack
sudo python3 - <<'PY'
from pathlib import Path
p=Path('/etc/nginx/conf.d/heart-citrus-download.conf');s=p.read_text()
if ' location = /api/upload {' not in s:
 block=''' location = /api/upload {
  client_body_timeout 120s;
  proxy_request_buffering off;
  proxy_http_version 1.1;
  proxy_set_header Connection close;
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP $remote_addr;
  proxy_read_timeout 600s;
  proxy_send_timeout 120s;
  proxy_pass http://127.0.0.1:8080;
 }
'''
 s=s.replace(' location = /api/login {',block+' location = /api/login {')
 p.write_text(s)
PY
if ! sudo nginx -t; then
 sudo cp /etc/nginx/conf.d/heart-citrus-download.conf.before-ack /etc/nginx/conf.d/heart-citrus-download.conf
 echo 'Nginx configuration restored; did not reload.'
 exit 1
fi
sudo systemctl restart heart-citrus
sudo systemctl reload nginx
python3 - <<'PY'
import time,urllib.request
for attempt in range(10):
 try:
  assert urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=2).status==200
  print('UPLOAD_CONFIRMATION_READY - refresh and log in again');break
 except Exception:
  if attempt==9:raise
  time.sleep(1)
PY
