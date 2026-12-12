# BiUH Campus Hub v1.3.1

Windows x64 • 首次公开发行 • First public release

独立学生项目，未获校方或服务商官方背书。请参阅随附的 DISCLAIMER.md、LICENSE 和 SECURITY.md。

This independent student project has no official endorsement. See the accompanying DISCLAIMER.md, LICENSE and SECURITY.md for the project notice, license and private reporting channel.

## 许可与源码 · License and source

仅限非商业使用，允许修改和再分发，禁止闭源衍生版本。分发、部署、提供服务或超出本地开发测试范围使用衍生作品时，须按相同许可公开完整对应源码。随包的 `Source.zip` 含本次构建对应的项目源码。请参阅 LICENSE、LICENSE.zh-CN.md 和 NOTICE.txt。

Builds carrying this notice permit noncommercial modification and redistribution under the same terms. Commercial use and closed-source derivatives are prohibited. Publish complete source when distributing, deploying, hosting or using a derivative beyond local development and testing. See LICENSE and NOTICE.txt. The included `Source.zip` contains the project source for this build.

## 使用方法

1. 将整个 ZIP 解压到个人可写目录，保留 EXE 旁的 _internal 文件夹。双击 BiUH Campus Hub.exe。无需安装 Python。系统须有 Microsoft Edge WebView2 Runtime。此版本未签名，解压前请核对 SHA256SUMS.txt。
2. 在设置中验证并保存自己的校园账号。校园打印仅在校内可用，默认直连。Canvas 待办需要单独填写自己的 API Token。保存的凭据由 Windows 凭据管理器保管，切勿分享密码或 Token。批准打印可能立即扣费或出纸。
3. 在确认使用宿舍有线网络时，可运行 Confirm Dorm Ethernet.cmd，经确认仅在本机绑定当前网卡及网关，然后重启客户端。无线网络由 Windows 管理。
4. 网络恢复默认关闭。只有同意学校使用守则、保存校园账号并主动启用后才会尝试认证。便携版在应用进程内监控，退出后结束。静默启动可将应用保留在系统托盘。已有原计划任务的机器请继续使用接管该任务的安装目录，避免运行两个监控程序。

## Getting started

Extract the entire ZIP into a writable user folder. Keep _internal alongside BiUH Campus Hub.exe. Launch the EXE directly. Requires Windows x64 and Microsoft Edge WebView2 Runtime. No Python installation is needed. This build is unsigned.

Use your own verified campus account for campus printing and optional recovery. Canvas assignments use a separate personal API token. Print approval can incur a charge. Windows Credential Manager entries are shared by copies running under the same Windows account. On a confirmed dormitory Ethernet connection only, use Confirm Dorm Ethernet.cmd and relaunch the app. Windows handles Wi-Fi association.

## Features and field limits

- Dashboard, campus network checks, PaperCut upload and individual queue controls, read-only Canvas tasks, and settings in four languages.
- Adjustable check interval, light and dark modes, custom RGB, tray startup and shortcuts.
- The portable edition runs monitoring inside the app. It never registers a scheduled task on launch. Existing task migration is a separate, authorized source installation option.
- Wired online access and BiUH-Student identification verified. Automatic recovery on natural session expiry still requires field verification. No physical print release was tested.
- Verify the ZIP against SHA256SUMS.txt before extraction. The Windows executable supports --self-test to open a temporary test window with empty credentials and close it automatically.
