"""Public preferences and secrets have separate storage and separate lifetimes."""
import json
import os
from pathlib import Path
import threading
import time
from uuid import uuid4

DEFAULTS={'theme':'light','language':'en',
          'interval':30,'rgb':[20,101,80],'silent':False,'direct':True}


class Settings:
    def __init__(self, directory=None, vault=None):
        self.path=(directory or Path(os.environ['LOCALAPPDATA'])/'BiUHCampusHub')/'preferences.json'
        self.lock=threading.RLock()
        self.prefs=DEFAULTS.copy()
        self.vault=vault
        if vault is None:
            try:
                from keyring.backends.Windows import WinVaultKeyring
                self.vault=WinVaultKeyring()
            except Exception:
                pass
        try:
            value=json.loads(self.path.read_text(encoding='utf-8'))
            self.prefs=self._validate(value['theme'],value['language'],value)
        except (ValueError,KeyError,TypeError,OSError,AttributeError):
            pass

    @staticmethod
    def _validate(theme, language, extras=None):
        if theme not in ('light','dark','system') or language not in ('en','zh','hant','de'):
            raise ValueError
        options=DEFAULTS | (extras or {})
        rgb=options['rgb']
        if type(rgb)!=list or len(rgb)!=3 or any(type(x)!=int or not 0<=x<=255 for x in rgb):
            raise ValueError
        if type(options['interval'])!=int or not 10<=options['interval']<=3600:
            raise ValueError
        if type(options['silent'])!=bool or type(options['direct'])!=bool:
            raise ValueError
        return dict(theme=theme,language=language,rgb=rgb.copy(),
                    interval=options['interval'],silent=options['silent'],direct=options['direct'])

    def preferences(self,theme,language,extras=None):
        with self.lock:
            value=self._validate(theme,language,self.prefs | (extras or {}))
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix('.'+uuid4().hex+'.tmp')
            tmp.write_text(json.dumps(value),encoding='utf-8')
            # Short sharing violations may occur during a rapid sequence of saves.
            try:
                for attempt in range(5):
                    try:
                        tmp.replace(self.path)
                        break
                    except PermissionError:
                        if attempt==4:
                            raise
                        time.sleep(.04*(2**attempt))
            finally:
                if tmp.exists():
                    tmp.unlink(missing_ok=True)
            self.prefs=value

    def _service(self,kind):
        if kind not in ('campus','canvas'):
            raise ValueError
        if self.vault is None:
            raise OSError
        return 'BiUHCampusHub.'+kind

    def secret(self,kind):
        with self.lock:
            service=self._service(kind)
            raw=self.vault.get_password(service,'local')
            return json.loads(raw) if raw else None

    @staticmethod
    def campus_pair(user,value):
        if not isinstance(user,str) or not isinstance(value,str):
            raise ValueError
        user=user.strip()
        if (not user or len(user)>160 or any(c.isspace() for c in user) or
                not value.strip() or len(value)>1024 or '\x00' in user+value):
            raise ValueError
        return dict(user=user,password=value)

    def change(self,kind,action,user='',value=''):
        with self.lock:
            service=self._service(kind)
            if action=='remove':
                if self.secret(kind):
                    self.vault.delete_password(service,'local')
                return
            if action!='save' or not value.strip() or '\x00' in value or len(value)>1024:
                raise ValueError
            if kind=='canvas':
                if any(c.isspace() for c in value):
                    raise ValueError
                item=value
            else:
                item=self.campus_pair(user,value)
            self.vault.set_password(service,'local',json.dumps(item,ensure_ascii=False))
            if self.secret(kind)!=item:
                raise OSError

    def public(self):
        with self.lock:
            try:
                present={k:bool(self.secret(k)) for k in ('campus','canvas')}
            except Exception:
                return dict(self.prefs,vault=False,campus=False,canvas=False)
            return dict(self.prefs,vault=True,**present)
