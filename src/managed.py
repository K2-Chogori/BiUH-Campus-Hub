"""Local Hub monitor. No network listener, desktop session or secret in the control files."""
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from uuid import uuid4
from .network import Monitor, ROOT, claim
from .settings import Settings

HOME=Path(os.environ['LOCALAPPDATA'])/'BiUHCampusHub'/('recovery-'+hashlib.sha256(str(ROOT).casefold().encode()).hexdigest()[:12])
CONTROL=HOME/'control.json'
CONFIG=ROOT/'config.json'


def read(path):
    try:
        obj=json.loads(path.read_text(encoding='utf-8-sig'))
        if isinstance(obj,dict):
            return obj
    except (ValueError,OSError):
        pass
    return {}


def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.'+uuid4().hex+'.tmp')
    try:
        tmp.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8')
        for attempt in range(6):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if attempt==5:
                    raise
                time.sleep(.02*2**attempt)
    finally:
        tmp.unlink(missing_ok=True)


class Background:
    """Desktop proxy. Stopping checks is distinct from closing the desktop."""
    def __init__(self,home=HOME):
        self.control=home/'control.json'
        self.status=home/'status.json'
        self.lock=threading.Lock()
        self.settings=None

    def set_interval(self,seconds):
        # Settings.preferences commits the interval before calling this hook.
        if type(seconds)!=int or not 10<=seconds<=3600:
            raise ValueError

    def command(self,**changes):
        with self.lock:
            write(self.control,read(self.control)|changes)

    def check(self):
        self.command(request=uuid4().hex)

    def watch(self,value):
        if value:
            self.command(monitoring=True,request=uuid4().hex)
        else:
            self.command(monitoring=False,arm='',request='')

    def arm(self,value):
        if value:
            self.command(monitoring=True,arm=uuid4().hex,request=uuid4().hex,
                         vault=True)
            return 'Campus recovery requested'
        self.command(arm='')
        return 'Recovery off'

    def snapshot(self):
        state=read(self.status)
        control=read(self.control)
        if not state or not 0<=time.time()-state.get('heartbeat',0)<25:
            state=Monitor().snapshot()
            state.update(unavailable=True,state='Unknown',campus=False,detail='Background monitor unavailable.')
        state['managed']=True
        state['requested']=bool(state.get('unavailable') and control.get('arm') and control.get('monitoring') is True)
        state['monitoring']=bool(state['monitoring'] and control.get('monitoring') is True)
        state['armed']=bool(state['armed'] and state['monitoring'] and state.get('generation')==control.get('arm'))
        return state


class Worker:
    """Single scheduler. Only the worker owns the legacy-compatible Windows mutex."""
    def __init__(self,home=HOME,config=CONFIG,settings=Settings):
        self.client=Background(home)
        self.guard=home/'limits.json'
        self.config=config
        self.settings=settings
        self.m=Monitor(read(config))
        self.m.settings=settings()
        self.m.before_login=self.save_limits
        previous=read(self.client.status)
        self.m.info['check_id']=previous.get('check_id',0)
        self.m.log=previous.get('log',[])[:12]
        if previous.get('recovery'):
            self.m.info['recovery']=previous['recovery']
        limits=read(self.guard)
        self.m.tries=limits.get('tries',0)
        self.m.next_try=time.monotonic()+max(0,limits.get('next',0)-time.time())
        self.m.paused=limits.get('paused',False)
        self.generation=limits.get('generation','')
        self.last_request=read(self.client.control).get('request','')
        self.finished=None
        self.job=None
        self.published=0
        self.last_mode=None

    def save_limits(self):
        m=self.m
        write(self.guard,dict(tries=m.tries,next=time.time()+max(0,m.next_try-time.monotonic()),
                              paused=m.paused,generation=self.generation))

    def permitted(self):
        c=read(self.client.control)
        return bool(self.generation and c.get('monitoring') is True and c.get('arm')==self.generation
                    and c.get('vault') is True
                    and read(self.config)==self.m.cfg)

    def tick(self):
        c=read(self.client.control)
        watching=c.get('monitoring') is True
        m=self.m
        now=time.monotonic()
        if self.job and not self.job.is_alive():
            self.job=None
            self.finished=now
            self.save_limits()
            self.published=0
        if not self.job:
            m.settings=self.settings()
            m.set_interval(m.settings.prefs['interval'])
            m.cfg=read(self.config)
            generation=c.get('arm','')
            if generation and generation!=self.generation:
                self.generation=generation
                if m.paused or m.tries>=3:
                    m.paused=False
                    m.tries=0
                self.save_limits()
            m.permit=self.permitted
            m.enabled=bool(m.handle and not m.paused and m.tries<3 and self.permitted())
            request=c.get('request','')
            manual=request and request!=self.last_request
            due=watching and (self.finished is None or now-self.finished>=m.interval)
            self.last_request=request
            if manual or due:
                self.job=threading.Thread(target=m.check,daemon=True)
                self.job.start()
        mode=(watching,m.enabled,m.interval,bool(self.job),c.get('arm'))
        if now-self.published>=5 or mode!=self.last_mode:
            snapshot=m.snapshot()
            snapshot.update(pid=os.getpid(),heartbeat=time.time(),monitoring=watching,
                            generation=self.generation,busy=bool(self.job),vault=True,
                            armed=bool(m.enabled and watching and self.generation==c.get('arm')))
            write(self.client.status,snapshot)
            self.last_mode=mode
            self.published=now

    def run(self):
        self.m.handle=claim()
        if not self.m.handle:
            return 2
        while self.client.control.exists():
            self.tick()
            time.sleep(.5)
        return 0
