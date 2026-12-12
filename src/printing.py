"""Use the normal PaperCut wizard. No HTTP replay or persistent documents."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
import threading
import time
import warnings

URL='https://papercut.hibiuh.edu.cn:9192/user'
SCRIPT=Path(__file__).with_name('portal.js').read_text(encoding='utf-8-sig')
LIMIT=12*1024*1024
FORMATS=dict(bmp='BMP',dib='DIB',gif='GIF',jfif='JPEG',jif='JPEG',jpe='JPEG',
             jpeg='JPEG',jpg='JPEG',png='PNG',tif='TIFF',tiff='TIFF',pdf='PDF')


class Issue(Exception):
    pass


class AwaitCampus(Issue):
    """The initial route check failed before a login was attempted."""


def validate(filename, data):
    ext=filename.rsplit('.',1)[-1].lower()
    if '.' not in filename or ext not in FORMATS or re.search(r'[/\\:\x00-\x1f]',filename):
        raise Issue('Select a supported PDF or picture.')
    if not 0<len(data)<=LIMIT:
        raise Issue('File is empty or exceeds 12 MiB.')
    fmt=FORMATS[ext]
    try:
        if fmt=='PDF':
            import pypdfium2
            if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-2048:]:
                raise ValueError
            with pypdfium2.PdfDocument(data) as doc:
                if not len(doc):
                    raise ValueError
                doc.get_page_size(0)
            return ext,'application/pdf'
        from PIL import Image
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data),formats=[fmt]) as img:
                if img.format!=fmt or img.width*img.height>40000000:
                    raise ValueError
                img.verify()
            with Image.open(io.BytesIO(data),formats=[fmt]) as img:
                img.load()
        return ext,'image/'+('bmp' if fmt=='DIB' else fmt.lower())
    except Exception:
        raise Issue('Unreadable, encrypted, oversized or mismatched file.') from None


def outcome(status):
    if re.search(r'取消|已刪除|已删除|cancel(?:l)?ed|deleted|abgebrochen',status,re.I):
        return 'Cancelled'
    if re.search(r'failed|error|denied|expired|失败|失敗|错误|錯誤|过期|過期|拒绝|拒絕',status,re.I):
        return 'Failed'
    if re.search(r'held in a queue|held for release|pending release|保留在队列|等待释放|待释放',status,re.I):
        return 'Held for release'
    if re.fullmatch(r'printed|已打印|已列印|打印完成|列印完成|gedruckt',status.strip(),re.I):
        return 'Printed'
    return 'Accepted · check status'


TERMINAL={'Cancelled','Printed','Failed'}


def reconcile(data):
    # The release table owns row actions. The web table also includes history.
    jobs=data.get('jobs',[])
    held=data.get('held',[])
    def finished(values):
        same=[row for row in jobs if row[1]==values[1] and row[0]==values[0]]
        return len(same)==1 and outcome(same[0][4]) in TERMINAL
    if 'held' in data:
        data['held']=[entry for entry in held if not finished(entry['values'])]
    names={entry['values'][1] for entry in held}
    data['processing']=[r for r in jobs if r[1] not in names and outcome(r[4]) not in TERMINAL]
    return data


def require_campus():
    from .network import current
    try:
        card=current()
        if card and card.get('campus') and card.get('kind') in ('ethernet','wifi'):
            return card
    except Exception:
        pass
    raise Issue('Connect to the campus network to use printing.')


class Printer:
    def __init__(self):
        self.window=None
        self.lock=threading.RLock()
        self.next_login=0
        self.progress='No submission'
        self.sent=set()
        self.pending=None
        self.route_check=require_campus
        self._tickets={}
        self._release_attempts=set()

    def open(self):
        import webview
        with self.lock:
            if self.window:
                return
            w=webview.create_window('BiUH Print Service',URL,width=1080,height=760,hidden=True)
            self.window=w
            def closed():
                if self.window is w:
                    self.window=None
            w.events.closed+=closed

    def disconnect(self):
        with self.lock:
            if self.window:
                w=self.window
                self.window=None
                try:
                    w.clear_cookies()
                finally:
                    w.destroy()
            self.pending=None
            self._tickets.clear()
            self.progress='No submission'

    def connect(self,pair):
        with self.lock:
            if not pair or not pair.get('user') or not pair.get('password'):
                raise Issue('Enter your campus credentials or save them in Settings.')
            if time.monotonic()<self.next_login:
                raise Issue('Wait 30 seconds before trying again.')
            if self.window:
                self.disconnect()
            try:
                route=self.route_check()
            except Issue as exc:
                raise AwaitCampus(str(exc)) from exc
            self.open()
            if not self.window.events.loaded.wait(18):
                raise Issue('Print service unavailable. Check your connection.')
            if self.route_check()!=route:
                raise Issue('Campus route changed. Reconnect before printing.')
            self.next_login=time.monotonic()+30
            self.fill(pair)
            end=time.monotonic()+16
            while time.monotonic()<end:
                time.sleep(.4)
                if self.window.evaluate_js('''location.origin==='https://papercut.hibiuh.edu.cn:9192' &&
                        !!document.querySelector('#linkUserSummary') && !!document.querySelector('.stat-bal .val')'''):
                    self.next_login=0
                    return self.refresh()
                if self.window.evaluate_js("!!document.querySelector('.errors,.errorMessage,.error-message')"):
                    break
            raise Issue('Sign-in not confirmed. Check credentials or additional authentication.')

    def fill(self,pair):
        # A positive form check precedes the second check inside the fill script.
        # One normal form submission, only on the previously verified campus origin.
        with self.lock:
            if not self.window:
                raise Issue('Print service unavailable. Check your connection.')
            guard='''const u=document.querySelector('input#inputUsername[type=text]');
              const p=document.querySelector('input#inputPassword[type=password]');
              const host='https://papercut.hibiuh.edu.cn:9192';
              if(location.origin!==host || !u || !p || !u.form || u.form!==p.form ||
                 u.form.method.toLowerCase()!=='post' || new URL(u.form.action).origin!==host ||
                 !u.getClientRects().length || !p.getClientRects().length) return false;
              const btn=u.form.querySelector('input[type=submit]');
              if(!btn || btn.disabled || btn.formAction && btn.hasAttribute('formaction') &&
                    new URL(btn.formAction).origin!==host) return false;'''
            if not self.window.evaluate_js('(()=>{'+guard+'return true})()'):
                raise Issue('Sign-in form unavailable. Check campus access.')
            script='(()=>{'+guard+'const pair='+json.dumps(pair)+''';
                u.value=pair.user; p.value=pair.password;
                for (const el of [u,p]) el.dispatchEvent(new Event('input',{bubbles:true}));
                btn.click(); return true})()'''
            if not self.window.evaluate_js(script):
                raise Issue('Sign-in form unavailable. Check campus access.')

    def call(self, action, arg=None):
        if not self.window:
            raise Issue('Connect your campus account first.')
        result=self.window.evaluate_js('('+SCRIPT+')('+json.dumps(action)+','+json.dumps(arg)+')')
        if not result:
            raise Issue('Print service unavailable. Check your connection.')
        if isinstance(result,dict) and result['stage'] in ('login','outside'):
            raise Issue('Session expired. Connect again.')
        return result

    def wait(self, stage, ready=False):
        end=time.monotonic()+16
        while time.monotonic()<end:
            time.sleep(.35)
            item=self.call('read')
            if item['stage']==stage and (not ready or item.get('ready')):
                return item
            if item.get('percent') and stage=='queue':
                self.progress='Uploading · '+item['percent']
        raise Issue('Print service unavailable. Check your connection.')

    def visit(self, page):
        self.call(page)
        return self.wait(page)

    def refresh(self):
        with self.lock:
            if self.window:
                self.route_check()
            if self.call('read')['stage'] in ('upload','copies'):
                raise Issue('Unfinished job. Disconnect and reconnect to check the queue.')
            summary=self.visit('summary')
            if not summary.get('balance'):
                raise Issue('Print service unavailable. Check your connection.')
            result=dict(balance=summary['balance'],when=time.strftime('%H:%M:%S'),
                        history=[],jobs=[],state='Updated',web=summary['web'])
            if summary.get('releasePage'):
                try:
                    result.update(self._held(self.visit('held')))
                except Issue:
                    result['state']='Partial · check queue'
            for page,key in [('history','history'),('queue','jobs')]:
                try:
                    data=self.visit(page)
                    result[key]=data[key]
                    if page=='queue' and self.pending:
                        self.match(data)
                except Issue:
                    result['state']='Partial · check '+page
                    break
            return reconcile(result)

    def _held(self,page):
        self._tickets.clear()
        items=[]
        rows=page.get('held',[])
        for row in rows:
            values=row['values']
            ticket=approval=None
            if (len(values)==5 and all(values[:2]) and sum(x['values']==values for x in rows)==1):
                if row.get('canCancel'):
                    ticket=secrets.token_hex(16)
                    self._tickets[ticket]=('cancel',values.copy())
                if row.get('canPrint') and all(values) and tuple(values) not in self._release_attempts:
                    approval=secrets.token_hex(16)
                    self._tickets[approval]=('approve',values.copy())
            items.append(dict(values=values,ticket=ticket,approval=approval))
        return dict(held=items,queueTime=time.strftime('%H:%M:%S'))

    def queues(self):
        with self.lock:
            self.route_check()
            data=self._held(self.visit('held'))
            data['jobs']=self.visit('queue')['jobs']
            if self.pending:
                self.match(data)
            return reconcile(data)

    def cancel(self,ticket):
        return self._act('cancel',ticket)

    def approve(self,ticket):
        return self._act('approve',ticket)

    def _act(self,action,ticket):
        with self.lock:
            grant=self._tickets.pop(ticket,None)
            if not grant or grant[0]!=action:
                raise Issue('Queue changed. Refresh and select the job again.')
            values=grant[1]
            route=self.route_check()
            latest=self.visit('held')
            matches=[r for r in latest['held'] if r['values']==values]
            permission='canCancel' if action=='cancel' else 'canPrint'
            if len(matches)!=1 or not matches[0].get(permission) or self.route_check()!=route:
                raise Issue('Queue changed. Refresh and select the job again.')
            self._tickets.clear()
            try:
                if action=='approve':
                    self._release_attempts.add(tuple(values))
                self.call(action,values)
            except Exception:
                # The navigation may finish before WebView returns the click result.
                # Never retry the action. Reconcile using fresh read-only pages.
                pass
            for delay in (.7,1.5,3):
                time.sleep(delay)
                try:
                    data=self.queues()
                except Exception:
                    break
                if not any(r['values']==values for r in data['held']):
                    matching=[r for r in data['jobs'] if r[1]==values[1]]
                    state=outcome(matching[0][4]) if len(matching)==1 else ''
                    notice=state if state in TERMINAL else 'No longer pending'
                    if self.pending==values[1]:
                        self.progress=notice
                        self.pending=None
                    return dict(**data,notice=notice)
            if action=='approve':
                raise Issue('Print release unconfirmed. Check the printer and refresh. Do not retry.')
            raise Issue('Cancellation unconfirmed. Refresh the queue.')

    def match(self, page):
        job=next((r for r in page['jobs'] if self.pending and self.pending == r[1].strip()),None)
        if job:
            state=outcome(job[4])
            self.progress=state+' · '+self.pending
            if state in TERMINAL:
                self.pending=None
            return job
        return None

    def submit(self, filename, encoded):
        if not self.lock.acquire(False):
            raise Issue('PaperCut is busy. No new submission.')
        try:
            if len(encoded)>LIMIT*4//3+4:
                raise Issue('File exceeds 12 MiB.')
            try:
                data=base64.b64decode(encoded,validate=True)
            except ValueError:
                raise Issue('Invalid file data.') from None
            self.progress='Validating document'
            ext,mime=validate(filename,data)
            key=hashlib.sha256(data).digest()
            if key in self.sent:
                raise Issue('Unknown or already attempted · check queue before retrying.')
            route=self.route_check()
            self.progress='Opening Web Print'
            if self.call('read')['stage'] in ('upload','copies'):
                raise Issue('Unfinished job. Disconnect and reconnect to check the queue.')
            page=self.visit('queue')
            if not page['web']:
                raise Issue('Web Print unavailable. Use Mobility Print manually.')
            self.call('wizard')
            self.wait('copies')
            self.call('next')
            self.wait('upload')
            self.pending='Hub-'+secrets.token_hex(5)+'.'+ext
            if self.route_check()!=route:
                raise Issue('Campus route changed. Reconnect before printing.')
            self.sent.add(key)
            self.progress='Preparing · '+self.pending
            self.call('drop',dict(name=self.pending,mime=mime,data=encoded))
            self.wait('upload',True)
            self.progress='Uploading · '+self.pending
            self.call('submit',self.pending)
            page=self.wait('queue')
            for _ in range(12):
                if self.match(page):
                    return reconcile(dict(state=self.progress,jobs=page['jobs']))
                time.sleep(1)
                page=self.call('read')
                if page['stage']!='queue':
                    break
            raise Issue('No matching receipt.')
        except Exception as e:
            if 'key' in locals() and key in self.sent:
                self.progress='Unknown or already attempted · check queue before retrying.'
            else:
                self.progress=str(e) if isinstance(e,Issue) else 'Portal unavailable. Check manually.'
            raise Issue(self.progress) from None
        finally:
            self.lock.release()
