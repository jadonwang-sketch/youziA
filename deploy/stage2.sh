#!/usr/bin/env bash
set -euo pipefail
APP=/opt/heart-citrus/app
[ -d "$APP/.git" ] || { echo 'Stage 1 is missing.'; exit 1; }
sudo -n true
cd "$APP"
BACKUP="/opt/heart-citrus/pre-public-$(date +%Y%m%d-%H%M%S).tar.gz"
tar -czf "$BACKUP" server.py public deploy download-site/index.html
chmod 600 "$BACKUP"
git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch --depth 1 origin main
git archive FETCH_HEAD server.py public deploy download-site/index.html | tar -x
python3 -m py_compile server.py deploy/render_public.py
sudo apt-get update
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y python3-venv coturn
sudo python3 -m venv /opt/heart-citrus/certbot
sudo /opt/heart-citrus/certbot/bin/pip install 'certbot>=5.4,<6'
sudo install -d -m 755 /var/www/citrus-acme/.well-known/acme-challenge
# Keep the currently working downloads site while enabling certificate validation.
sudo cp -n /etc/nginx/conf.d/heart-citrus-download.conf /etc/nginx/conf.d/heart-citrus-download.conf.stage1-backup || true
sudo tee /etc/nginx/conf.d/heart-citrus-download.conf >/dev/null <<'EOF'
server {
 listen 80;
 server_name 165.154.159.162;
 root /opt/heart-citrus/app/download-site;
 index index.html;
 location /.well-known/acme-challenge/ { root /var/www/citrus-acme; }
 location / { try_files $uri $uri/ =404; }
}
EOF
sudo nginx -t
sudo systemctl reload nginx
printf '\nCertbot may ask you to review and accept the certificate authority terms. Read and answer yourself.\n'
sudo /opt/heart-citrus/certbot/bin/certbot certonly --webroot -w /var/www/citrus-acme --ip-address 165.154.159.162 --preferred-profile shortlived --cert-name 165.154.159.162 --register-unsafely-without-email
sudo python3 deploy/render_public.py
sudo install -d /etc/systemd/system/heart-citrus.service.d
sudo tee /etc/systemd/system/heart-citrus.service.d/public.conf >/dev/null <<'EOF'
[Service]
Environment=CHAT_MODE=public-server
Environment=CHAT_SECURE_COOKIE=1
Environment=TURN_HOST=165.154.159.162
EOF
sudo tee /etc/systemd/system/citrus-cert-renew.service >/dev/null <<'EOF'
[Unit]
Description=Renew short-lived IP certificate
[Service]
Type=oneshot
ExecStart=/opt/heart-citrus/certbot/bin/certbot renew --quiet --deploy-hook /usr/local/sbin/citrus-reload-tls
EOF
sudo tee /usr/local/sbin/citrus-reload-tls >/dev/null <<'EOF'
#!/bin/sh
set -e
/usr/sbin/nginx -t
/bin/systemctl reload nginx
EOF
sudo chmod 755 /usr/local/sbin/citrus-reload-tls
sudo tee /etc/systemd/system/citrus-cert-renew.timer >/dev/null <<'EOF'
[Unit]
Description=Check short-lived certificate every hour
[Timer]
OnBootSec=5min
OnUnitActiveSec=1h
RandomizedDelaySec=5min
Persistent=true
[Install]
WantedBy=timers.target
EOF
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl restart heart-citrus coturn
sudo systemctl reload nginx
sudo systemctl enable coturn citrus-cert-renew.timer
sudo systemctl start citrus-cert-renew.timer
python3 - <<'PY'
import urllib.request
assert urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=5).status==200
print('BACKEND_OK')
PY
printf '\nPUBLIC_STAGE_READY\nChat: https://165.154.159.162/\nOptional downloads: https://165.154.159.162/install/\nRequired cloud firewall: TCP 80,443,3478; UDP 3478,49160-49200. No firewall was disabled.\nAccount codes stay in /opt/heart-citrus/app/data/codes.json (do not share screenshots).\nTLS and real-device calls must still be verified.\n'
