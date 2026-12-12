# Development · 开发指南

[English home](../../README.md) · [中文首页](../../README.zh-CN.md) · [Existing task migration](managed-task.md)

在 Windows x64 上运行以下 PowerShell 命令。普通启动不会创建计划任务。默认源码包仅含程序、测试及项目文档。本地测试记录及截图不随源码发布。

## Run from a checkout

Use Windows x64, WebView2 Runtime and the Windows Python launcher. Python 3.14 was used for the first release. **Start Hub.cmd** creates a virtual environment and checks runtime dependencies. For a locked environment, run these commands from the repository root.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe main.py
```

## Where to make changes

| Area | Files | Responsibility |
| --- | --- | --- |
| Desktop | `main.py`, `src/windows.py` | Local WebView2 bridge, launcher, tray, shortcuts and login startup |
| Interface | `src/index.html`, `src/style.css`, `src/ui.js`, `src/locale.js`, `src/options.js` | Navigation, display, access controls and translations |
| Accounts | `src/account.py`, `src/settings.py` | Verify before saving. Keep campus credentials and Canvas tokens separate |
| Print | `src/printing.py`, `src/portal.js` | Validate files and read individual job controls in an isolated school session |
| Network | `src/network.py`, `src/interface.ps1`, `src/transport.py` | Identify the route, probe connectivity and verify recovery |
| Optional background task | `recovery_worker.py`, `src/managed.py` | Exchange local commands and redacted status with one worker |
| Canvas | `src/canvas.py`, `src/canvas_cli.py` | Retrieve and sort outstanding work through read-only requests |

The application adapts the original BiUH reconnect and Canvas Study tools. PaperCut operations depend on the school service. Maintain third-party notices when redistributing dependencies. See the [project notice](../../DISCLAIMER.md).

## Test changes

```powershell
.\.venv\Scripts\python.exe test.py
.\.venv\Scripts\python.exe -m tools.window_check
```

The first command runs offline tests. The second opens the local interface with isolated settings and simulated print actions. It can check the actual network route. The optional `--portal` flag also checks the isolated school window. Use `--capture` only when ready to replace local screenshots. The `--open-assignment` option opens a real assignment using an authorized token.

`tools.live` measures real network checks and reads authorized Canvas data. `tools.portal_check` performs an interactive account comparison and records local evidence. These tools require appropriate access. Avoid projecting or committing their output. Never disconnect a live route or release print jobs just to exercise the UI.

## Package a build

```powershell
.\.venv\Scripts\python.exe -m tools.package
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3 pyinstaller-hooks-contrib==2026.9
.\.venv\Scripts\python.exe -m tools.build_windows
```

The first command writes an allowlisted source ZIP to `dist`. The Windows build creates an onedir ZIP, checks an extracted copy with an empty vault and writes `SHA256SUMS.txt`. Keep the full folder together. Update version strings, release notes and links before publishing a new tag.

## Distribution and contributions

Read [LICENSE](../../LICENSE), the [Chinese translation](../../LICENSE.zh-CN.md) and [third-party notices](../../NOTICE.txt). Contributions must be offered under the project license. Only contribute work you have the right to license. Preserve applicable third-party notices.

For a noncommercial derivative, record what changed and when. Publish the complete corresponding source under the same terms before distribution, deployment, hosted use or use beyond local development and testing. Include a prominent public link for recipients and service users. Do not publish passwords, tokens or private configuration. The Windows build includes an allowlisted `Source.zip`. When adding project files, update `tools/package.py` and check that the included source still rebuilds the release.

## Documentation and data boundaries

- Keep task walkthroughs under `docs/user` and implementation notes under `docs/development`. Update both root README files when installation or capabilities change.
- Keep local configuration, credential exports, support reports and screenshots out of Git. Run the source audit and inspect staged files before publishing. See [security reporting](../../SECURITY.md).
