$ErrorActionPreference = 'Stop'
$ts = Join-Path $env:ProgramFiles 'Tailscale/tailscale.exe'
if (!(Test-Path -LiteralPath $ts)) { throw '请先从 https://tailscale.com/download/windows 安装并登录 Tailscale。' }
& $ts serve --bg http://127.0.0.1:8080
if ($LASTEXITCODE -ne 0) { throw '配置未完成，请按 Tailscale 提示启用 HTTPS，完成后重试。' }
& $ts serve status
Read-Host '复制上方 HTTPS 地址给已加入私人网络的手机，按回车退出'
