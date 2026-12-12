"""Small Windows release checks. Never read the user's saved credentials in self-test."""
import ctypes
import json
from pathlib import Path
import sys
import tempfile
import time

from .settings import Settings


class EmptyVault:
    def get_password(self,*args):
        return None


def check(launch):
    from keyring.backends.Windows import WinVaultKeyring
    import pypdfium2
    from PIL import Image
    from zoneinfo import ZoneInfo
    from . import windows
    ZoneInfo('Asia/Shanghai')
    passed=[]
    def ready(window,bridge):
        try:
            for _ in range(80):
                if window.evaluate_js("!!api && !!net.state && !!prefs.language && !net.busy"):
                    break
                time.sleep(.25)
            ok=window.evaluate_js("""(() => {
              show('net');
              return Object.keys(names).length===5 && !!net.state && !net.armed &&
                !prefs.campus && !prefs.canvas_ready && !$('net').hidden &&
                $('navlearn').disabled && $('navprint').disabled && $('arm').disabled;
            })()""")
            if ok and (not getattr(sys,'frozen',False) or windows.target()==(Path(sys.executable),None)):
                passed.append(True)
        finally:
            window.destroy()
    with tempfile.TemporaryDirectory() as folder:
        launch(ready,Settings(Path(folder),EmptyVault()))
    return 0 if passed else 1


def confirm_wired():
    """Equivalent of the source edition's explicit wired binding tool."""
    from .network import current, fingerprint
    box=ctypes.windll.user32.MessageBoxW
    title='BiUH Campus Hub'
    try:
        card=current()
        if not card or not card.get('campus') or card.get('kind')!='ethernet':
            raise ValueError
        if box(None,'Are you on the dormitory wired campus network? Save this adapter and gateway binding for detection only?',title,0x124)!=6:
            return 0
        if current()!=card:
            raise ValueError
        path=Path(sys.executable).parent/'config.json'
        cfg=json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
        cfg['wired_dorm']=fingerprint(card)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
            json.dump(cfg,f,indent=2)
        tmp=Path(f.name)
        try:
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        box(None,'Wired route saved. Restart the app. Recovery is still opt-in.',title,64)
        return 0
    except Exception:
        box(None,'Cannot confirm this campus Ethernet route or save the local binding.',title,16)
        return 1
