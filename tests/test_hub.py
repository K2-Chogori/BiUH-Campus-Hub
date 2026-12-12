import base64
from datetime import datetime, timezone
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from PIL import Image
from src import canvas, printing, network, transport
from tools.test_sheet import sheet

PORTAL='https://nac.hibiuh.edu.cn:19008/auth'
CARD=dict(ip='192.0.2.1',idx=3,dns='192.0.2.2',ssid=network.DORM,kind='wifi',campus=True,key='mock')


class Recovery(unittest.TestCase):
    def setUp(self):
        self.m=network.Monitor()
        self.m.settings=Mock()
        self.m.enabled=True
        self.m.handle=1
        def mock(path, val):
            p=patch(path,return_value=val)
            self.addCleanup(p.stop)
            return p.start()
        self.current=mock('src.network.current',CARD)
        self.probe=mock('src.transport.probe',('portal',PORTAL))
        self.login=mock('src.transport.login','0')

    def test_legacy_mutex(self):
        self.m.handle=None
        self.m.enabled=False
        with patch('src.network.claim',return_value=None):
            self.assertIn('Another monitor',self.m.arm(True))
        self.m.check()
        self.login.assert_not_called()

    def test_unsupported_and_missing_domain(self):
        for card in [None,{},dict(CARD,ssid='Guest'),dict(CARD,campus=False),
                     dict(CARD,kind='ethernet'),dict(CARD,ssid=network.STUDENT,campus=False)]:
            self.current.return_value=card
            self.m.check()
            self.assertIn(self.m.info['state'],('Link down','Unsupported','Needs user'))
        self.login.assert_not_called()

    def test_wired_binding(self):
        cfg={'wired_dorm':network.fingerprint(CARD)}
        self.assertEqual(network.identify(dict(CARD,kind='ethernet'),cfg),network.DORM)
        self.assertEqual(network.identify(dict(CARD,kind='ethernet',key='new'),cfg),'Unknown')

    def test_wired_label_is_not_a_wifi_ssid(self):
        self.m.cfg['wired_dorm']=network.fingerprint(CARD)
        self.current.return_value=dict(CARD,kind='ethernet',ssid='')
        self.probe.return_value=('online',None)
        self.m.check()
        self.assertEqual(self.m.info['network'],network.WIRED_DORM)
        self.assertNotIn(network.DORM,self.m.log[0])
        self.assertEqual(self.m.info['state'],'Online')
        self.current.return_value=CARD
        self.m.check()
        self.assertEqual(self.m.info['network'],network.DORM)
        self.login.assert_not_called()

    def test_campus_ethernet_requires_own_binding(self):
        self.current.return_value=dict(CARD,kind='ethernet',ssid='')
        self.m.check()
        self.assertEqual(self.m.info['network'],'Campus Ethernet (unbound)')
        self.assertEqual(self.m.info['state'],'Unsupported')
        self.login.assert_not_called()

    def test_dns_server_and_redirect(self):
        for result in [('server',None),('unknown',None),('portal','https://other.invalid:19008/')]:
            self.probe.return_value=result
            self.m.check()
            self.assertIn(self.m.info['state'],('Degraded','Server error'))
        self.probe.side_effect=transport.DNSFailure
        self.m.check()
        self.assertEqual(self.m.info['state'],'DNS failure')
        self.login.assert_not_called()

    def test_windows_link_restored(self):
        self.current.side_effect=[None,CARD]
        self.probe.return_value=('online',None)
        self.m.check()
        self.m.check()
        self.assertIn('via Windows',self.m.info['recovery'])
        self.login.assert_not_called()

    def test_ordinary_online(self):
        self.probe.return_value=('online',None)
        self.m.check()
        self.assertEqual(self.m.info['state'],'Online')
        self.login.assert_not_called()

    def test_recovery_verifies(self):
        self.probe.side_effect=[('portal',PORTAL),('online',None),('portal',PORTAL)]
        self.m.check()
        self.assertIn('Verified',self.m.info['recovery'])
        self.m.check()
        self.assertEqual(self.m.info['state'],'Backoff')
        self.login.assert_called_once()

    def test_stop_on_rejection(self):
        self.login.return_value='10503'
        self.m.check()
        self.m.next_try=0
        self.m.check()
        self.assertTrue(self.m.paused)
        self.login.assert_called_once()

    def test_unverified_retry_bound(self):
        for _ in range(6):
            self.m.next_try=0
            self.m.check()
        self.assertEqual(self.login.call_count,3)
        self.assertEqual(self.m.info['state'],'Needs user')
        self.assertNotIn('Verified',self.m.info['recovery'])

    def test_changed_route_blocks_credential_read(self):
        redirect=PORTAL+'?pushPageId=1&uaddress=192.0.2.1&ac-ip=192.0.2.3'
        with patch('src.transport.request',return_value=(302,{'Location':redirect},'')) as get, \
             patch('src.transport.run_ps') as read:
            self.assertRaises(transport.RouteChange,ORIGINAL_LOGIN,CARD,PORTAL,'unused',lambda:False)
            read.assert_not_called()
            get.assert_called_once()

    def test_foreign_or_incomplete_challenge(self):
        with patch('src.transport.run_ps') as read:
            for loc in ['https://example.org/','/empty',PORTAL+'?pushPageId=1&uaddress=192.0.2.5&ac-ip=2']:
                with patch('src.transport.request',return_value=(302,{'Location':loc},'')):
                    self.assertRaises((ValueError,transport.RouteChange),ORIGINAL_LOGIN,CARD,PORTAL,'unused',lambda:True)
            read.assert_not_called()

    def test_subsequent_switch(self):
        self.current.side_effect=[CARD,dict(CARD,ssid=network.STUDENT)]
        self.m.check()
        self.assertNotEqual(self.m.info['state'],'Online')

    def test_lock(self):
        self.m.lock.acquire()
        self.m.check()
        self.current.assert_not_called()


ORIGINAL_LOGIN=transport.login


class Paper(unittest.TestCase):
    def test_all_extensions(self):
        for ext,fmt in printing.FORMATS.items():
            with self.subTest(ext=ext):
                data=io.BytesIO()
                if fmt=='PDF':
                    data.write(sheet())
                else:
                    Image.new('RGB',(8,8)).save(data,format=fmt)
                self.assertEqual(printing.validate('ok.'+ext,data.getvalue())[0],ext)

    def test_invalid(self):
        for name,blob in [('bad.pdf',b'%PDF-x%%EOF'),('x.png',sheet()),('x.exe',sheet()),
                          ('x.pdf',b''),('../bad.pdf',sheet()),('x.pdf',b'0'*(printing.LIMIT+1))]:
            self.assertRaises(printing.Issue,printing.validate,name,blob)

    def test_status(self):
        for text,expected in [('保留在队列中','Held for release'),('Held in a queue','Held for release'),
                              ('Failed','Failed'),('Printed','Printed'),('Not printed','Accepted · check status')]:
            self.assertEqual(printing.outcome(text),expected)

    def test_receipt_and_duplicate(self):
        p=printing.Printer()
        p.route_check=Mock(return_value={})
        p.call=Mock(return_value={'stage':'summary'})
        p.visit=Mock(return_value={'web':True})
        p.wait=lambda page,*args:{'jobs':[['',p.pending,'','','保留在队列中']]}
        data=base64.b64encode(sheet()).decode()
        self.assertIn('Held',p.submit('example.pdf',data)['state'])
        self.assertRaises(printing.Issue,p.submit,'new.pdf',data)
        self.assertEqual(sum(c.args[0]=='submit' for c in p.call.call_args_list),1)

    def test_unknown_without_matching_receipt(self):
        p=printing.Printer()
        p.pending='A.pdf'
        self.assertIsNone(p.match({'jobs':[['','B.pdf','','','Printed']]}))
        self.assertRaises(printing.Issue,p.refresh)


class Canvas(unittest.TestCase):
    def test_scope_sort(self):
        api=Mock()
        def row(date,state='unsubmitted',**fields):
            return dict(name='x',submission={'workflow_state':state},due_at=date,**fields)
        future='2027-01-01T00:00:00Z'
        past='2025-01-01T00:00:00Z'
        api.pages.side_effect=[[dict(id=3,name='Sample')],[row(None),row(future),row(past),
            row(past,'submitted'),row(None,'pending_review'),row(None,'graded'),row(None,None),
            row(None,submission_types=['on_paper']),row(None,published=False),
            dict(submission=dict(workflow_state='unsubmitted',submitted_at=past))]]
        data=canvas.collect(api,datetime(2026,1,1,tzinfo=timezone.utc))
        self.assertEqual([r['overdue'] for r in data['rows']],[True,False,False])
        self.assertIsNone(data['rows'][-1]['due'])
        self.assertEqual(data['review'],2)

    def test_error_no_stale(self):
        for code in [401,403,None,429]:
            with patch('src.canvas.client',side_effect=canvas.CanvasError('private',code)):
                data=canvas.refresh()
                self.assertFalse(data['rows'])
                self.assertIsNone(data['when'])
                self.assertNotIn('private',str(data))

    def test_partial(self):
        api=Mock()
        api.pages.side_effect=[[dict(id=1)],canvas.CanvasError('x',403)]
        self.assertEqual(canvas.collect(api)['errors'],['Restricted'])

    def test_origin(self):
        self.assertTrue(canvas.safe_link(canvas.BASE+'/courses/1/assignments/1'))
        self.assertFalse(canvas.safe_link(canvas.BASE+'.example.org/courses/1/assignments/1'))
        self.assertFalse(canvas.safe_link(canvas.BASE+'/courses/1/assignments/1?other=1'))
