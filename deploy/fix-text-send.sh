#!/usr/bin/env bash
set -euo pipefail
cd /opt/heart-citrus/app
backup="/opt/heart-citrus/text-fix-$(date +%Y%m%d-%H%M%S).html"
cp public/index.html "$backup"
chmod 600 "$backup"
git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch --depth 1 origin main
# Install the timeout/locking fix into whichever UI version is already deployed.
python3 - <<'PY'
import subprocess
from pathlib import Path
p=Path('public/index.html');old=p.read_text(encoding='utf-8-sig')
new=subprocess.check_output(['git','show','FETCH_HEAD:public/index.html']).decode('utf-8')
start=new.index('async function apiJson');end=new.index("$('form').onsubmit",start)
a=old.index('async function apiJson') if 'async function apiJson' in old else old.index('async function poll()')
b=old.index("$('form').onsubmit",a)
old=old[:a]+new[start:end]+old[b:]
if 'let polling=false;' not in old:old=old.replace('let seen=new Set();','let seen=new Set();let polling=false;')
p.write_text(old,encoding='utf-8')
print('TEXT_FIX_READY - refresh the mobile page; no service restart or logout required')
PY
