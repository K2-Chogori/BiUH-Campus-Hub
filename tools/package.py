"""Allowlisted source/evidence archive. Never recurse through machine state."""
import hashlib
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SOURCE_ZIP=ROOT/'dist/BiUH-Campus-Hub-source.zip'
SOURCES=['main.py','test.py','Start Hub.cmd','requirements.txt','requirements.lock',
         'config.example.json','.gitignore','README.md','README.zh-CN.md','LICENSE','LICENSE.zh-CN.md','NOTICE.txt','SECURITY.md','DISCLAIMER.md',
         'docs/user/guide.md','docs/user/guide.zh-CN.md','docs/development/README.md',
         'docs/development/managed-task.md','tests/test_docs.py',
         'recovery_worker.py','src/managed.py','tools/managed_task.ps1','tests/test_recovery.py',
         'tools/build_windows.py','src/release_check.py','docs/RELEASE.md','tests/test_release.py','.gitattributes',
         'src/account.py','src/options.js','src/windows.py','src/hub.ico','src/__init__.py','src/settings.py','src/locale.js','tests/test_settings.py','src/canvas.py','src/canvas_cli.py','src/network.py','src/transport.py',
         'src/interface.ps1','src/printing.py','src/portal.js','src/index.html','src/style.css','src/ui.js',
         'tests/test_canvas_cli.py','tests/test_v11.py','tests/test_v12.py','tests/test_hub.py','tools/test_sheet.py','tools/confirm_wired.py',
         'tools/live.py','tools/portal_check.py','tools/window_check.py','tools/package.py']
SECURITY_CONTACT='wzx0872' + '@' + 'gmail.com'
PATTERNS=[r'(?i)\b[a-z]\d{8}\b',r'(?i)[a-z]:[\\/]+users[\\/]',r'(?i)\bBearer\s+[a-z0-9_~+./=-]{12,}',
          r'(?i)(?:password|token|cookie|secret)\s*[:=]\s*["\x27][a-z0-9_~+/=-]{16,}',
          r'\b\d+~[a-zA-Z0-9_-]{20,}',r'-----BEGIN [A-Z ]*PRIVATE KEY-----',r'(?i)\bSet-Cookie:\s*\S+=',
          r'(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b']


def audit(names):
    for name in names:
        path=ROOT/name
        assert path.resolve().is_relative_to(ROOT) and path.is_file(),name
        if not name.endswith(('.png','.ico')):
            content=path.read_text(encoding='utf-8-sig')
            for rule in PATTERNS:
                matches=re.finditer(rule,content)
                if any(not (name=='SECURITY.md' and match.group(0)==SECURITY_CONTACT)
                       for match in matches):
                    raise ValueError('Review possible private material in '+name)
        else:
            with Image.open(path) as img:
                if img.getexif() or getattr(img,'text',None):
                    raise ValueError('Check image metadata in '+name)
            with Image.open(path) as img:
                img.verify()


def package(*, destination=None):
    names=SOURCES
    output=Path(destination) if destination is not None else SOURCE_ZIP
    output.parent.mkdir(exist_ok=True,parents=True)
    audit(names)
    with ZipFile(output,'w',ZIP_DEFLATED) as z:
        for name in names:
            z.write(ROOT/name,'Project_Files/'+name)
    with ZipFile(output) as z:
        assert z.testzip() is None and len(z.infolist())==len(names)
        assert all(z.read('Project_Files/'+p)==(ROOT/p).read_bytes() for p in names)
    print('Verified',len(names),'entries. SHA256',hashlib.sha256(output.read_bytes()).hexdigest())


if __name__=='__main__':
    package()
