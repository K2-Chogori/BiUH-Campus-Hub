# BiUH Campus Hub

[English](README.md) · **简体中文**

一款面向 BiUH 学生的 Windows 桌面客户端。你可以在同一个窗口检查校园网、管理 PaperCut 打印任务、查看 Canvas 待办。项目由学生独立开发，与校方及服务商无官方隶属关系。

[下载 Windows x64 版](https://github.com/K2-Chogori/BiUH-Campus-Hub/releases/latest) · [使用指南](docs/user/guide.zh-CN.md) · [开发文档](docs/development/README.md) · [私下反馈安全问题](SECURITY.md)

**v1.3.1 · 首次公开发行**　Windows 压缩包内含对应源码、中英文许可和启动自检功能。

## 三步开始使用

1. 从[发行页面](https://github.com/K2-Chogori/BiUH-Campus-Hub/releases/tag/v1.3.1)下载 **BiUH-Campus-Hub-v1.3.1-windows-x64.zip**。需要 Windows x64 和 Microsoft Edge WebView2 Runtime。便携版已包含 Python，程序尚未签名。
2. 完整解压到自己有写入权限的目录，保留与 EXE 同级的 `_internal` 文件夹，双击 **BiUH Campus Hub.exe**。
3. 打开**设置**。验证校园账号后可在校内打印，保存账号后还可选择启用网络恢复。查看待办需要单独填写你自己的 **Canvas API Token**。

## 功能与使用条件

| 页面 | 可以做什么 | 使用条件 |
| --- | --- | --- |
| 总览 | 查看各服务状态，投屏前隐藏个人信息 | 无需登录 |
| 打印 | 上传 PDF 或支持的图片、查看队列、单项取消或批准打印 | 校园网和已验证的校园账号 |
| 校园网 | 检查实际出口、调整检测间隔、选择是否自动恢复 | 检查无需登录。恢复需要保存账号并同意使用守则 |
| Canvas | 筛选逾期和无截止日期的作业，跳转到原始作业页 | 个人 Canvas API Token |
| 设置 | 语言、明暗模式、RGB 主题色、自启动和快捷方式 | 对当前 Windows 用户生效 |

批准打印可能产生费用。提交结果不确定时，请先刷新队列，避免重复发送。便携版退出后停止监控，Wi-Fi 的自动连接由 Windows 管理。

## 当前版本许可

本项目采用自定义的[非商业使用与相同方式共享许可证](LICENSE.zh-CN.md)，**源码可见，仅限非商业使用**。该许可不属于 OSI 认可的开源许可证。以[英文原文](LICENSE)为准。

- **禁止商业使用**，包括收费分发、广告变现和商业运营。个人学习时向学校支付正常打印费不受影响。
- **允许非商业修改与再分发**。保留署名和许可声明，注明修改内容与日期，沿用相同许可。分发可执行文件时，须附带对应源码或向接收者提供有效的免费源码链接。
- **禁止闭源衍生版本**。仅本地开发和测试的草稿可暂不公开。衍生版本在分发、部署、超出本地开发测试范围使用或提供网络服务时，须同步以相同许可公开完整对应源码，内部部署也适用。

## 文档导航

- [安装与版本说明](docs/RELEASE.md) · [日常操作与故障排查](docs/user/guide.zh-CN.md)
- [源码运行、测试与打包](docs/development/README.md) · [已有计划任务的迁移与回退](docs/development/managed-task.md)
- [安全反馈](SECURITY.md) · [独立项目声明](DISCLAIMER.md) · [非商业许可](LICENSE.zh-CN.md) · [项目与第三方声明](NOTICE.txt)

界面支持简体中文、繁體中文、English (United States) 和 Deutsch (Deutschland)。课程名和校方返回的信息保留原文。
