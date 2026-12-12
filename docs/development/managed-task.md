# Existing task migration · 已有后台任务迁移

[Development](README.md) · [User guide](../user/guide.md)

仅适用于已安装原版 BiUH Auto Reconnect 计划任务的 Windows 用户。普通便携版用户无需运行以下脚本。执行迁移会更改原任务的启动目标，恢复旧任务会重新启用旧脚本自己的凭据策略。

## Before migration

Only use this procedure with the user's authorization to replace the existing interactive **BiUH Auto Reconnect** action and their acceptance of the BiUH IT Code of Practice. Verify and save the user's campus account in Hub. Confirm that the current route is supported and online. Exit the desktop and keep the source checkout and its virtual environment in a stable location.

## Install from the project root

```powershell
& .\tools\managed_task.ps1 -Mode Install -Agree
```

The script checks the current action, exports a local task backup, switches the action, verifies an online read-only check and then enables recovery. The worker uses only the campus account saved in Hub Settings. The Windows startup toggle for the desktop is independent of this task.

Open Network and verify the background monitor label. Close the desktop and check that the worker continues at the configured interval. Never start the original monitor alongside it. Disarming keeps connectivity checks on. Stopping the monitor disarms it and persists across restarts.

## Roll back

Disarm recovery and close the desktop. With explicit authorization to resume the previous script and its own credential policy, run this command from the same installation.

```powershell
& .\tools\managed_task.ps1 -Mode Restore
```

The task backup, control state and status stay under the current user's local application data directory. Do not include them in bug reports, releases or Git commits.
