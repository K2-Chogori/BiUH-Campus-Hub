"""Smoke-test our own WebView. Capture only after the privacy switch is active."""
from pathlib import Path
import time
import json
import sys
from main import launch, ROOT


def check(w,bridge):
    from System import Action
    from System.IO import MemoryStream
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
    def js(expr):
        return w.evaluate_js(expr)
    def image(name):
        time.sleep(.45)
        buf=MemoryStream()
        tasks=[]
        def capture():
            tasks.append(w.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,buf))
        w.native.Invoke(Action(capture))
        assert tasks[0].Wait(5000)
        (ROOT/'results/screenshots').mkdir(parents=True,exist_ok=True)
        (ROOT/'results/screenshots'/(name+'.png')).write_bytes(bytes(buf.ToArray()))
        buf.Dispose()
    try:
        for _ in range(80):
            if js("typeof api!=='undefined' && !!api && !!net.state && net.state!=='Unchecked' && cv.state!=='Loading' && cv.state!=='Not refreshed' && !net.busy"):
                break
            time.sleep(.5)
        assert js("!!api")
        if '--open-assignment' in sys.argv:
            assert js("cv.rows.some(r=>r.link)")
            import webbrowser
            from unittest.mock import patch
            dispatched=[]
            original=webbrowser.open
            def observed(link):
                ok=original(link)
                dispatched.append(ok)
                return ok
            with patch('main.webbrowser.open',side_effect=observed):
                js("show('learn'); document.querySelector('#tasks button').click()")
                for _ in range(30):
                    time.sleep(.2)
                    if dispatched:
                        break
                assert dispatched==[True]
            time.sleep(.8)
            print('Dispatched first real assignment via Open')
        js("document.getElementById('privacy').click()")
        assert js("hidden && !pr.balance && !selected")
        print('ready',js("({tasks:cv.rows.length,canvas:cv.state,network:net.state,pages:document.querySelectorAll('nav button').length})"))
        if js("net.network==='Dorm campus (wired)'"):
            assert js("$('ssid').textContent==='Dorm campus (wired)' && $('cards').textContent.includes('Dorm campus (wired)')")
            print('PASS confirmed dormitory Ethernet on dashboard and network page')
        for name in ('home','learn','net'):
            if js("locked('"+name+"')"):
                continue
            js("show('"+name+"')")
            assert js("!document.getElementById('"+name+"').hidden && document.body.scrollWidth<=innerWidth")
            if '--capture' in sys.argv:
                image(name)
        js("show('settings');pane('look')")
        for code,word in [('zh','设置'),('hant','設定'),('de','Einstellungen'),('en','Settings')]:
            js("$('language').value='"+code+"';changePrefs()")
            for _ in range(40):
                if js("document.querySelector('#settings h1').textContent")==word:
                    break
                time.sleep(.1)
            assert js("document.querySelector('#settings h1').textContent")==word
            js("$('theme').value='dark';changePrefs()")
            time.sleep(.35)
            assert js("document.documentElement.classList.contains('dark')")
            assert js("document.documentElement.scrollWidth<=innerWidth")
            if '--capture' in sys.argv and code in ('de','zh'):
                image('settings-'+code)
        sample="[getComputedStyle(document.body).backgroundColor,...['header','article','.hero','.icon','.campus g','.tag','#drop','button.primary','#learn button:not(.primary)','dialog button:not(.primary)'].map(s=>{const c=getComputedStyle(document.querySelector(s));return c.backgroundColor+c.backgroundImage+c.fill+c.color})]"
        colors_before=js(sample)
        js("document.querySelectorAll('#swatches button')[1].click()")
        time.sleep(.5)
        assert js("prefs.rgb.join(',')==='26,105,204'")
        colors_after=js(sample)
        assert len(colors_before)==11 and all(a!=b for a,b in zip(colors_before,colors_after))
        print('PASS theme changes all 11 sampled surfaces including Canvas and dialog secondary buttons')
        js("$('red').value='31';$('green').value='77';$('blue').value='152';$('applyRGB').click()")
        time.sleep(.5)
        assert js("prefs.rgb.join(',')==='31,77,152' && $('hex').textContent==='#1F4D98'")
        js("pane('services');$('interval').value='45';$('applyInterval').click()")
        time.sleep(.45)
        assert bridge._network.interval==45
        assert js("$('direct').checked")
        js("$('direct').click()")
        time.sleep(.45)
        assert js("!prefs.direct && prefs.direct_active")
        js("$('direct').click()")
        time.sleep(.4)
        js("$('language').value='zh';changePrefs()")
        time.sleep(.35)
        js("for(const b of document.querySelectorAll('.notice .close'))b.click();pane('windows')")
        time.sleep(.6)
        assert js("!$('windowsPane').hidden && !$('autostart').disabled")
        if '--capture' in sys.argv:image('windows')
        js("pane('services')")
        if '--capture' in sys.argv:image('services')
        js("$('language').value='en';changePrefs()")
        time.sleep(.45)
        print('PASS custom RGB, preset, 45s interval, direct mode and Windows controls')
        js("$('theme').value='light';changePrefs()")
        time.sleep(.4)
        assert not js("document.documentElement.classList.contains('dark')")
        light_before=js(sample)
        js("paint([145,69,175])")
        time.sleep(.4)
        assert all(a!=b for a,b in zip(light_before,js(sample)))
        js("paint(prefs.rgb)")
        print('PASS language selection x4 and light theme also changes all 11 surfaces')
        js("document.querySelector('footer').textContent='MOCK · ACCESS TEST';window.beforeTest=prefs;syncCampus(true);dismissed.clear();applyPrefs({...prefs,campus:false,campus_ready:false,canvas_ready:false})")
        assert js("$('navprint').disabled && $('navlearn').disabled && $('arm').disabled && $('notices').children.length===2")
        js("$('missing-campus').querySelector('.close').click()")
        assert js("!$('missing-campus') && $('navprint').disabled")
        js("applyPrefs({...prefs,campus:false,campus_ready:true,canvas_ready:false})")
        assert js("!$('navprint').disabled && $('arm').disabled && $('navlearn').disabled")
        print('MOCK PASS session-only sign-in enables printing but cannot arm recovery')
        js("applyPrefs({...prefs,campus:true,campus_ready:true,canvas_ready:false})")
        assert js("!$('navprint').disabled && !$('arm').disabled && $('navlearn').disabled && !!$('missing-canvas')")
        js("applyPrefs({...prefs,campus:false,campus_ready:false,canvas_ready:true})")
        assert js("$('navprint').disabled && !$('navlearn').disabled && !$('missing-canvas') && !!$('missing-campus')")
        js("applyPrefs({...prefs,campus_ready:true,canvas_ready:true})")
        assert js("!$('navprint').disabled && !$('navlearn').disabled && !$('notices').children.length")
        print('MOCK PASS four access combinations, dismiss and auto-close')
        js("lastQueue=Date.now();show('print');paper('read')")
        time.sleep(.7)
        assert js("!!pr.error && !busy")
        js("choose(new File(['invalid'],'invalid.exe'))")
        assert js("!selected && $('send').disabled")
        from unittest.mock import Mock
        bridge._printer.window=Mock()
        js("document.querySelector('footer').textContent='MOCK · PRINT TEST';pr={balance:'MOCK'};busy=true;renderPaper();busy=false")
        js("choose(new File(['test'],'test.pdf'));$('send').click()")
        assert js("$('ask').open")
        js("$('ask').close('cancel')")
        time.sleep(.3)
        assert not bridge._printer.sent
        # Simulate only the portal endpoint. The file, confirm modal, bridge,
        # decoder, validation and duplicate guard all run in the desktop client.
        from unittest.mock import patch,Mock
        import base64
        from tools.test_sheet import sheet
        data=base64.b64encode(sheet()).decode()
        p=bridge._printer
        original_route=p.route_check
        p.route_check=Mock(return_value={})
        fake=Mock(return_value={'stage':'summary'})
        def wait(page,*args):
            return {'jobs':[['',p.pending,'','','Held in a queue']]}
        assert isinstance(p.window,Mock)
        js("pr={balance:'MOCK'}")
        with patch.object(p,'call',fake),patch.object(p,'wait',wait),patch.object(p,'visit',return_value={'web':True}),patch.object(p,'queues',return_value={'held':[],'jobs':[]}) as queue_read:
            js('''(()=>{const dt=new DataTransfer();dt.items.add(new File([Uint8Array.from(atob("'''+data+'''"),c=>c.charCodeAt(0))],"sample.pdf",{type:"application/pdf"}));$('drop').dispatchEvent(new DragEvent("drop",{dataTransfer:dt,bubbles:true,cancelable:true}));$('send').click();$('ask').close("ok")})()''')
            for _ in range(50):
                time.sleep(.1)
                if p.sent and queue_read.called and not js("busy"):
                    break
            assert len(p.sent)==1 and p.progress.startswith('Held')
            queue_read.assert_called_once()
            assert sum(c.args[0]=='submit' for c in fake.call_args_list)==1
        # Exercise the real queue UI against an isolated, synthetic job.
        with patch.object(p,'cancel',return_value={'held':[], 'jobs':[], 'notice':'Cancelled'}) as cancel:
            js("""$('queueFilter').selectedIndex=0;pr={balance:'MOCK',held:[{values:['12:00','example.pdf','Sample','1','0.05'],ticket:'simulated'}]};renderPaper()""")
            assert js("hidden && $('heldJobs').querySelector('button').disabled && !$('heldJobs').textContent.includes('example.pdf')")
            js("$('privacy').click();$('heldJobs').querySelector('button').click()")
            assert js("$('ask').open && $('qtext').textContent.includes('example.pdf')")
            js("$('ask').close('cancel')")
            time.sleep(.25)
            cancel.assert_not_called()
            js("$('heldJobs').querySelector('button').click();$('ask').close('ok')")
            for _ in range(50):
                time.sleep(.1)
                if js("!busy && queueNotice==='Cancelled' && pr.held.length===0"):
                    break
            assert js("!busy && queueNotice==='Cancelled' && pr.held.length===0")
            cancel.assert_called_once_with('simulated')
            js("$('privacy').click()")
            print('MOCK PASS queue privacy, dismiss, single confirmed cancellation and status')
        with patch.object(p,'approve',return_value={'held':[], 'jobs':[], 'notice':'No longer pending'}) as approve:
            js("""queueNotice='';pr={balance:'MOCK',state:'Updated',when:'12:01',queueTime:'12:01',held:[{values:['12:00','Example.pdf','Test printer','1','0.05'],ticket:'simulated',approval:'permit'}],processing:[],jobs:[['11:30','Old.pdf','1','0.05','已取消: Canceled at release station']]};lastQueue=Date.now();renderPaper()""")
            assert js("hidden && $('heldJobs').querySelector('.approve').disabled")
            js("$('privacy').click()")
            assert js("!$('heldJobs').textContent.includes('Old.pdf') && $('jobs').textContent.includes('Canceled at release station') && $('queueCount').textContent==='1'")
            for lang in ('zh','hant','de','en'):
                js("applyPrefs({...prefs,language:'"+lang+"'})")
                for width in ('560px',''):
                    js("$('heldJobs').style.maxWidth='"+width+"'")
                    assert js("""(()=>{
                        const el=$('heldJobs'), cell=el.querySelector('td:last-child');
                        const a=cell.querySelector('.cancelJob').getBoundingClientRect();
                        const b=cell.querySelector('.approve').getBoundingClientRect();
                        return a.width>0 && b.width>0 && Math.abs(a.top-b.top)<1 &&
                            a.right+7<=b.left && b.right<=cell.getBoundingClientRect().right &&
                            el.scrollWidth<=el.clientWidth+1
                    })()"""), (lang,width)
            print('MOCK PASS cancel and approve share one row in 4 languages at normal and 560px table widths')
            if '--capture' in sys.argv or '--capture-queue' in sys.argv:
                js("lastProgress='Held for release';applyPrefs({...prefs,language:'zh'});document.querySelector('footer').textContent='模拟测试 · MOCK';window.scrollTo(0,0)")
                image('queue-demo')
                js("applyPrefs({...prefs,language:'en'})")
            js("$('heldJobs').querySelector('.approve').click()")
            assert js("$('ask').open && $('qtext').textContent.includes('charge') && $('qtext').textContent.includes('Test printer')")
            js("$('ask').close('cancel')")
            time.sleep(.25)
            approve.assert_not_called()
            js("$('heldJobs').querySelector('.approve').click();$('ask').close('ok')")
            for _ in range(40):
                time.sleep(.1)
                if js("!busy && queueNotice==='No longer pending'"):break
            approve.assert_called_once_with('permit')
            assert js("pr.held.length===0")
            js("$('privacy').click();syncCampus(false)")
            assert js("$('navprint').disabled && $('send').disabled && $('file').disabled && $('cards').firstChild.getAttribute('aria-disabled')==='true' && !!$('campus-offline') && !$('navlearn').disabled")
            if '--capture' in sys.argv:
                offline=dict(bridge._network.snapshot(),state='Unsupported',network='Unknown',campus=False)
                with patch.object(bridge._network,'snapshot',return_value=offline):
                    js("net={...net,state:'Unsupported',network:'Unknown',campus:false};cv={state:'Updated',rows:[],when:'12:00',courses:0,review:0,errors:[],seconds:0};applyPrefs({...prefs,language:'zh'});show('home');document.querySelector('footer').textContent='模拟测试 · MOCK'")
                    image('offline-demo')
                    js("applyPrefs({...prefs,language:'en'})")
            js("syncCampus(true)")
            assert js("!$('navprint').disabled && !$('campus-offline')")
            print('MOCK PASS active queue vs cancelled history, approval warning, dismissal, one confirmation, campus gates')
        # Run the portal row selector in an isolated synthetic DOM. No school requests.
        from src.printing import SCRIPT
        simulation="""(()=>{
          const location={origin:'https://papercut.hibiuh.edu.cn:9192'};
          const root=window.document.createElement('div');
          root.style='position:absolute;left:-5000px;top:0';
          window.document.body.append(root);
          root.innerHTML='<div id="linkUserSummary"></div><table class="results"><tr><th class="actionColumnHeader">Action</th></tr><tr>'+
          ['date','document','printer','pages','cost'].map((v,i)=>'<td class="'+v+'ColumnValue">'+(i+1)+'</td>').join('')+
          '<td class="actionColumnValue"><a href="'+location.origin+'/example1">打印</a><a href="'+location.origin+'/example2">取消</a></td></tr></table>';
          const document=root, clicks=[];
          root.addEventListener('click',e=>{e.preventDefault();clicks.push(e.target.textContent)});
          const adapter=("""+SCRIPT+""");
          try{
            const row=adapter('read').held[0];
            if(!row.canPrint||!row.canCancel)return false;
            if(adapter('approve',['wrong']))return false;
            if(!adapter('approve',row.values)||!adapter('cancel',row.values))return false;
            root.querySelector('a').href='https://other.invalid/';
            return !adapter('approve',row.values)&&clicks.join(',')==='打印,取消'
          }finally{root.remove()}
        })()"""
        assert js(simulation)
        print('MOCK PASS portal selector binds approve and cancel to separate same-origin controls')
        p.route_check=original_route
        js("pr={};renderPaper();document.querySelector('footer').textContent='UI TEST'")
        p.window=None
        p.progress='No submission'
        print('MOCK PASS client drag, confirm, PDF validation, single adapter call and held receipt')

        # Exercise settings against an in-memory vault and a stubbed login only.
        from src.printing import Issue
        from src.settings import Settings
        snapshot=bridge._settings
        def until(condition):
            for _ in range(60):
                time.sleep(.1)
                if js(condition):
                    return
            raise AssertionError(condition)
        items={}
        vault=Mock()
        vault.get_password.side_effect=lambda s,k:items.get((s,k))
        vault.set_password.side_effect=lambda s,k,v:items.update({(s,k):v})
        bridge._settings=Settings(snapshot.path.parent,vault)
        from src import account
        force_backup=patch('src.account.verify',side_effect=account.Unavailable)
        simulated_verify=force_backup.start()
        try:
            js("document.querySelector('footer').textContent='MOCK · ACCOUNT TEST';show('settings');pane('account');applyPrefs(beforeTest)")
            assert js("$('saveCampus').disabled && $('sessionCampus').disabled")
            def form():
                js("$('loginId').value='example';$('loginPwd').value='sample';$('loginPwd').dispatchEvent(new Event('input'))")
                assert js("!$('saveCampus').disabled")
            def accepted(pair):
                time.sleep(.35)
                p.window=Mock()
                return dict(balance='MOCK',state='Updated',jobs=[],held=[])
            with patch.object(p,'connect',side_effect=Issue('Sign-in not confirmed. Check credentials or additional authentication.')) as rejected:
                form()
                js("$('saveCampus').click()")
                until("!changingCampus && $('accountPrint').textContent.includes('New account not applied') && $('accountPrint').textContent.includes('Sign-in not confirmed')")
                assert js("$('navprint').disabled && $('saveCampus').disabled && !$('loginPwd').value")
                assert not items
                rejected.assert_called_once()
            bridge._verification_after=0
            with patch.object(p,'connect',side_effect=accepted) as verified:
                form()
                js("$('saveCampus').click();$('saveCampus').click()")
                assert js("changingCampus && $('saveCampus').disabled && $('accountPrint').textContent.includes('Verifying')")
                until("!changingCampus && prefs.campus && pr.balance==='MOCK' && !locked('print')")
                assert items and js("!$('missing-campus') && $('accountPrint').textContent.includes('Connected')")
                js("show('print');paper('disconnect')")
                until("!busy && !pr.balance")
                js("show('home');show('print');applyPrefs(prefs)")
                time.sleep(.35)
                verified.assert_called_once()
                js("autoPrint();autoPrint()")
                until("!busy && pr.balance==='MOCK'")
                assert verified.call_count==2
                js("show('settings');pane('account')")
                form()
                js("$('sessionCampus').click()")
                until("!changingCampus && prefs.campus_session && pr.balance==='MOCK'")
                assert verified.call_count==3 and vault.set_password.call_count==1
                js("paper('disconnect')")
                until("!busy && !pr.balance")
                from src.printing import AwaitCampus
                verified.side_effect=AwaitCampus('Connect to the campus network to use printing.')
                js("autoPrint()")
                until("!busy && !!pr.await_campus")
                verified.side_effect=Issue('Sign-in not confirmed. Check credentials or additional authentication.')
                js("show('print')")
                until("!busy && !!pr.error && !pr.await_campus")
                js("show('home');show('print');poll()")
                time.sleep(.4)
                assert verified.call_count==5
                js("syncCampus(false);show('settings');pane('account')")
                verified.reset_mock()
                simulated_verify.side_effect=None
                bridge._verification_after=0
                form()
                js("$('sessionCampus').click()")
                until("!changingCampus && validatedBy==='Canvas' && prefs.campus_session && $('navprint').disabled")
                verified.assert_not_called()
                js("syncCampus(true)")
                print('MOCK PASS Canvas account verification off campus while printing stays locked')
                print('MOCK PASS pre-login route deferral and no replay after rejection')
                print('MOCK PASS refusal before save, verified save and session, single login, disconnect and auto-connect')
        finally:
            force_backup.stop()
            p.disconnect()
            bridge._session_pair=None
            bridge._settings=snapshot
            js("pr={};applyPrefs(beforeTest);document.querySelector('footer').textContent='UI TEST'")
        js("show('net');$('watch').click()")
        time.sleep(2)
        assert bridge._network.snapshot()['monitoring']
        js("network('stop')")
        time.sleep(.5)
        assert not bridge._network.snapshot()['monitoring']
        print('PASS five views, print error isolation, invalid extension, confirm cancellation, monitor start/stop')
        if '--portal' in sys.argv:
            bridge._printer.open()
            assert bridge._printer.window.hidden
            time.sleep(4)
            try:
                bridge._printer.refresh()
                print('Portal already signed in')
            except Exception as exc:
                print('Portal state',type(exc).__name__,str(exc)[:55])
            assert bridge._printer.window
            assert bridge._printer.window.evaluate_js("typeof window.pywebview.api.paper")== "undefined"
            print('PASS isolated portal window')
    except Exception as ex:
        global failed
        failed=True
        print('FAIL',type(ex).__name__)
        import traceback
        traceback.print_exc()
    finally:
        w.destroy()


if __name__=='__main__':
    failed=False
    import tempfile
    from src.settings import Settings
    from unittest.mock import Mock
    with tempfile.TemporaryDirectory() as tmp:
        vault=Mock(get_password=Mock(return_value=None))
        if '--open-assignment' in sys.argv:
            # Only this explicit option permits reading the user's Hub Canvas entry.
            def canvas_only(service,user):
                return Settings().vault.get_password(service,user) if service=='BiUHCampusHub.canvas' else None
            vault.get_password.side_effect=canvas_only
        launch(check,Settings(Path(tmp),vault))
    sys.exit(int(failed))
