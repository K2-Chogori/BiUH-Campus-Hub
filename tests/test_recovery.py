"""Offline NAC and task lifecycle tests. No Windows task, real account or print service."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs
from src import managed, network, transport
from src.settings import Settings

REAL_LOGIN=transport.login
STUDENT=dict(kind='wifi',ssid=network.STUDENT,campus=True,idx=3,ip='192.0.2.1',dns='192.0.2.2',key='test')
PORTAL='https://nac.hibiuh.edu.cn:19008/auth'
PAGE=PORTAL+'?pushPageId=1&uaddress=192.0.2.1&ac-ip=192.0.2.3'


class Challenge(unittest.TestCase):
    def test_ssid_and_blank_echo(self):
        for echo in ('&ssid=BiUH-Student',''):
            responses=[(302,{'Location':PAGE+echo},''),(200,{},'{"errorcode":0}')]
            with patch.object(transport,'request',side_effect=responses) as req:
                self.assertEqual(transport.login(STUDENT,PORTAL,lambda:dict(user='test',password='test'),lambda:True),'0')
                fields=parse_qs(req.call_args.args[3].decode(),keep_blank_values=True)
                self.assertEqual(fields['ssid'],[network.STUDENT if echo else ''])

    def test_reject_mismatch_and_duplicates(self):
        source=Mock()
        for suffix in ('&ssid=BiUH-Dorm','&ssid=Guest','&ssid=&ssid=BiUH-Student','&uaddress=192.0.2.1'):
            with patch.object(transport,'request',return_value=(302,{'Location':PAGE+suffix},'')) as req:
                self.assertRaises(transport.RouteChange,transport.login,STUDENT,PORTAL,source,lambda:True)
                req.assert_called_once()
        with patch.object(transport,'request') as req:
            self.assertRaises(transport.RouteChange,transport.login,STUDENT,PORTAL+'?ssid=Guest',source,lambda:True)
            req.assert_not_called()
        source.assert_not_called()

    def test_disarm_after_lookup(self):
        with patch.object(transport,'request',return_value=(302,{'Location':PAGE},'')) as req:
            self.assertRaises(transport.RouteChange,transport.login,STUDENT,PORTAL,
                              lambda:dict(user='test',password='test'),Mock(side_effect=[True,False]))
            req.assert_called_once()


class Managed(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.cfg=self.path/'config.json'
        creds=self.path/'sample.xml'
        creds.touch()
        managed.write(self.cfg,{'credentials_path':str(creds)})
        self.proxy=managed.Background(self.path)
        self.prefs=Settings(self.path,Mock())
        self.proxy.settings=self.prefs
        self.worker=self.create()
        self.proxy.arm(True)
        self.route=self.start_patch('src.network.current',STUDENT)
        self.probe=self.start_patch('src.transport.probe',('online',None))
        self.login=self.start_patch('src.transport.login','0')

    def start_patch(self,name,value):
        p=patch(name,return_value=value)
        self.addCleanup(p.stop)
        return p.start()

    def create(self):
        worker=managed.Worker(self.path,self.cfg,lambda:self.prefs)
        worker.m.handle=1
        return worker

    def finish(self):
        self.worker.tick()
        if self.worker.job:
            self.worker.job.join(3)
            self.assertFalse(self.worker.job.is_alive())
            self.worker.tick()
        return self.proxy.snapshot()

    def test_student_verified_and_restarted(self):
        self.probe.side_effect=[('portal',PORTAL),('online',None),('online',None)]
        s=self.finish()
        self.assertEqual((s['network'],s['state']),(network.STUDENT,'Online'))
        self.assertIn('Verified',s['recovery'])
        self.assertTrue(s['armed'])
        self.worker=self.create()
        later=self.finish()
        self.assertGreater(later['check_id'],s['check_id'])
        self.assertEqual(later['recovery'],s['recovery'])
        self.assertGreater(self.worker.m.next_try,time.monotonic())
        self.login.assert_called_once()

    def test_stop_survives_restart_and_manual_check(self):
        self.finish()
        self.proxy.watch(False)
        self.worker=self.create()
        self.assertFalse(self.finish()['monitoring'])
        self.route.assert_called_once()
        self.proxy.check()
        self.probe.return_value=('portal',PORTAL)
        self.assertEqual(self.finish()['state'],'Portal detected')
        self.proxy.watch(True)
        self.assertFalse(self.finish()['armed'])
        self.login.assert_not_called()

    def test_rejection_persists(self):
        self.probe.return_value=('portal',PORTAL)
        self.login.return_value='1001'
        self.assertFalse(self.finish()['armed'])
        self.worker=self.create()
        self.assertFalse(self.finish()['armed'])
        self.login.assert_called_once()
        self.proxy.arm(True)
        self.assertEqual(self.finish()['state'],'Backoff')
        self.login.assert_called_once()

    def test_during_check_disarm_stops_login(self):
        def login(card,page,path,allowed):
            self.proxy.arm(False)
            if not allowed():
                raise transport.RouteChange
            return '0'
        self.probe.return_value=('portal',PORTAL)
        self.login.side_effect=login
        self.assertEqual(self.finish()['state'],'Needs user')
        self.assertFalse(self.proxy.snapshot()['armed'])

    def test_interval_and_credential_source(self):
        self.finish()
        self.prefs.prefs.update(interval=10)
        self.worker.finished-=11
        self.assertEqual(self.finish()['interval'],10)
        self.assertEqual(self.route.call_count,2)
        self.proxy.command(vault=False)
        self.assertFalse(self.finish()['armed'])

    def test_configuration_switch_invalidates_permission(self):
        self.finish()
        managed.write(self.cfg,{})
        self.assertFalse(self.worker.permitted())

    def test_stale_status_is_not_online(self):
        self.finish()
        managed.write(self.proxy.status,managed.read(self.proxy.status)|dict(heartbeat=0))
        s=self.proxy.snapshot()
        self.assertFalse(s['campus'] or s['armed'])
        self.assertTrue(s['requested'])
        self.proxy.arm(False)
        self.assertFalse(self.proxy.snapshot()['requested'])
        self.assertEqual(s['state'],'Unknown')

    def test_desktop_close_does_not_stop_worker(self):
        from main import Bridge
        b=Bridge(self.prefs)
        b._network=self.proxy
        b._close()
        self.assertTrue(self.finish()['armed'])

    def test_only_hub_campus_account_after_challenge(self):
        self.prefs.secret=Mock(return_value=None)
        self.finish()
        self.prefs.secret.assert_not_called()
        self.probe.return_value=('portal',PORTAL)
        self.proxy.check()
        self.login.side_effect=REAL_LOGIN
        with patch.object(transport,'request',return_value=(302,{'Location':PAGE},'')) as req, patch.object(transport,'run_ps') as ps:
            result=self.finish()
            req.assert_called_once()
            ps.assert_not_called()
        self.prefs.secret.assert_called_once_with('campus')
        self.assertFalse(result['armed'])
        self.assertEqual(result['state'],'Needs user')

    def test_end_to_end_only_saved_pair_reaches_mock_nac(self):
        self.login.side_effect=REAL_LOGIN
        self.prefs.secret=Mock(return_value=dict(user='campus-demo',password='demo-value'))
        self.probe.side_effect=[('portal',PORTAL),('online',None)]
        replies=[(302,{'Location':PAGE+'&ssid=BiUH-Student'},''),(200,{},'{"errorcode":0}')]
        with patch.object(transport,'request',side_effect=replies) as req,patch.object(transport,'run_ps') as ps:
            result=self.finish()
        self.prefs.secret.assert_called_once_with('campus')
        ps.assert_not_called()
        self.assertEqual(req.call_count,2)
        self.assertEqual(req.call_args.args[2],'POST')
        fields=parse_qs(req.call_args.args[3].decode())
        self.assertEqual((fields['userName'],fields['userPass']),(['campus-demo'],['demo-value']))
        self.assertIn('Verified',result['recovery'])
        for path in self.path.glob('*.json'):
            text=path.read_text(encoding='utf-8')
            self.assertNotIn('demo-value',text)
            self.assertNotIn('campus-demo',text)

    def test_switch_after_lookup_stops_post(self):
        self.login.side_effect=REAL_LOGIN
        self.prefs.secret=Mock(return_value=dict(user='campus-demo',password='demo-value'))
        self.probe.return_value=('portal',PORTAL)
        self.route.side_effect=[STUDENT,STUDENT,dict(STUDENT,ssid=network.DORM)]
        with patch.object(transport,'request',return_value=(302,{'Location':PAGE},'')) as req:
            result=self.finish()
        self.prefs.secret.assert_called_once_with('campus')
        req.assert_called_once()
        self.assertFalse(result['campus'])
        self.assertEqual(result['state'],'Needs user')

    def test_session_only_account_cannot_arm(self):
        from main import Bridge
        self.prefs.vault.get_password.return_value=None
        b=Bridge(self.prefs)
        b._session_pair=dict(user='demo',password='test')
        self.assertIn('Save a campus account',b.network('arm'))

    def test_other_process_owns_mutex(self):
        with patch('src.managed.claim',return_value=None):
            self.assertEqual(self.worker.run(),2)
        self.route.assert_not_called()
