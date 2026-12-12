# BiUH Campus Hub

**English** · [简体中文](README.zh-CN.md)

A Windows desktop app for checking campus connectivity, managing PaperCut jobs and finding outstanding Canvas assignments. Built independently by students for BiUH.

[Download for Windows x64](https://github.com/K2-Chogori/BiUH-Campus-Hub/releases/latest) · [User guide](docs/user/guide.md) · [Development](docs/development/README.md) · [Report a security issue](SECURITY.md)

**v1.3.1 · First public release** · The Windows ZIP includes matching project source, bilingual license terms and a startup self-test.

## Start in three steps

1. Download **BiUH-Campus-Hub-v1.3.1-windows-x64.zip** from [Releases](https://github.com/K2-Chogori/BiUH-Campus-Hub/releases/tag/v1.3.1). Windows x64 and Microsoft Edge WebView2 Runtime are required. The portable build is unsigned and includes Python.
2. Extract the whole ZIP into a writable folder. Keep `_internal` next to **BiUH Campus Hub.exe** and open the EXE.
3. Open **Settings**. Verify your campus account for printing, or save it to enable optional network recovery. Add your own **Canvas API token** separately to load assignments.

## What you can do

| View | Actions | Access |
| --- | --- | --- |
| Dashboard | Check service status and hide personal details before sharing your screen | Opens without credentials |
| Print | Upload a PDF or supported image, check the queue, cancel or approve an individual job | Campus network and verified campus account |
| Network | Check the active route, adjust the interval and opt into recovery | Checks work without a login. Recovery requires a saved account and consent |
| Canvas | Filter overdue and undated assignments and open the original assignment | Personal Canvas API token |
| Settings | Choose a language, theme, RGB accent, startup behavior and shortcuts | Applies to the current Windows user |

Printing may incur charges. Check the queue before retrying an uncertain submission. The portable monitor stops when you exit the app. Windows manages Wi-Fi association.

## License for this revision

This project is **source-available for noncommercial use** under a custom [license](LICENSE).

- **Commercial use is prohibited**, including paid distribution, advertising revenue and commercial operations. Ordinary campus print fees for personal study are fine.
- **Modification and redistribution are permitted** for noncommercial purposes. Retain notices, identify changes and dates, and use the same terms. Include the matching source with binaries or give recipients a free working link.
- **Closed-source derivatives are prohibited.** Local development and testing drafts may stay private. Publish complete corresponding source under the same license by the time a derivative is distributed, deployed, used beyond local development or offered as a service, including internally.

## Documentation

- [Installation and release notes](docs/RELEASE.md) · [Everyday use and troubleshooting](docs/user/guide.md)
- [Build, test and package from source](docs/development/README.md) · [Existing task migration](docs/development/managed-task.md)
- [Security policy](SECURITY.md) · [Independent project notice](DISCLAIMER.md) · [Noncommercial license](LICENSE) · [Project and dependency notices](NOTICE.txt)

The interface supports English (United States), 简体中文, 繁體中文 and Deutsch (Deutschland). Campus services may return content in their original language.
