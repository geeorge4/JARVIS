import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase,mock
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from html_shell import Shell,orb_state

class HtmlBridgeTests(TestCase):
    def setUp(self):
        app=SimpleNamespace(show=lambda:None,quit=lambda:None,transcript=lambda text:None,answer_preview=lambda text='':None,
            root=SimpleNamespace(withdraw=lambda:None,after=lambda *args:None),hidden=False,busy=False,
            status=SimpleNamespace(get=lambda:'Готов',set=lambda text:None),wake_enabled=False,voice_output=False,game_mode=False,
            chat_eco_var=SimpleNamespace(get=lambda:False),entry=SimpleNamespace(get=lambda:''),filtered_commands=['помощь'])
        self.patcher=mock.patch('html_shell.subprocess.Popen',return_value=SimpleNamespace(poll=lambda:None,terminate=lambda:None))
        self.patcher.start();self.shell=Shell(app);self.opener=build_opener(ProxyHandler({}))
    def tearDown(self):
        self.shell.server.shutdown();self.shell.server.server_close();self.patcher.stop()
    def request(self,data,token=None):
        headers={'Content-Type':'application/json'}
        if token is not None:headers['Authorization']='Bearer '+token
        req=Request('http://127.0.0.1:'+str(self.shell.server.server_address[1])+'/',data=json.dumps(data).encode(),headers=headers,method='POST')
        with self.opener.open(req,timeout=3) as response:return json.load(response)
    def test_authentication_and_action_whitelist(self):
        with self.assertRaises(HTTPError) as error:self.request({'action':'state'})
        self.assertEqual(error.exception.code,403)
        with self.assertRaises(HTTPError) as error:self.request({'action':'arbitrary_python'},self.shell.token)
        self.assertEqual(error.exception.code,400)
    def test_snapshot_and_streaming_markdown(self):
        self.shell.app.transcript('Джарвис: **ответ**');self.shell.app.answer_preview('*поток*');self.shell.pump()
        state=self.request({'action':'state'},self.shell.token)
        self.assertEqual(state['channel'],'stable');self.assertIn('<strong>ответ</strong>',state['messages'][0]['html'])
        self.assertIn('<em>поток</em>',state['preview_html'])
    def test_send_is_queued_for_tk_thread(self):
        response=self.request({'action':'send','text':'помощь'},self.shell.token)
        self.assertTrue(response['accepted']);self.assertEqual(self.shell.actions.get_nowait()['text'],'помощь')
    def test_orb_tracks_real_backend_states(self):
        import threading
        app=self.shell.app
        self.assertEqual(orb_state(app),'idle')
        app.busy=True
        self.assertEqual(orb_state(app),'thinking')
        app.status.get=lambda:'Слушаю команду…'
        self.assertEqual(orb_state(app),'listening')
        speaking=threading.Event();speaking.set()
        app.assistant=SimpleNamespace(speech=SimpleNamespace(speaking=speaking))
        self.assertEqual(orb_state(app),'speaking')
        speaking.clear();app.busy=False;app.background_recording=True
        self.assertEqual(orb_state(app),'listening')
    def test_game_mode_pauses_orb_without_losing_state(self):
        app=self.shell.app;app.game_mode=True;app.busy=True;self.shell.pump()
        state=self.request({'action':'state'},self.shell.token)
        self.assertEqual(state['orb_state'],'thinking');self.assertTrue(state['animation_paused'])
