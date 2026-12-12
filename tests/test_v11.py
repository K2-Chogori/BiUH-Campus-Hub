import json
import os
import threading
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock,MagicMock
from main import Bridge
from src import canvas,windows,printing,network
from src.settings import Settings


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.settings=Settings(self.root,Mock(get_password=Mock(return_value=None)))

    def test_no_ambient_canvas(self):
        with patch.dict(os.environ,{'CANVAS_TOKEN':'unused'}),patch('keyring.backends.Windows.WinVaultKeyring.get_password') as read:
            self.assertRaises(canvas.CanvasError,canvas.client)
            b=Bridge(self.settings)
            self.assertFalse(b.settings()['canvas_ready'])
            self.assertIsNone(b.assignments()['when'])
            read.assert_not_called()

    def test_preferences_migration(self):
        self.settings.path.write_text(json.dumps(dict(theme='dark',language='de',dorm_vault=False)))
        s=Settings(self.root,self.settings.vault)
        self.assertEqual(s.prefs['theme'],'dark')
        self.assertTrue(s.prefs['direct'])
        self.assertEqual(s.prefs['interval'],30)
        self.assertFalse(s.prefs['silent'])

    def test_values_roundtrip(self):
        self.settings.preferences('system','zh',dict(silent=True,direct=False,rgb=[0,119,255],interval=42))
        self.settings.preferences('dark','hant')
        s=Settings(self.root,self.settings.vault)
        self.assertEqual(s.prefs,self.settings.prefs)
        self.assertEqual(s.prefs['rgb'],[0,119,255])
        self.assertEqual(s.prefs['interval'],42)
        self.assertFalse(s.prefs['direct'])
        self.assertTrue(s.prefs['silent'])

    def test_invalid_prefs(self):
        for bad in [dict(interval=9),dict(interval=3601),dict(interval=1.5),dict(rgb=[255,-1,1]),
                    dict(rgb=[1,256,0]),dict(rgb=[0,1]),dict(rgb=[True,1,3]),dict(direct=1),dict(silent='yes')]:
            self.assertRaises(ValueError,self.settings.preferences,'light','en',bad)

    def test_shortcuts_in_temporary_folders(self):
        paths={key:self.root/key/'BiUH Campus Hub.lnk' for key in ('desktop','start_menu')}
        with patch.object(windows,'shortcut_paths',return_value=paths):
            for k,path in paths.items():
                self.assertTrue(windows.shortcut(k))
                content=path.read_bytes()
                self.assertTrue(len(content)>100)
                self.assertFalse(windows.shortcut(k))
                self.assertEqual(content,path.read_bytes())
            self.assertTrue(all(windows.shortcut_state().values()))
            self.assertRaises(ValueError,windows.shortcut,'elsewhere')

    def test_registry_toggle_no_real_changes(self):
        store={}
        with patch.object(windows,'winreg') as reg:
            def get(h,k):
                if k not in store: raise FileNotFoundError
                return store[k],1
            reg.QueryValueEx.side_effect=get
            reg.SetValueEx.side_effect=lambda h,k,x,t,v:store.update({k:v})
            reg.DeleteValue.side_effect=lambda h,k:store.pop(k)
            self.assertEqual(windows.startup_state(),'off')
            windows.startup(True)
            self.assertTrue(store[windows.ENTRY].endswith('" --autostart'))
            self.assertIn('pythonw.exe',store[windows.ENTRY])
            windows.startup(False)
            self.assertFalse(store)
            store[windows.ENTRY]='another path'
            self.assertRaises(PermissionError,windows.startup,False)
            self.assertEqual(store[windows.ENTRY],'another path')

    def test_changed_delay_wakes_monitor(self):
        m=network.Monitor()
        first=threading.Event()
        second=threading.Event()
        def check():
            (second if first.is_set() else first).set()
        m.check=check
        m.watch(True)
        self.addCleanup(m.watch,False)
        self.assertTrue(first.wait(1))
        # Advance only the monitor clock to avoid real traffic or a ten-second sleep.
        start=time.monotonic()
        time.sleep(.04)
        with patch.object(network,'time',Mock(monotonic=Mock(return_value=start+11))):
            m.set_interval(10)
            self.assertTrue(second.wait(1))
            m.watch(False)
        self.assertFalse(m.enabled)


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.p=printing.Printer()
        self.p.route_check=Mock(return_value={'idx':7})
        self.row={'values':['12:10','demo.pdf','queue','1','0.05'],'canCancel':True}
        self.page={'held':[self.row]}
        self.ticket=self.p._held(self.page)['held'][0]['ticket']
        self.p.call=Mock(return_value=True)
        self.p.visit=Mock(return_value=self.page)
        self.p.queues=Mock(return_value={'held':[],'jobs':[['12:10','demo.pdf','1','0.05','Cancelled']]})
        mocked=patch('src.printing.time.sleep')
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_one_cancel_and_no_replay(self):
        result=self.p.cancel(self.ticket)
        self.assertEqual(result['notice'],'Cancelled')
        self.assertRaises(printing.Issue,self.p.cancel,self.ticket)
        self.p.call.assert_called_once_with('cancel',self.row['values'])

    def test_duplicates_or_unavailable_disabled(self):
        for rows in [[self.row,self.row],[dict(self.row,canCancel=False)]]:
            rendered=self.p._held({'held':rows})
            self.assertTrue(all(not r['ticket'] for r in rendered['held']))

    def test_changed_row_refused(self):
        self.row['values'][1]='changed'
        self.assertRaises(printing.Issue,self.p.cancel,self.ticket)
        self.p.call.assert_not_called()

    def test_refresh_invalidates_ticket(self):
        self.p._held(self.page)
        self.assertRaises(printing.Issue,self.p.cancel,self.ticket)
        self.p.call.assert_not_called()

    def test_read_retries_only(self):
        self.p.queues.return_value={'held':[self.row],'jobs':[]}
        self.assertRaises(printing.Issue,self.p.cancel,self.ticket)
        self.assertEqual(self.p.call.call_count,1)
        self.assertEqual(self.p.queues.call_count,3)

    def test_removal_without_confirmation(self):
        self.p.queues.return_value={'held':[],'jobs':[]}
        self.assertEqual(self.p.cancel(self.ticket)['notice'],'No longer pending')

    def test_route_changed(self):
        self.p.route_check.side_effect=[{'idx':7},{'idx':3}]
        self.assertRaises(printing.Issue,self.p.cancel,self.ticket)
        self.p.call.assert_not_called()

    def test_noncampus_no_login(self):
        with patch('src.network.current',return_value={'kind':'wifi','campus':False}),patch.object(self.p,'open') as op:
            self.p.route_check=printing.require_campus
            self.assertRaises(printing.Issue,self.p.connect,dict(user='sample',password='mock'))
            op.assert_not_called()

    def test_campus_route(self):
        with patch('src.network.current',return_value={'kind':'ethernet','campus':True}):
            self.assertTrue(printing.require_campus()['campus'])
