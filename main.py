"""BiUH Campus Hub for Windows. No HTTP listener or application database."""
import json
import os
import sys
import ctypes
from pathlib import Path
import threading
import tempfile
import time
import shutil
import webbrowser
import webview
from src import account, canvas, windows
from src.settings import Settings
from src.network import Monitor
from src.managed import Background, CONTROL
from src.printing import Printer, Issue, AwaitCampus

ROOT=Path(__file__).resolve().parent


class Bridge:
    def __init__(self, preferences=None):
        self._settings=preferences or Settings()
        self._direct=self._settings.prefs['direct']
        self._printer=Printer()
        self._session_pair=None
        self._verification_after=0
        self._token=''
        self._canvas_lock=threading.Lock()
        try:
            path=(Path(sys.executable).parent if getattr(sys,'frozen',False) else ROOT)/'config.json'
            cfg=json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
            if not isinstance(cfg,dict):
                raise ValueError
        except (ValueError,OSError):
            cfg={}
        self._network=Background() if preferences is None and CONTROL.exists() else Monitor(cfg)
        self._network.settings=self._settings
        self._route_event=threading.Event()
        self._network.set_interval(self._settings.prefs['interval'])

    def settings(self):
        info=self._settings.public()
        info['campus_ready']=bool(self._session_pair or info['campus'])
        info['campus_session']=bool(self._session_pair)
        info['canvas_session']=bool(self._token)
        info['canvas_ready']=bool(self._token or info['canvas'])
        info['direct_active']=self._direct
        return info

    def preferences(self,theme,language,extras=None):
        try:
            self._settings.preferences(theme,language,extras)
            self._network.set_interval(self._settings.prefs['interval'])
            return self.settings()
        except Exception:
            return {'error':'Preferences could not be saved.'}

    def desktop(self,action='status',value=None):
        try:
            if action=='shortcut':
                windows.shortcut(value)
            elif action=='autostart':
                windows.startup(value)
            return dict(startup=windows.startup_state(),**windows.shortcut_state())
        except Exception:
            return {'error':'Windows could not apply this change.'}

    def _campus_credential(self,action,user,value):
        # Verify the new pair before changing either the session or the vault.
        # Keep the authenticated print session, so saving does not log in twice.
        printer=self._printer
        with printer.lock:
            if action in ('remove','end'):
                self._network.arm(False)
                if action=='remove':
                    self._settings.change('campus','remove')
                self._session_pair=None
                printer.disconnect()
                return self.settings()
            if action not in ('session','save'):
                raise ValueError
            pair=Settings.campus_pair(user,value)
            if action=='save' and self._settings.vault is None:
                raise ValueError
            if time.monotonic()<self._verification_after:
                return {'error':'Wait 30 seconds before trying again.'}
            self._verification_after=time.monotonic()+30
            receipt=None
            try:
                account.verify(pair)
            except account.Unavailable:
                # Canvas could not be reached before any credentials were sent.
                try:
                    receipt=printer.connect(pair)
                    if not receipt or not receipt.get('balance'):
                        raise Issue('Sign-in not confirmed. Check credentials or additional authentication.')
                except Exception as exc:
                    printer.disconnect()
                    if isinstance(exc,AwaitCampus):
                        self._verification_after=0
                        return {'error':'Canvas unavailable. Try again online or connect to campus for PaperCut verification.','disconnected':True}
                    message=str(exc) if isinstance(exc,Issue) else 'Print service unavailable. Check your connection.'
                    return {'error':message,'disconnected':True}
            except account.NotVerified:
                return {'error':'Canvas did not confirm the sign-in. Check your credentials or additional verification.'}
            else:
                printer.disconnect()
            self._verification_after=0
            self._network.arm(False)
            if action=='save':
                try:
                    self._settings.change('campus','save',pair['user'],pair['password'])
                except Exception:
                    printer.disconnect()
                    return {'error':'Check the fields and Windows Credential Manager.','disconnected':True}
            self._session_pair=pair if action=='session' else None
            return dict(self.settings(),print_session=receipt,verified_by='PaperCut' if receipt else 'Canvas')

    def credential(self,kind,action,user='',value=''):
        try:
            if kind=='campus':
                return self._campus_credential(action,user,value)
            elif kind=='canvas':
                with self._canvas_lock:
                    if action=='session':
                        if not value.strip() or any(c.isspace() for c in value.strip()):
                            raise ValueError
                        self._token=value.strip()
                    elif action=='end':
                        self._token=''
                    else:
                        self._settings.change(kind,action,'',value.strip())
                        self._token=''
            else:
                raise ValueError
            return self.settings()
        except Exception:
            return {'error':'Check the fields and Windows Credential Manager.'}


    def status(self):
        changed=self._route_event.is_set()
        if changed:
            self._route_event.clear()
        return dict(net=self._network.snapshot(),route_changed=changed,progress=self._printer.progress,
                    portal=bool(self._printer.window))

    def network(self, action):
        m=self._network
        if action=='check':
            return m.check()
        elif action in ('start','stop'):
            return m.watch(action=='start')
        elif action=='arm' and not self._settings.public()['campus']:
            return 'Save a campus account in Hub Settings.'
        elif action in ('arm','disarm'):
            return m.arm(action=='arm')

    def paper(self, action, name='', data=''):
        try:
            if action=='connect':
                pair=self._session_pair or self._settings.secret('campus')
                return self._printer.connect(pair)
            if action=='disconnect':
                self._printer.disconnect()
                return {'state':'Disconnected'}
            if action=='read':
                return self._printer.refresh()
            if action=='queues':
                return self._printer.queues()
            if action=='approve':
                return self._printer.approve(name)
            if action=='cancel':
                return self._printer.cancel(name)
            if action=='send':
                return self._printer.submit(name,data)
        except AwaitCampus as e:
            return {'error':str(e),'await_campus':True}
        except Issue as e:
            return {'error':str(e)}
        except Exception:
            return {'error':'PaperCut unavailable. Check your login or use Mobility Print.'}

    def assignments(self, token=''):
        with self._canvas_lock:
            if token:
                self._token=token.strip()
            try:
                saved=self._settings.secret('canvas')
            except Exception:
                saved=None
            return canvas.refresh(self._token or saved or '')

    def browse(self, url):
        if url==canvas.BASE or canvas.safe_link(url):
            return webbrowser.open(url)
        return False

    def _close(self):
        if not isinstance(self._network,Background):
            self._network.watch(False)
        if self._printer.window:
            self._printer.window.destroy()


def launch(callback=None,preferences=None,instance=None,force_visible=False):
    webview.settings['ALLOW_FILE_URLS']=False
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER']=False
    bridge=Bridge(preferences)
    silent=bridge._settings.prefs['silent'] and not force_visible
    # The shell is offline HTML. PaperCut is the sole remote WebView.
    # Windows proxy configuration, Canvas urllib and external browsers are untouched.
    key='WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS'
    original=os.environ.get(key)
    if bridge._direct:
        os.environ[key]=((original or '')+' --no-proxy-server').strip()
    html=(ROOT/'src/index.html').read_text(encoding='utf-8-sig')
    for f in ['style.css','locale.js','ui.js','options.js']:
        html=html.replace('@@'+f+'@@',(ROOT/'src'/f).read_text(encoding='utf-8-sig'))
    w=webview.create_window('BiUH Campus Hub',html=html,js_api=bridge,width=1180,height=800,
                            hidden=silent,min_size=(930,660),background_color='#f6f8f7',text_select=True)
    w.events.closed+=bridge._close
    def ready():
        w.events.loaded.wait(15)
        from System import Action
        def restrict():
            core=w.native.browser.webview.CoreWebView2
            def guard(sender,args):
                args.Cancel=True
            core.NavigationStarting+=guard
            core.Settings.AreDefaultContextMenusEnabled=False
            core.Settings.AreDevToolsEnabled=False
        def setup():
            restrict()
            # Windows announces interface address changes even with recovery off.
            from System.Net.NetworkInformation import NetworkChange
            def changed(*_):
                bridge._route_event.set()
            def cleanup(*_):
                NetworkChange.NetworkAddressChanged-=changed
            NetworkChange.NetworkAddressChanged+=changed
            w.native.FormClosed+=cleanup
            try:
                windows.configure_window(w,instance,silent)
            except Exception:
                if silent:
                    w.native.Show()
                if callback:
                    raise
        w.native.Invoke(Action(setup))
        if callback:
            callback(w,bridge)
    # Give the private renderer a dedicated, empty profile. Windows sometimes
    # holds WebView2 files briefly after the last window closes.
    profile=Path(tempfile.mkdtemp(prefix='biuh-hub-')).resolve()
    try:
        webview.start(ready,gui='edgechromium',private_mode=True,debug=False,storage_path=str(profile))
    finally:
        if original is None:
            os.environ.pop(key,None)
        else:
            os.environ[key]=original
        if profile.parent==Path(tempfile.gettempdir()).resolve() and profile.name.startswith('biuh-hub-'):
            for _ in range(12):
                if not profile.exists():
                    break
                try:
                    shutil.rmtree(profile)
                except OSError:
                    time.sleep(.25)


if __name__=='__main__':
    if '--self-test' in sys.argv:
        from src.release_check import check
        raise SystemExit(check(launch))
    if '--bind-dorm' in sys.argv and getattr(sys,'frozen',False):
        from src.release_check import confirm_wired
        raise SystemExit(confirm_wired())
    event=windows.claim('--autostart' in sys.argv)
    if event:
        try:
            launch(instance=event,force_visible='--show' in sys.argv)
        finally:
            ctypes.windll.kernel32.CloseHandle(event)
