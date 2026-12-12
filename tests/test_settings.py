import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from src.settings import Settings,DEFAULTS
from src.printing import Printer,Issue
from src import transport


class FakeVault:
    def __init__(self):
        self.items={}
    def get_password(self,k,u):
        return self.items.get((k,u))
    def set_password(self,k,u,value):
        self.items[k,u]=value
    def delete_password(self,k,u):
        del self.items[k,u]


class Preferences(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.v=FakeVault()
        self.s=Settings(self.root,self.v)
        # Exercise the PaperCut fallback without ever contacting the real school.
        from src import account
        fallback=patch('src.account.verify',side_effect=account.Unavailable)
        self.verify=fallback.start()
        self.addCleanup(fallback.stop)

    def test_defaults_no_automatic_storage(self):
        self.assertEqual(self.s.prefs,DEFAULTS)
        self.assertFalse(self.s.public()['campus'])
        self.assertFalse(self.s.path.exists())

    def test_languages_modes(self):
        for lang in ('en','zh','hant','de'):
            for theme in ('dark','light','system'):
                self.s.preferences(theme,lang)
                self.assertEqual(Settings(self.root,self.v).prefs,self.s.prefs)
        self.assertRaises(ValueError,self.s.preferences,'dim','de')

    def test_sharing_violation(self):
        original=Path.replace
        trials=[]
        def replace(src,dst):
            trials.append(1)
            if len(trials)<3:
                raise PermissionError
            return original(src,dst)
        with patch.object(Path,'replace',replace):
            self.s.preferences('system','de')
        self.assertEqual(len(trials),3)
        self.assertEqual(Settings(self.root,self.v).prefs,self.s.prefs)
        self.assertFalse(list(self.root.glob('*.tmp')))

    def test_secret_isolation(self):
        for k in ('campus','canvas'):
            self.s.change(k,'save','example','sample')
        self.s.preferences('dark','zh')
        self.assertNotIn('sample',str(self.s.public())+self.s.path.read_text())
        self.assertNotIn('example',self.s.path.read_text())
        self.assertEqual(self.s.secret('campus')['user'],'example')
        self.s.change('campus','remove')
        self.assertFalse(self.s.public()['campus'])
        self.assertTrue(self.s.public()['canvas'])
        self.s.change('canvas','remove')
        self.assertFalse(self.v.items)

    def test_no_plaintext_fallback(self):
        self.s.vault=None
        self.assertRaises(OSError,self.s.change,'campus','save','test','sample')
        self.assertFalse(self.s.public()['vault'])
        self.assertFalse(self.s.path.exists())

    def test_cannot_arm_without_account(self):
        from main import Bridge
        self.assertIn('Save a campus account',Bridge(self.s).network('arm'))
        self.assertRaises(ValueError,self.s.change,'campus','save','','input')
        self.assertRaises(ValueError,self.s.change,'canvas','save','','two words')
        self.assertRaises(ValueError,self.s.change,'other','save','','sample')

    def test_wrong_page_never_gets_pair(self):
        p=Printer()
        p.window=Mock()
        p.window.evaluate_js.return_value=False
        self.assertRaises(Issue,p.fill,{'user':'x','password':'private-test'})
        p.window.evaluate_js.assert_called_once()
        self.assertNotIn('private-test',str(p.window.evaluate_js.call_args))

    def test_vault_only_after_challenge(self):
        pair=Mock(return_value=dict(user='demo',password='example'))
        base='https://nac.hibiuh.edu.cn:19008/'
        card=dict(ip='192.0.2.1',kind='wifi',ssid='BiUH-Dorm',campus=True)
        with patch('src.transport.request',side_effect=[(302,{'Location':base+'?pushPageId=1&uaddress=192.0.2.1&ac-ip=2'},''),
                                                        (200,{},json.dumps({'errorcode':0}))]) as req:
            self.assertEqual(transport.login(card,base, pair,lambda:True),'0')
            pair.assert_called_once()
            self.assertEqual(req.call_count,2)
            self.assertEqual(req.call_args.args[2],'POST')


    def test_no_background_retry(self):
        p=Printer()
        p.route_check=Mock(return_value={})
        def fake_open():
            p.window=Mock()
            p.window.events.loaded.wait.return_value=True
        with patch.object(p,'open',side_effect=fake_open), patch.object(p,'fill',side_effect=Issue('Stop')) as fill:
            for _ in range(2):
                self.assertRaises(Issue,p.connect,dict(user='test',password='sample'))
            fill.assert_called_once()

    def test_empty_account_does_not_connect(self):
        p=Printer()
        self.assertRaises(Issue,p.connect,None)
        self.assertIsNone(p.window)

    def test_client_session_gates(self):
        from main import Bridge
        with patch('main.canvas.client',side_effect=ValueError):
            b=Bridge(self.s)
            info=b.settings()
            self.assertFalse(info['campus_ready'] or info['canvas_ready'])
            self.assertIn('error',b.credential('campus','session','demo',''))
            with patch.object(b._printer,'connect',return_value={'balance':'MOCK'}):
                info=b.credential('campus','session','demo','sample')
            self.assertTrue(info['campus_ready'])
            self.assertFalse(info['canvas_ready'])
            with patch.object(b._printer,'connect',return_value={}) as call:
                b.paper('connect')
                self.assertEqual(call.call_args.args[0]['user'],'demo')
            info=b.credential('canvas','session','','sample')
            self.assertTrue(info['campus_ready'] and info['canvas_ready'])
            info=b.credential('campus','end')
            self.assertFalse(info['campus_ready'])
            self.assertTrue(info['canvas_ready'])
            self.assertFalse(self.v.items)
            self.assertNotIn('sample',str(info))

    def test_invalid_pair_cannot_reach_login(self):
        from main import Bridge
        b=Bridge(self.s)
        with patch.object(b._printer,'connect') as login:
            for u,v in [('', 'sample'),('two words','ok'),('ok','   '),('test','x'*1025)]:
                self.assertIn('error',b.credential('campus','save',u,v))
        login.assert_not_called()
        self.assertFalse(self.v.items)

    def test_rejected_or_unconfirmed_no_save(self):
        from main import Bridge
        b=Bridge(self.s)
        for outcome in [Issue('Sign-in not confirmed.'),{},dict(state='Loading'),OSError()]:
            b._verification_after=0
            with patch.object(b._printer,'connect',side_effect=[outcome]) as login:
                result=b.credential('campus','save','example','sample')
                self.assertIn('error',result)
                self.assertFalse(b.settings()['campus_ready'])
                self.assertFalse(self.v.items)
                login.assert_called_once()

    def test_failed_replacement_preserves_prior_account(self):
        from main import Bridge
        b=Bridge(self.s)
        self.s.change('campus','save','existing','original')
        with patch.object(b._printer,'connect',side_effect=Issue('Rejected')):
            for mode in ('session','save'):
                self.assertIn('error',b.credential('campus',mode,'other','sample'))
                self.assertIsNone(b._session_pair)
                self.assertEqual(self.s.secret('campus'),dict(user='existing',password='original'))

    def test_verified_login_precedes_storage_and_supplies_print_session(self):
        from main import Bridge
        b=Bridge(self.s)
        receipt=dict(balance='0.00',state='Updated',held=[],jobs=[])
        def connect(pair):
            self.assertFalse(self.v.items)
            return receipt
        with patch.object(b._printer,'connect',side_effect=connect) as login:
            result=b.credential('campus','save','example','sample')
            login.assert_called_once()
        self.assertTrue(result['campus_ready'])
        self.assertEqual(result['print_session'],receipt)
        self.assertNotIn('sample',str(result))
        self.assertEqual(self.s.secret('campus')['user'],'example')

    def test_campus_missing_before_signin_only(self):
        from main import Bridge
        b=Bridge(self.s)
        with patch('src.network.current',return_value=None),patch.object(b._printer,'open') as op:
            self.assertIn('error',b.credential('campus','save','demo','sample'))
            self.assertFalse(self.v.items)
            self.s.change('campus','save','demo','sample')
            self.assertTrue(b.paper('connect')['await_campus'])
            op.assert_not_called()
        with patch.object(b._printer,'connect',side_effect=Issue('Rejected')):
            self.assertNotIn('await_campus',b.paper('connect'))

    def test_vault_failure_ends_verified_session(self):
        from main import Bridge
        b=Bridge(self.s)
        with patch.object(b._printer,'connect',return_value=dict(balance='MOCK')), \
             patch.object(b._printer,'disconnect') as drop, \
             patch.object(self.v,'set_password',side_effect=OSError()):
            self.assertIn('error',b.credential('campus','save','example','sample'))
            drop.assert_called_once()
            self.assertFalse(b.settings()['campus_ready'])
