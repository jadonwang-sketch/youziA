# 爱心粑粑柑 · 私有组网试用版

两位固定用户：哆啦A梦、细心的柚子。支持文字、图片、视频、音频、25MB以内附件与抱抱动画；包含WebRTC语音视频通话初版。

## 手机安装入口（发给她这个页面即可）

第一次先安装Tailscale，完成私人网络邀请后，再打开聊天网址。

- **安卓手机下载**：[官方安装入口](https://tailscale.com/download/android)；没有Google Play可到[官方安装包页面](https://dl.tailscale.com/stable/)下载Android APK。
- **苹果手机下载**：[官方App Store入口](https://tailscale.com/download/ios)。
- **安装后怎么用**：阅读[给她的使用说明](给她的使用说明.md)。需要手动安装、登录并允许VPN连接，网页不能自动完成这些步骤。
- **聊天网址**：尚未生成，待家中电脑完成Tailscale登录和HTTPS配置后，私下发送。不要把登录码或邀请写进公开仓库。

GitHub是安装说明与代码入口，不是聊天服务器。国内不同运营商的访问与下载速度需要实际测试，无法保证始终直连。

## 开始使用

1. 查看「软件清单.md」，在电脑安装Python、Tailscale，在两部手机安装Tailscale并加入同一私人网络。
2. 双击「启动聊天.bat」，从电脑控制台获取两位用户各自登录码，私下交给本人。
3. 电脑先打开 http://localhost:8080 验证网页。
4. 管理员PowerShell执行「配置私人聊天入口.ps1」，按提示启用HTTPS。此操作需要Tailscale已登录。
5. 将输出的实际HTTPS地址发给她，按「给她的使用说明.md」使用。

服务器默认只监听127.0.0.1，通过Tailscale Serve提供私人HTTPS入口，不需要开放光猫端口。可用CHAT_PORT环境变量修改端口，但需同步修改Serve目标。

## 数据与限制

消息存于data/chat.db，附件存于data/files，登录码存于data/codes.json。备份整个data目录；不要上传GitHub。每1.8秒同步消息，显示最近500条。重启服务后重新登录。

网页关闭或被手机后台冻结时没有离线来电推送。本版是移动网页，未提供原生APK。组网首次仍需要安装与登录，不能仅发网址跳过组网。浏览器通话需要HTTPS、设备权限；WebRTC在组网下的媒体连接尚需两部手机跨网实测，必要时另设TURN。可通过data/ice.json提供实际iceServers配置，当前默认无外部ICE服务。

## 验证与状态

已通过Python和通话JavaScript语法检查，以及8项隔离HTTP联调（双账号、退出、消息、附件、路径保护、信令隔离和静态资源）。运行 python tests/test_chat.py 可复查。尚未完成手机实拨和浏览器完整验收。电脑尚未安装登录Tailscale，尚未生成私人聊天地址；项目仓库：https://github.com/jadonwang-sketch/youziA 。此项目为试用初版，不应直接开放到公网。

详见「私有组网部署.md」和「发布到GitHub.md」。
