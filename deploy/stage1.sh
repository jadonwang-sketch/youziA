#!/usr/bin/env bash
# Stage 1: public downloads only. Chat remains on loopback pending HTTPS.
set -euo pipefail
if [ "$(id -u)" -eq 0 ]; then echo 'Run as ubuntu, not root.'; exit 1; fi
sudo -n true
BASE=/opt/heart-citrus
if [ -e "$BASE" ]; then echo 'Existing deployment found; stopped without overwriting.'; exit 1; fi
sudo apt-get update
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y git nginx python3 ca-certificates
sudo install -d -m 755 -o "$(id -un)" -g "$(id -gn)" "$BASE"
git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 clone --depth 1 https://github.com/jadonwang-sketch/youziA.git "$BASE/app"
cd "$BASE/app"
python3 -m py_compile server.py
# Never enable package links before the corresponding verified file exists.
python3 - <<'PY'
import json
from pathlib import Path
p=Path('download-site/downloads.json');d=json.loads(p.read_text());d['packages']={};d['chatUrl']='';p.write_text(json.dumps(d),encoding='utf-8')
PY
sudo tee /etc/systemd/system/heart-citrus.service >/dev/null <<EOF
[Unit]
Description=Heart Citrus private chat backend
After=network.target
[Service]
Type=simple
User=$(id -un)
WorkingDirectory=$BASE/app
Environment=CHAT_HOST=127.0.0.1
Environment=CHAT_PORT=8080
ExecStart=/usr/bin/python3 $BASE/app/server.py
Restart=on-failure
RestartSec=3
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=$BASE/app
[Install]
WantedBy=multi-user.target
EOF
sudo tee /etc/nginx/conf.d/heart-citrus-download.conf >/dev/null <<'EOF'
server {
    listen 80;
    server_name 165.154.159.162;
    root /opt/heart-citrus/app/download-site;
    index index.html;
    autoindex off;
    add_header X-Content-Type-Options nosniff always;
    location = /downloads.json { add_header Cache-Control no-store; }
    location /files/ {
        types { application/vnd.android.package-archive apk; application/octet-stream exe; }
        default_type application/octet-stream;
        add_header Content-Disposition attachment;
        try_files $uri =404;
    }
    location / { try_files $uri $uri/ =404; }
}
EOF
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl enable --now heart-citrus
sudo systemctl reload nginx
python3 - <<'PY'
import urllib.request
r=urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=5)
assert r.status==200
print('CHAT_BACKEND_OK (loopback only)')
req=urllib.request.Request('http://127.0.0.1/',headers={'Host':'165.154.159.162'})
assert urllib.request.urlopen(req,timeout=5).status==200
print('DOWNLOAD_PAGE_OK')
PY
# Fetch in a managed job so a closed browser terminal does not interrupt downloads.
sudo tee /etc/systemd/system/heart-citrus-packages.service >/dev/null <<EOF
[Unit]
Description=Fetch and verify official Tailscale installers
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
User=$(id -un)
WorkingDirectory=$BASE/app
ExecStart=/usr/bin/python3 -u $BASE/app/tools/fetch_installers.py
NoNewPrivileges=true
PrivateTmp=true
EOF
sudo systemctl daemon-reload
sudo systemctl start --no-block heart-citrus-packages
printf '\nSTAGE1_READY\nDownload page: http://165.154.159.162/\nPackage status: sudo journalctl -u heart-citrus-packages -n 10 --no-pager\nChat is not publicly exposed. Configure trusted HTTPS before login/calls.\nIf external access fails, check cloud firewall TCP 80. No firewall was disabled.\n'
