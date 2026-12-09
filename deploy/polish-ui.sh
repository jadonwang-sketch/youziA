#!/usr/bin/env bash
set -euo pipefail
cd /opt/heart-citrus/app
git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 fetch --depth 1 origin main
git show FETCH_HEAD:public/warm.css > public/warm.css.tmp
mv public/warm.css.tmp public/warm.css
cp public/index.html "/opt/heart-citrus/ui-before-$(date +%Y%m%d-%H%M%S).html"
python3 - <<'PY'
from pathlib import Path
p=Path('public/index.html');s=p.read_text(encoding='utf-8-sig')
if '/public/warm.css' not in s:
 s=s.replace('</style>','</style><link rel="stylesheet" href="/public/warm.css?v=20261209">',1)
p.write_text(s,encoding='utf-8')
print('WARM_UI_READY - close and reopen the chat page. No restart or logout required.')
PY
