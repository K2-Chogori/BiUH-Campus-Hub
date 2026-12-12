"""Build an onedir app only from application code, named assets and locked dependencies."""
from pathlib import Path
import hashlib
import os
import platform
import subprocess
import sys
import tempfile
from zipfile import ZipFile,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
APP='BiUH Campus Hub'
VERSION='1.3.1'
NAME='BiUH-Campus-Hub-v'+VERSION+'-windows-x64'
ASSETS=['index.html','ui.js','locale.js','options.js','portal.js','style.css','hub.ico','interface.ps1']


def include_project_files(folder):
    from tools.package import package
    (folder/'README.md').write_bytes((ROOT/'docs/RELEASE.md').read_bytes())
    for notice in ('LICENSE','LICENSE.zh-CN.md','NOTICE.txt','SECURITY.md','DISCLAIMER.md'):
        (folder/notice).write_bytes((ROOT/notice).read_bytes())
    package(destination=folder/'Source.zip')


def build():
    if sys.platform!='win32' or platform.machine().lower() not in ('amd64','x86_64'):
        raise SystemExit('Run with x64 Python on Windows.')
    release=ROOT/'dist'
    release.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=release) as tmp:
        work=Path(tmp)
        args=[sys.executable,'-m','PyInstaller','--noconfirm','--onedir','--windowed','--noupx',
              '--name',APP,'--icon',str(ROOT/'src/hub.ico'),'--distpath',str(work/'bin'),
              '--workpath',str(work/'build'),'--specpath',str(work),
              '--collect-all','webview','--collect-all','pypdfium2_raw','--collect-all','tzdata',
              '--hidden-import','keyring.backends.Windows','--hidden-import','webview.platforms.edgechromium',
              '--hidden-import','webview.platforms.winforms','--collect-all','pythonnet']
        for asset in ASSETS:
            args+=['--add-data',str(ROOT/'src'/asset)+os.pathsep+'src']
        subprocess.run(args+[str(ROOT/'main.py')],cwd=ROOT,check=True)
        folder=work/'bin'/APP
        exe=folder/(APP+'.exe')
        if not exe.exists() or not all((folder/'_internal'/'src'/key).exists() for key in ASSETS):
            raise RuntimeError('Incomplete application')
        include_project_files(folder)
        (folder/'Confirm Dorm Ethernet.cmd').write_bytes(b'@echo off\r\nstart "" "%~dp0BiUH Campus Hub.exe" --bind-dorm\r\n')
        blocked={'config.json','credentials.xml','control.json','preferences.json','status.json','limits.json','.env'}
        files=[p for p in folder.rglob('*') if p.is_file()]
        if any(p.name.lower() in blocked or p.suffix.lower() in ('.db','.sqlite','.har','.log','.pem','.pfx') for p in files):
            raise RuntimeError('Review unexpected local data')
        output=release/(NAME+'.zip')
        with ZipFile(work/'out.zip','w',ZIP_DEFLATED) as z:
            for p in files:
                z.write(p,p.relative_to(folder.parent))
        with ZipFile(work/'out.zip') as z:
            if z.testzip():
                raise RuntimeError('CRC mismatch')
            z.extractall(work/'test')
        unpacked=work/'test'/APP
        subprocess.run([str(unpacked/exe.name),'--self-test'],cwd=unpacked,timeout=70,check=True)
        (work/'out.zip').replace(output)
        digest=hashlib.sha256(output.read_bytes()).hexdigest()
        (release/'SHA256SUMS.txt').write_text(digest+'  '+output.name+'\n',encoding='ascii')
        print('Packaged app smoke test passed',len(files),digest)


if __name__=='__main__':
    build()
