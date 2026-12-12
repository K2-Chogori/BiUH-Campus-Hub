"""Isolated coverage for account validation, network gates and individual release."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from main import Bridge
from src import network,account,printing
from src.settings import Settings
from test_settings import FakeVault


class CampusAccount(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.b=Bridge(Settings(Path(tmp.name),FakeVault()))
        self.b._printer.connect=Mock(return_value={'balance':'MOCK'})
        verify=patch('src.account.verify')
        self.verify=verify.start()
        self.addCleanup(verify.stop)

    def test_canvas_first_independent_of_token_or_campus(self):
        with patch('src.network.current',return_value=None):
            data=self.b.credential('campus','save','example','sample')
        self.assertEqual(data['verified_by'],'Canvas')
        self.assertTrue(data['campus_ready'])
        self.assertFalse(data['canvas_ready'])
        self.assertIsNone(data['print_session'])
        self.b._printer.connect.assert_not_called()

    def test_negative_canvas_never_tries_papercut(self):
        self.verify.side_effect=account.NotVerified
        for _ in range(2):
            self.assertIn('error',self.b.credential('campus','save','example','sample'))
        self.assertFalse(self.b.settings()['campus_ready'])
        self.b._printer.connect.assert_not_called()
        self.verify.assert_called_once()

    def test_backup_only_when_unavailable(self):
        self.verify.side_effect=account.Unavailable
        result=self.b.credential('campus','session','example','sample')
        self.assertEqual(result['verified_by'],'PaperCut')
        self.assertEqual(result['print_session']['balance'],'MOCK')
        self.b._printer.connect.assert_called_once()
        self.assertFalse(self.b.settings()['campus'])


class SchoolLogin(unittest.TestCase):
    def test_form_origin(self):
        f=account.Page()
        f.feed('<form id="login_form" method="post" action="https://other.invalid/login/ldap"></form>')
        self.assertFalse(f.forms)

    def test_no_external_redirect(self):
        req=account.request.Request(account.LOGIN,data=b'example')
        for address,code in [('https://other.invalid/',302),(account.LOGIN,307)]:
            self.assertRaises(account.NotVerified,account.SchoolRedirect().redirect_request,
                              req,None,code,'',{},address)

    def test_uncertain_post_fails_closed(self):
        page=Mock()
        page.credentials.return_value=b'example'
        with patch('src.account._page',side_effect=[page,OSError()]) as visit:
            self.assertRaises(account.NotVerified,account.verify,{})
            self.assertEqual(visit.call_count,2)

    def test_unreachable_before_post_can_fall_back(self):
        with patch('src.account._page',side_effect=OSError()):
            self.assertRaises(account.Unavailable,account.verify,{})

    def test_login_page_or_ambiguous_page_is_not_success(self):
        page=Mock()
        page.credentials.return_value=b'example'
        for ids in [set(),{'login_form','global_nav_courses_link','global_nav_profile_link'}]:
            with patch('src.account._page',side_effect=[page,Mock(ids=ids)]):
                self.assertRaises(account.NotVerified,account.verify,{})


class Route(unittest.TestCase):
    def test_lost_campus_and_probe_error_clear_old_state(self):
        m=network.Monitor()
        card=dict(kind='ethernet',campus=True,idx=1,key='sample')
        with patch('src.network.current',side_effect=[card,None,card,OSError()]):
            for i,flag in enumerate([True,False,True,False],1):
                m.check()
                self.assertEqual(m.snapshot()['campus'],flag)
                self.assertEqual(m.snapshot()['check_id'],i)


class Release(unittest.TestCase):
    def setUp(self):
        self.p=printing.Printer()
        self.p.route_check=Mock(return_value={'idx':1})
        self.values=['12:12','demo.pdf','Printer','1','0.05']
        self.row=dict(values=self.values,canCancel=True,canPrint=True)
        self.page={'held':[self.row]}
        self.p.visit=Mock(return_value=self.page)
        self.p.call=Mock(return_value=True)
        self.job=self.p._held(self.page)['held'][0]
        self.p.queues=Mock(return_value={'held':[],'jobs':[]})
        delay=patch('src.printing.time.sleep')
        delay.start()
        self.addCleanup(delay.stop)

    def test_cancelled_at_station_is_history_only(self):
        status='已取消: Canceled at release station'
        web=['12:12','demo.pdf','1','0.05',status]
        data=printing.reconcile(dict(held=[self.job],jobs=[web]))
        self.assertFalse(data['held'] or data['processing'])
        self.assertEqual(data['jobs'],[web])
        self.p.pending='demo.pdf'
        self.p.match(data)
        self.assertIsNone(self.p.pending)
        self.assertIn('Cancelled',self.p.progress)

    def test_prior_cancellation_does_not_hide_new_job(self):
        older=['11:30','demo.pdf','1','0.05','Cancelled']
        data=printing.reconcile(dict(held=[self.job],jobs=[older]))
        self.assertEqual(data['held'],[self.job])

    def test_only_unmatched_processing_in_active_queue(self):
        rows=[['12:12',s+'.pdf','1','0.05',s] for s in ['Printed','Cancelled','Failed','Processing']]
        self.assertEqual(printing.reconcile(dict(held=[],jobs=rows))['processing'],rows[-1:])

    def test_action_ticket_is_scoped(self):
        self.assertRaises(printing.Issue,self.p.approve,self.job['ticket'])
        self.assertRaises(printing.Issue,self.p.cancel,self.job['approval'])
        self.p.call.assert_not_called()

    def test_approval_no_repeat_or_unverified_success(self):
        result=self.p.approve(self.job['approval'])
        self.assertEqual(result['notice'],'No longer pending')
        self.assertRaises(printing.Issue,self.p.approve,self.job['approval'])
        self.p.call.assert_called_once_with('approve',self.values)
        self.assertIsNone(self.p._held(self.page)['held'][0]['approval'])

    def test_unavailable_duplicate_or_changed(self):
        for rows in [[self.row,self.row],[dict(self.row,canPrint=False)],[dict(self.row,values=self.values[:-1]+[''])]]:
            self.assertIsNone(self.p._held({'held':rows})['held'][0]['approval'])
        job=self.p._held(self.page)['held'][0]
        self.row['canPrint']=False
        self.assertRaises(printing.Issue,self.p.approve,job['approval'])
        self.p.call.assert_not_called()

    def test_pending_after_release_is_unconfirmed(self):
        self.p.queues.return_value={'held':[self.job],'jobs':[]}
        self.assertRaises(printing.Issue,self.p.approve,self.job['approval'])
        self.p.call.assert_called_once_with('approve',self.values)
        self.assertEqual(self.p.queues.call_count,3)
