# 爱心粑粑柑 · 香港服务器直连版

两位固定用户：哆啦A梦、细心的柚子。手机通过可信HTTPS网址聊天，不需要安装Tailscale。支持文字、图片、视频、语音、25MB以内文件、抱抱动画与WebRTC通话。

## 当前部署状态

第一阶段下载站和本机聊天后台已在香港服务器启动。第二阶段公网聊天、IP证书、自动续期和TURN中继脚本已准备，尚待服务器执行及真实手机验收。

- 预期聊天地址：https://165.154.159.162/ （执行第二阶段且证书验证成功后使用）
- 预期可选软件下载页：https://165.154.159.162/install/ （Tailscale不是前置要求）
- 开发及本机试用：python server.py，打开 http://localhost:8080

## 第二阶段

在已完成stage1的服务器以ubuntu运行deploy/stage2.sh。脚本备份代码、保留data与下载文件、安装Certbot和coturn、申请Let's Encrypt短期IP证书，然后才启用443聊天代理。申请时由使用者亲自阅读并接受CA条款，不自动代答。无需购买域名，但依赖CA验证可达和后续自动续期。

云防火墙需要TCP 80/443/3478、UDP 3478及49160–49200。脚本不关闭防火墙，不开放8080。TURN目前提供UDP/TCP接入、UDP媒体中继；极严格网络封锁UDP时可能仍不通，未配置TURN TLS 443。

IP证书有效期短，设置每小时检查续期。务必检查systemctl list-timers citrus-cert-renew.timer以及续期日志。HTTPS、ICE中继与两部手机跨网实拨通过前不视为部署完成。

## 登录与数据

data/codes.json保存两个用户的登录码，请仅私下给本人。data/chat.db保存消息，data/files保存附件，data/turn-secret保存中继密钥。全部排除Git提交，备份整个data目录。服务器重启后需重新登录；会话最长7天。

本版不是端到端加密聊天，服务器管理员可以访问聊天数据。网页关闭、锁屏或后台冻结时没有离线来电推送。显示最近500条消息。

## 验证

python tests/test_chat.py：11项隔离HTTP联调通过，覆盖登录、退出、会话过期、跨站请求拒绝、文字和附件读取、Range请求、路径保护、通话信令隔离及TURN临时凭据。尚未完成公网浏览器视觉验收和真实手机通话验收。

项目：https://github.com/jadonwang-sketch/youziA
