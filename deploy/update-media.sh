#!/usr/bin/env bash
set -euo pipefail
APP=/opt/heart-citrus/app
cd "$APP"
BACKUP="/opt/heart-citrus/before-media-$(date +%Y%m%d-%H%M%S).tar.gz"
tar -czf "$BACKUP" server.py public
chmod 600 "$BACKUP"
git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch --depth 1 origin main
git archive FETCH_HEAD server.py public tests | tar -x
python3 -m py_compile server.py
python3 tests/test_upload.py
sudo systemctl restart heart-citrus
python3 - <<'PY'
import time,urllib.request
for attempt in range(10):
 try:
  assert urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=2).status==200
  print('MEDIA_UPDATE_READY - refresh the mobile chat page');break
 except Exception:
  if attempt==9:raise
  time.sleep(1)
PY
