#!/usr/bin/env python3
"""Render public Nginx/TURN settings; never print TURN secrets."""
import json,os,secrets,shutil,socket,subprocess
from pathlib import Path
IP='165.154.159.162'
APP=Path('/opt/heart-citrus/app')
secret_path=APP/'data/turn-secret'
secret_path.parent.mkdir(exist_ok=True)
if not secret_path.exists():secret_path.write_text(secrets.token_hex(32))
secret_path.chmod(0o600)
secret=secret_path.read_text().strip()
local=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);local.connect(('1.1.1.1',80));private=local.getsockname()[0];local.close()
config=f'''listening-port=3478
listening-ip={private}
relay-ip={private}
external-ip={IP}/{private}
min-port=49160
max-port=49200
fingerprint
use-auth-secret
static-auth-secret={secret}
realm={IP}
server-name={IP}
stale-nonce=600
user-quota=4
total-quota=12
max-bps=1000000
no-cli
no-tls
no-dtls
no-multicast-peers
no-rfc5780
no-tcp-relay
denied-peer-ip=0.0.0.0-0.255.255.255
denied-peer-ip=10.0.0.0-10.255.255.255
denied-peer-ip=100.64.0.0-100.127.255.255
denied-peer-ip=127.0.0.0-127.255.255.255
denied-peer-ip=169.254.0.0-169.254.255.255
denied-peer-ip=172.16.0.0-172.31.255.255
denied-peer-ip=192.168.0.0-192.168.255.255
denied-peer-ip=224.0.0.0-255.255.255.255
denied-peer-ip=::1
denied-peer-ip=fc00::-fdff:ffff:ffff:ffff:ffff:ffff:ffff:ffff
denied-peer-ip=fe80::-febf:ffff:ffff:ffff:ffff:ffff:ffff:ffff
'''
Path('/etc/turnserver.conf').write_text(config);Path('/etc/turnserver.conf').chmod(0o640)
shutil.chown('/etc/turnserver.conf',user='root',group='turnserver')
subprocess.run(['chown','ubuntu:ubuntu',str(secret_path)],check=True)
nginx=r'''limit_req_zone $binary_remote_addr zone=citrus_login:10m rate=5r/m;
server {
 listen 80;
 server_name 165.154.159.162;
 location /.well-known/acme-challenge/ { root /var/www/citrus-acme; }
 location / { return 302 https://$host$request_uri; }
}
server {
 listen 443 ssl;
 server_name 165.154.159.162;
 ssl_certificate /etc/letsencrypt/live/165.154.159.162/fullchain.pem;
 ssl_certificate_key /etc/letsencrypt/live/165.154.159.162/privkey.pem;
 ssl_protocols TLSv1.2 TLSv1.3;
 client_max_body_size 36m;
 add_header X-Content-Type-Options nosniff always;
 add_header Referrer-Policy same-origin always;
 add_header Permissions-Policy "camera=(self), microphone=(self)" always;
 location = /api/upload {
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
 location = /api/login {
  limit_req zone=citrus_login burst=5 nodelay;
  limit_req_status 429;
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP $remote_addr;
  proxy_pass http://127.0.0.1:8080;
 }
 location /install/ {
  alias /opt/heart-citrus/app/download-site/;
  index index.html;
  autoindex off;
 }
 location / {
  proxy_set_header Host $host;
  proxy_set_header X-Real-IP $remote_addr;
  proxy_set_header X-Forwarded-Proto https;
  proxy_read_timeout 75s;
  proxy_pass http://127.0.0.1:8080;
 }
}
'''
Path('/etc/nginx/conf.d/heart-citrus-download.conf').write_text(nginx)
manifest=APP/'download-site/downloads.json'
d=json.loads(manifest.read_text());d['chatUrl']='https://'+IP;manifest.write_text(json.dumps(d,ensure_ascii=False,indent=2))
