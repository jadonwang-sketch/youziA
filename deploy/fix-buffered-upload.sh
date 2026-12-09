#!/usr/bin/env bash
set -euo pipefail
cd /opt/heart-citrus/app
BACKUP="/opt/heart-citrus/before-buffered-upload-$(date +%Y%m%d-%H%M%S).tar.gz"
tar -czf "$BACKUP" server.py public
chmod 600 "$BACKUP"
git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch --depth 1 origin main
git archive FETCH_HEAD server.py public tests deploy/probe_upload.py | tar -x
python3 -m py_compile server.py
python3 tests/test_upload.py
CONFIG=/etc/nginx/conf.d/heart-citrus-download.conf
sudo cp "$CONFIG" "$CONFIG.before-buffered"
sudo python3 - <<'PY'
from pathlib import Path
p=Path('/etc/nginx/conf.d/heart-citrus-download.conf');s=p.read_text()
s=s.replace('proxy_request_buffering off;','proxy_request_buffering on;').replace('proxy_http_version 1.1;','proxy_http_version 1.0;')
p.write_text(s)
PY
if ! sudo nginx -t; then
 sudo cp "$CONFIG.before-buffered" "$CONFIG"
 exit 1
fi
sudo systemctl restart heart-citrus
sudo systemctl reload nginx
sleep 1
python3 deploy/probe_upload.py
printf '\nBUFFERED_UPLOAD_READY - refresh and log in again. Test one small photo.\n'
