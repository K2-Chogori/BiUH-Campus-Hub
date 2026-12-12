"""Interactive, read-only end-to-end check. No upload or release commands."""
from datetime import datetime
import json
from pathlib import Path
import time
from main import ROOT, launch


def check(w,bridge):
    from System import Action
    from System.IO import MemoryStream
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
    def js(expr):
        return w.evaluate_js(expr)
    try:
        time.sleep(1)
        js("if(!hidden)$('privacy').click(); show(prefs.campus_ready?'print':'settings')")
        for _ in range(420):
            time.sleep(1)
            p=bridge._printer
            if js("!!pr.balance && !busy && !$('print').hidden"):
                break
        else:
            return
        assert p.window and p.window.hidden
        js("if(!hidden)$('privacy').click()")
        start=time.perf_counter()
        js("paper('read')")
        for _ in range(90):
            time.sleep(.4)
            if js('!busy'):
                break
        assert js('hidden && !selected && !!pr.balance && !busy')
        values=js("({state:pr.state,history:pr.history.length,jobs:pr.jobs.length,web:pr.web,held:pr.jobs.some(r=>/held in a queue|保留在队列/i.test(r[4]))})")
        values.update(background=True,at=datetime.now().astimezone().isoformat(timespec='seconds'),
                      seconds=round(time.perf_counter()-start,3))
        print(values,flush=True)
        assert values['state']=='Updated'
        # Independent comparison to the visible desktop cells. Never persist their text.
        hist=p.visit('history')
        official=p.window.evaluate_js("""[...document.querySelectorAll('td.usageDateColumnValue')].map(
            t=>[0,5,3,4,7].map(i=>t.parentNode.cells[i].innerText.trim()))""")
        values['matching_rows']=sum(x==y for x,y in zip(official,hist['history']))
        account=p.visit('summary')
        values['balance_matches']=account['balance']==p.window.evaluate_js("document.querySelector('.stat-bal .val').textContent.trim()")
        assert js("hidden && $('balance').textContent===tr('Hidden') && !document.querySelector('table')")
        buf=MemoryStream()
        tasks=[]
        def capture():
            tasks.append(w.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,buf))
        w.native.Invoke(Action(capture))
        assert tasks[0].Wait(5000)
        (ROOT/'results/screenshots').mkdir(parents=True,exist_ok=True)
        (ROOT/'results/screenshots/client.png').write_bytes(bytes(buf.ToArray()))
        buf.Dispose()
        (ROOT/'results/client.json').write_text(json.dumps(values,indent=2),encoding='utf-8')
    except Exception as e:
        print(type(e).__name__,flush=True)
    finally:
        w.destroy()


if __name__=='__main__':
    launch(check)
