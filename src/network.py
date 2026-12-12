"""One worker, one route, no automatic changes to Windows connectivity."""
import ctypes
import hashlib
import json
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from . import transport as io

ROOT = Path(__file__).resolve().parents[1]
DORM, STUDENT = 'BiUH-Dorm', 'BiUH-Student'
WIRED_DORM = 'Dorm campus (wired)'
POLL = 30
DEFAULT = 'http://www.msftconnecttest.com/connecttest.txt'
IFACE = (ROOT/'src/interface.ps1').read_text(encoding='utf-8-sig')


def fingerprint(card):
    return hashlib.sha256(card['key'].encode()).hexdigest()


def current():
    cards = json.loads(io.run_ps(IFACE))
    active = [c for c in cards if c['ip'] and all(io.routes_here(ip, c['idx'])
                                                  for ip in ('1.1.1.1', '208.67.222.222'))]
    if not cards:
        return None
    return active[0] if len(active) == 1 else {}


def identify(c, cfg):
    """Select a recovery policy. An Ethernet binding never implies a Wi-Fi SSID."""
    if c:
        if c['kind']=='wifi' and c['ssid'] in (DORM, STUDENT):
            return c['ssid']
        if c.get('campus') and c['kind']=='ethernet' and cfg.get('wired_dorm') == fingerprint(c):
            return DORM
    return 'Unknown'


def claim():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, r'Local\BiUHReconnectMonitor')
    if ctypes.get_last_error()==183 and handle:
        kernel.CloseHandle(ctypes.c_void_p(handle))
        return None
    return handle


class Monitor:
    def __init__(self, cfg=None):
        self.cfg = cfg or {}
        self.settings=None
        self.permit=lambda: True
        self.before_login=lambda: None
        self.lock = threading.Lock()
        self.enabled = False
        self.handle = None
        self.next_try = self.tries = 0
        self.paused = False
        self.link_missing = False
        self.stop = threading.Event()
        self.reschedule = threading.Event()
        self.interval = POLL
        self.thread = None
        self.log = []
        self.info = dict(check_id=0,campus=None,state='Unchecked', network='Unknown', route='Not checked', last='—',
                         recovery='No attempt', detail='Run a connectivity check.')

    def report(self, state, detail):
        stamp=time.strftime('%H:%M:%S')
        self.info.update(state=state, last=stamp, detail=detail)
        self.log=([f"{stamp}   {self.info['network']}   {state}   {detail}"]+self.log)[:12]

    def snapshot(self):
        return dict(self.info, interval=self.interval, log=self.log, monitoring=bool(self.thread and self.thread.is_alive()
                    and not self.stop.is_set()), armed=self.enabled, busy=self.lock.locked())

    def arm(self, value):
        if not value:
            self.enabled=False
            return 'Recovery off'
        if self.paused:
            return 'Authentication stopped. Check account and restart Hub.'
        if not self.handle:
            self.handle=claim()
        if not self.handle:
            return 'Another monitor owns recovery. Read-only checks remain available.'
        self.enabled=True
        self.watch(True)
        return 'Campus recovery armed'

    def set_interval(self, seconds):
        if type(seconds)!=int or not 10<=seconds<=3600:
            raise ValueError
        if self.interval!=seconds:
            self.interval=seconds
            self.reschedule.set()

    def watch(self, value):
        if not value:
            self.stop.set()
            self.reschedule.set()
            self.enabled=False
            return
        if self.thread and self.thread.is_alive():
            self.stop.clear()
            return
        self.stop.clear()
        def loop():
            while not self.stop.is_set():
                self.check()
                last=time.monotonic()
                while not self.stop.is_set():
                    self.reschedule.clear()
                    left=last+self.interval-time.monotonic()
                    if left<=0 or not self.reschedule.wait(left):
                        break
        self.thread=threading.Thread(target=loop, daemon=True)
        self.thread.start()

    def check(self):
        if not self.lock.acquire(False):
            return
        try:
            self.info.update(network='Unknown',route='Unresolved',campus=False)
            card=current()
            name=identify(card,self.cfg)
            label=name
            if card and card['kind']=='ethernet' and card.get('campus'):
                label=WIRED_DORM if name==DORM else 'Campus Ethernet (unbound)'
            self.info.update(network=label, campus=bool(card and card.get('campus') and
                                                         card.get('kind') in ('wifi','ethernet')))
            if card is None:
                self.link_missing=True
                return self.report('Link down','No gateway. Restore the link in Windows.')
            if card:
                self.info['route']=dict(wifi='Wi-Fi',ethernet='Ethernet').get(card['kind'],'Other')+' · #'+str(card['idx'])
                if name==DORM and card['kind']=='ethernet':
                    self.info['route']+=' · user confirmed'
            if name!='Unknown' and not card.get('campus'):
                return self.report('Unsupported','SSID seen without the expected campus domain. No login.')
            if name=='Unknown' and label=='Campus Ethernet (unbound)':
                return self.report('Unsupported','Campus Ethernet detected. Dorm location not confirmed. No login.')
            if name=='Unknown':
                return self.report('Unsupported','Unknown network or ambiguous route. No login.')
            if not card.get('dns'):
                return self.report('DNS failure','No IPv4 resolver on this route.')
            url=self.cfg.get('probe_url',DEFAULT)
            expected=self.cfg.get('expected_text','Microsoft Connect Test')
            u=urlsplit(url)
            if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or not expected:
                return self.report('Config error','Invalid probe configuration.')
            state,portal=io.probe(card,url,expected)
            if state=='online':
                if self.link_missing:
                    self.info['recovery']='Link returned via Windows · verified '+time.strftime('%H:%M:%S')
                    self.link_missing=False
                self.tries=0
                return self.report('Online','Expected response on the selected route.')
            if state=='server':
                return self.report('Server error','Probe server returned 5xx. No login.')
            if state!='portal' or not io.trusted(portal):
                return self.report('Degraded','Unexpected probe or portal. Check manually.')
            if self.paused or self.tries>=3:
                return self.report('Needs user','Retry limit or login rejection. Check account.')
            if not self.enabled or not self.handle:
                return self.report('Portal detected','Recovery off. Confirm sign-in in your browser.')
            if time.monotonic()<self.next_try:
                return self.report('Backoff','Waiting before another attempt.')
            if not self.settings:
                return self.report('Needs user','Save a campus account in Hub Settings.')
            def unchanged():
                return (self.enabled and not self.stop.is_set() and self.permit() and
                        current()==card
                        and self.enabled and not self.stop.is_set() and self.permit())
            self.tries+=1
            self.next_try=time.monotonic()+[60,120,300][self.tries-1]
            self.info['recovery']='Verification pending'
            self.report('Recovering','Checking NAC challenge and route.')
            source=lambda: self.settings.secret('campus')
            self.before_login()
            code=io.login(card,portal,source,unchanged)
            if code not in ('0','0000'):
                self.paused=True
                self.enabled=False
                self.info['recovery']='Rejected or unrecognized. Stopped.'
                return self.report('Needs user','Check the official login page before restarting.')
            if unchanged() and io.probe(card,url,expected)[0]=='online' and unchanged():
                self.tries=0
                self.next_try=time.monotonic()+300
                self.link_missing=False
                self.info['recovery']='Verified online at '+time.strftime('%H:%M:%S')
                return self.report('Online','Connectivity verified after recovery.')
            self.info['recovery']='Login returned, connectivity unverified.'
            self.report('Backoff','No confirmed recovery.')
        except io.NoAccount:
            self.enabled=False
            self.paused=True
            self.report('Needs user','Save a campus account in Hub Settings.')
        except io.DNSFailure:
            self.report('DNS failure','Resolver unavailable or invalid response.')
        except io.RouteChange:
            self.info['campus']=False
            self.report('Needs user','Route or authentication challenge changed. No further action.')
        except (ValueError, OSError):
            self.report('Degraded','Probe, TLS or server response failed.')
        except Exception:
            self.report('Unknown','Windows or network inspection failed.')
        finally:
            if self.info['recovery']=='Verification pending':
                self.info['recovery']='Interrupted. Recovery unverified.'
            self.info['check_id']+=1
            self.lock.release()
