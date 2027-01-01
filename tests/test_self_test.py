"""Self-test checks against a fake Ollama on the real loopback port, a fake game, fake speech and a temp database."""
import io, importlib.util, json, os, sqlite3, sys, tempfile, threading, unittest, urllib.error, wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sc_copilot import playtest, self_test
from sc_copilot.core import Knowledge
from sc_copilot.live_telemetry import LiveState
from sc_copilot.official_telemetry import Action
from test_ollama_fake_server import FakeOllama, FakeServer, ADDRESS, port_free

SNAPSHOT={'ships':[{'name':'Gladius','version':'4.0','role':'fighter'}],'locations':[{'name':'Hurston'}],
          'galactapedia_details':[{'name':'Hurston','title':'Hurston','detail':{'translations':{'en':'Hurston is a planet owned by Hurston Dynamics.'}}}]}


class GpuOllama(FakeOllama):
    """Adds /api/generate (load only) and /api/ps with a configurable GPU share."""
    vram_share=1.0;loaded=True
    def do_GET(self):
        if self.path=='/api/ps':
            size=4*1024**3
            rows=[{'name':m,'model':m,'size':size,'size_vram':int(size*self.vram_share),'context_length':4096} for m in self.models] if self.loaded else []
            self.send_json(200,{'models':rows});return
        super().do_GET()
    def do_POST(self):
        if self.path=='/api/generate':
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])));type(self).requests.append((self.path,body))
            self.send_json(200,{'model':body['model'],'done':True,'done_reason':'load'});return
        super().do_POST()


def make_kb(folder,data=SNAPSHOT):
    kb=Knowledge(Path(folder)/'knowledge.sqlite')
    if data:
        snap=Path(folder)/'snap.json';snap.write_text(json.dumps(data));kb.ingest(snap)
    return kb


def by_id(results):return {r.id:r for r in results}


class Base(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.dir=Path(tmp.name)
        self.kb=make_kb(self.dir)
    def runner(self,**inputs):
        values=self_test.Inputs(kb=inputs.pop('kb',self.kb),**inputs)
        runner=self_test.Runner(values,probe=lambda:False,platform='linux');runner.stream_wait=.3
        return runner


class LocalChecksTests(Base):
    def test_knowledge_offline_commands_and_safety_rules_pass(self):
        r=by_id(self.runner().run())
        self.assertEqual(r['knowledge'].status,'pass',r['knowledge'].detail)
        self.assertEqual(r['knowledge'].data['categories']['ships'],1)
        self.assertEqual(r['offline_commands'].status,'pass',r['offline_commands'].detail)
        self.assertEqual((r['action_confirmation'].status,r['report_redaction'].status),('pass','pass'))
        self.assertEqual(r['busy'].status,'pass')
        for key in ('speech_render','speech_roundtrip','telemetry_port','telemetry_stream','game_actions'):
            self.assertEqual(r[key].status,'skip',key)
        self.assertTrue(all(res.seconds>=0 for res in r.values()))

    def test_empty_database_fails_with_next_step(self):
        (self.dir/'empty').mkdir();kb=make_kb(self.dir/'empty',data=None)
        r=by_id(self.runner(kb=kb).run())
        self.assertEqual(r['knowledge'].status,'fail');self.assertIn('Acquire initial knowledge',r['knowledge'].detail)
        self.assertEqual(r['offline_commands'].status,'fail')

    def test_missing_lore_text_is_a_failure_not_a_pass(self):
        data=dict(SNAPSHOT,galactapedia_details=[{'name':'Hurston','title':'Hurston'}])
        (self.dir/'nolore').mkdir();r=by_id(self.runner(kb=make_kb(self.dir/'nolore',data)).run())
        self.assertEqual(r['offline_commands'].status,'fail');self.assertIn('/lore Hurston',r['offline_commands'].detail)

    def test_busy_operations_and_sync_lock_warn(self):
        from sc_copilot.refresh_coordination import path_for
        holder=sqlite3.connect(path_for(self.kb));holder.execute('BEGIN IMMEDIATE');self.addCleanup(holder.close)
        r=self.runner(busy=('a question or background job',));r.check('busy','Busy',r.busy);result=r.results[0]
        self.assertEqual(result.status,'warn');self.assertIn('a question or background job',result.detail)
        self.assertIn('scheduled knowledge sync',result.detail);self.assertTrue(result.data['scheduled_sync_lock_held'])

    def test_one_crashing_check_does_not_stop_the_rest(self):
        r=self.runner()
        with patch.object(self_test.Runner,'knowledge',side_effect=RuntimeError('C:\\secret\\path')):results=r.run()
        self.assertEqual(results[1].status,'fail');self.assertTrue(results[1].detail.startswith('RuntimeError (in '),results[1].detail);self.assertNotIn('secret',results[1].detail)
        self.assertEqual(len(results),14)

    def test_cancel_skips_remaining_checks(self):
        cancel=threading.Event();cancel.set();values=self_test.Inputs(kb=self.kb)
        results=self_test.run(values,cancel=cancel,probe=lambda:False)
        self.assertTrue(all(r.status=='skip' and r.detail=='Self-test stopped.' for r in results))

    def test_progress_names_each_check(self):
        seen=[];values=self_test.Inputs(kb=self.kb)
        self_test.run(values,progress=seen.append,probe=lambda:False,platform='linux')
        self.assertEqual(len(seen),14);self.assertTrue(seen[0].startswith('Self-test: '))


class TelemetryChecksTests(Base):
    def test_reconnecting_offline_preserves_previous_playtest(self):
        r=self.runner(telemetry_connected=True,live_state=LiveState(),passphrase='test')
        r.list_actions=Mock()
        path=self.dir/'playtest.json'
        for step in ('P08','P14'):playtest.record(path,step,'pass',self_test.AUTO_PREFIX+'previous')
        for name in ('telemetry_port','telemetry_stream','game_actions'):
            r.check(name,name,getattr(r,name))
        self.assertEqual([row.status for row in r.results],['skip']*3)
        r.list_actions.assert_not_called()
        self.assertEqual(self_test.fill_playtest(path,r.results),[])
        self.assertEqual(playtest.counts(playtest.load(path))['pass'],2)

    def test_game_listening_but_not_connected(self):
        r=self.runner();r.probe=lambda:True;r.check('telemetry_port','Port',r.telemetry_port)
        self.assertEqual(r.results[0].status,'pass');self.assertIn('Connect under Operations',r.results[0].detail)

    def test_fresh_frames_pass_and_stale_frames_fail(self):
        state=LiveState();state.update({'ship_class':'AEGS_Gladius','shield_pct':90})
        r=self.runner(telemetry_connected=True,live_state=state);r.check('telemetry_stream','Stream',r.telemetry_stream)
        self.assertEqual(r.results[0].status,'pass',r.results[0].detail);self.assertIn('AEGS_Gladius',r.results[0].detail)
        stale=Mock();stale.snapshot.return_value=('Connected to game telemetry; waiting for frames.',{},False)
        r=self.runner(telemetry_connected=True,live_state=stale);r.check('telemetry_stream','Stream',r.telemetry_stream)
        self.assertEqual(r.results[0].status,'fail');self.assertIn('waiting for frames',r.results[0].detail)

    def test_action_list_allows_combat_ids_and_lists_malformed(self):
        catalog=(Action('v_toggle_landing_system','general',False),Action('v_weapon_fire','combat',False),Action('Bad Id','x',False),Action('v_invoke_ping','general',True))
        r=self.runner(passphrase='correct horse battery');r.list_actions=Mock(return_value=catalog)
        r.check('game_actions','Actions',r.game_actions);result=r.results[0]
        r.list_actions.assert_called_once_with('correct horse battery')
        self.assertEqual(result.status,'pass');self.assertEqual((result.data['listed'],result.data['allowed']),(4,3))
        self.assertIn('v_weapon_fire',result.data['allowed_ids']);self.assertIn('refused as malformed',result.data['report'])
        self.assertEqual(result.data['refused_ids'],['Bad Id'])
        from sc_copilot import self_test
        cleaned=self_test.report([result],self_test.Inputs(kb=None))['results'][0]['data']
        self.assertEqual(cleaned['refused_ids'],['Bad Id']);self.assertIn('v_toggle_landing_system',cleaned['allowed_ids'])
        r=self.runner(passphrase='correct horse battery');r.list_actions=Mock(return_value=())
        r.check('game_actions','Actions',r.game_actions);self.assertEqual(r.results[0].status,'fail')
        r=self.runner(passphrase='x'*12);r.list_actions=Mock(side_effect=ConnectionError('The game rejected the passphrase.'))
        r.check('game_actions','Actions',r.game_actions);self.assertEqual(r.results[0].detail,'The game rejected the passphrase.')


def fake_speech(seconds=1.5,code=0):
    def run(argv,input,capture_output,timeout):
        target=json.loads(input)['output']
        if not code:
            with wave.open(target,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\1\0'*int(16000*seconds))
        return SimpleNamespace(returncode=code,stdout=b'',stderr=b'')
    return run


class CompareTests(Base):
    def compare(self,server,sentences=3,**values):
        r=self.runner(whisper_path='C:/models/whisper',hints=('Lorville','Orison'),**values);r.platform='win32';r.run_process=fake_speech()
        r.opener=server;r.transcriber=Mock(transcribe=Mock(return_value='Set a course for Lorville, then horizon.'))
        r.waits=[];r.wait=r.waits.append;r.clock=lambda:0.0
        with patch.object(sys,'platform','win32'),patch.object(self_test,'COMPARE_SENTENCES',sentences):
            r.check('c','Compare',r.speech_compare)
        return r.results[0],r

    def reply(self,text):
        return lambda request,timeout:io.BytesIO(json.dumps({'candidates':[{'content':{'parts':[{'text':text}]}}]}).encode())

    def test_both_are_counted_and_requests_are_spaced(self):
        result,r=self.compare(self.reply('Set a course for Lorville, then Orison.'),gemini_key='key-0123456789')
        self.assertEqual(result.status,'pass',result.detail);self.assertEqual((result.data['sentences'],result.data['gemini']['requests']),(3,3))
        self.assertEqual((result.data['whisper']['names_right'],result.data['gemini']['names_right']),(1,2))
        self.assertEqual(r.waits,[60/self_test.COMPARE_PER_MINUTE]*2);self.assertLess(self_test.COMPARE_PER_MINUTE,30)
        self.assertIn('horizon',result.data['missed'][0]['whisper'])

    def test_saved_names_fill_the_rest(self):
        result,_=self.compare(self.reply('gladius'),sentences=8,gemini_key='key-0123456789')
        self.assertEqual(result.data['planned'],8)
        self.assertEqual(self_test.COMPARE_SENTENCES,20)

    def test_a_refused_name_list_is_said_and_not_sent_again(self):
        asked=[]
        def server(request,timeout):
            asked.append(b'customVocabulary' in request.data)
            if asked[-1]:raise urllib.error.HTTPError(request.full_url,400,'no',{},None)
            return self.reply('Orison')(request,timeout)
        result,_=self.compare(server,gemini_key='key-0123456789')
        self.assertEqual(result.status,'warn');self.assertIn('refused the name list',result.detail)
        self.assertEqual(asked,[True,False,False,False])

    def test_the_limit_stops_cleanly_and_keeps_what_was_heard(self):
        asked=[]
        def server(request,timeout):
            asked.append(1)
            if len(asked)>1:raise urllib.error.HTTPError(request.full_url,429,'no',{},None)
            return self.reply('Orison')(request,timeout)
        result,_=self.compare(server,gemini_key='key-0123456789')
        self.assertEqual(result.status,'warn');self.assertIn('error 429',result.detail)
        self.assertEqual((result.data['sentences'],len(asked)),(1,2))

    def test_a_bad_key_is_asked_once(self):
        asked=[]
        def server(request,timeout):
            asked.append(1);raise urllib.error.HTTPError(request.full_url,403,'no',{},None)
        result,_=self.compare(server,gemini_key='key-0123456789')
        self.assertEqual(result.status,'fail');self.assertIn('error 403',result.detail);self.assertEqual(len(asked),1)

    def test_a_dead_line_gives_up_after_three(self):
        asked=[]
        def server(request,timeout):asked.append(1);raise OSError('down')
        result,_=self.compare(server,sentences=10,gemini_key='key-0123456789')
        self.assertEqual((result.status,len(asked)),('fail',3))

    def two(self,gemini,openai,**values):
        def server(request,timeout):
            if 'openai' in request.full_url:return openai(request)
            return gemini(request)
        return self.compare(server,**values)

    def test_openai_alone_is_compared_without_waiting(self):
        result,r=self.compare(lambda request,timeout:io.BytesIO(b'{"text":"Set a course for Lorville, then Orison."}'),openai_key='sk-0123456789')
        self.assertEqual(result.status,'pass',result.detail);self.assertEqual(r.waits,[])
        self.assertEqual(result.data['openai']['names_right'],2);self.assertNotIn('gemini',result.data)

    def test_one_service_stopping_leaves_the_other_running(self):
        def limit(request):raise urllib.error.HTTPError(request.full_url,429,'no',{},None)
        result,_=self.two(limit,lambda request:io.BytesIO(b'{"text":"Orison"}'),gemini_key='key-0123456789',openai_key='sk-0123456789')
        self.assertEqual(result.status,'warn');self.assertIn('Gemini stopped early',result.detail)
        self.assertEqual((result.data['gemini']['requests'],result.data['openai']['sentences']),(1,3))

    def test_nothing_is_sent_without_a_key_or_in_private_mode(self):
        def server(request,timeout):raise AssertionError('sent')
        for values in ({},{'gemini_key':'key-0123456789','openai_key':'sk-0123456789','private':True}):
            self.assertEqual(self.compare(server,**values)[0].status,'skip')


class SpeechChecksTests(Base):
    def speech(self,run,transcript=None,whisper=''):
        r=self.runner(whisper_path=whisper);r.platform='win32';r.run_process=run
        if transcript is not None:r.transcriber=Mock(transcribe=Mock(return_value=transcript))
        with patch.object(sys,'platform','win32'):
            r.check('speech_render','Render',r.speech_render);r.check('speech_roundtrip','Round trip',r.speech_roundtrip)
        return r.results,r

    def test_render_and_whisper_round_trip(self):
        (render,heard),r=self.speech(fake_speech(),'Landing gear down. Quantum drive ready.','C:/models/whisper')
        self.assertEqual(render.status,'pass',render.detail);self.assertAlmostEqual(render.data['audio_seconds'],1.5)
        self.assertEqual(heard.status,'pass',heard.detail);self.assertNotIn('speech_dir',r.facts)
        pcm=r.transcriber.transcribe.call_args.args[0];self.assertEqual(len(pcm),2*24000)

    def test_mismatched_transcript_fails_and_missing_whisper_skips(self):
        (_,heard),_=self.speech(fake_speech(),'banana phone','C:/models/whisper')
        self.assertEqual(heard.status,'fail');self.assertIn('banana phone',heard.detail)
        (_,heard),_=self.speech(fake_speech())
        self.assertEqual(heard.status,'skip');self.assertIn('Whisper model folder',heard.detail)

    def test_engine_failure_and_silence_fail(self):
        (render,heard),_=self.speech(fake_speech(code=1))
        self.assertEqual(render.status,'fail');self.assertEqual(heard.status,'skip')
        (render,_),_=self.speech(fake_speech(seconds=.1))
        self.assertEqual(render.status,'fail');self.assertIn('almost no audio',render.detail)

    def test_render_request_carries_output_as_data(self):
        from sc_copilot.voice import render_request,RENDER_SCRIPT,SPEAK_SCRIPT
        payload=json.loads(render_request("'; Remove-Item x",self.dir/'a.wav'))
        self.assertEqual(payload['output'],str(self.dir/'a.wav'));self.assertNotIn('Remove-Item',RENDER_SCRIPT)
        self.assertIn('SetOutputToWaveFile([string]$p.output',RENDER_SCRIPT);self.assertNotIn('SetOutputToDefaultAudioDevice',RENDER_SCRIPT)
        self.assertEqual(RENDER_SCRIPT.count('$s.Speak('),SPEAK_SCRIPT.count('$s.Speak('))
        (self.dir/'b.wav').write_bytes(b'')
        for bad in (self.dir/'b.wav',self.dir/'c.mp3'):
            with self.assertRaises(ValueError):render_request('x',bad)


@unittest.skipUnless(port_free(),'n/a on this platform: a real Ollama server already listens on 127.0.0.1:11434')
class OllamaChecksTests(Base):
    @classmethod
    def setUpClass(cls):
        cls.server=FakeServer(ADDRESS,GpuOllama);threading.Thread(target=cls.server.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
    def setUp(self):
        super().setUp();GpuOllama.requests=[];GpuOllama.mode='ok';GpuOllama.models=['qwen2.5:3b'];GpuOllama.vram_share=1.0;GpuOllama.loaded=True

    def ai(self):
        r=self.runner()
        for id,fn in (('ollama',r.ollama),('model_gpu',r.model_gpu),('chat_round_trip',r.chat_round_trip)):r.check(id,id,fn)
        return by_id(r.results)

    def test_full_gpu_and_real_chat_round_trip(self):
        r=self.ai()
        self.assertEqual(r['ollama'].status,'pass');self.assertIn('0.13.0',r['ollama'].detail)
        self.assertEqual(r['model_gpu'].status,'pass',r['model_gpu'].detail);self.assertIn('100% GPU',r['model_gpu'].detail)
        self.assertEqual(r['chat_round_trip'].status,'pass',r['chat_round_trip'].detail)
        self.assertEqual(r['chat_round_trip'].data['model_calls'],1)
        paths=[p for p,_ in GpuOllama.requests]
        self.assertLess(paths.index('/api/generate'),paths.index('/api/chat'))  # load and measure GPU before the timed answer
        load=next(b for p,b in GpuOllama.requests if p=='/api/generate');self.assertEqual((load['prompt'],load['keep_alive']),('','30m'))   # on its own GPU the self-test must not shorten its stay
        chat=next(b for p,b in GpuOllama.requests if p=='/api/chat')
        # Same context size for the load and the answer: a mismatch makes Ollama reload the model (about 10 s for a 14b model).
        for option in ('num_ctx','use_mmap'):self.assertEqual(load['options'][option],chat['options'][option])
        self.assertTrue(chat['stream']);data=r['chat_round_trip'].data
        self.assertIn('first_words_seconds',data);self.assertEqual((data['prompt_tokens'],data['reply_tokens']),(300,12))
        self.assertIn('first words after',r['chat_round_trip'].detail);self.assertIn('reading the prompt',r['chat_round_trip'].detail)
        self.assertNotIn('/api/pull',paths)

    def test_partial_and_cpu_only_offload(self):
        GpuOllama.vram_share=.6;r=self.ai()
        self.assertEqual(r['model_gpu'].status,'warn');self.assertIn('40% on the CPU',r['model_gpu'].detail)
        GpuOllama.vram_share=0;r=self.ai()
        self.assertEqual(r['model_gpu'].status,'fail');self.assertIn('running on the CPU',r['model_gpu'].detail)
        GpuOllama.loaded=False;r=self.ai();self.assertEqual(r['model_gpu'].status,'fail')

    def test_missing_model_skips_gpu_and_chat(self):
        GpuOllama.models=['mistral:7b'];r=self.ai()
        self.assertEqual(r['ollama'].status,'fail');self.assertIn('not installed',r['ollama'].detail)
        self.assertEqual((r['model_gpu'].status,r['chat_round_trip'].status),('skip','skip'))

    def test_model_error_is_reported_as_failure(self):
        GpuOllama.mode='thinking-only';r=self.ai()
        self.assertEqual(r['chat_round_trip'].status,'fail');self.assertIn('reasoning model',r['chat_round_trip'].detail)


class OllamaDownTests(Base):
    def test_ollama_not_running(self):
        r=self.runner();r.open_url=Mock(side_effect=OSError('refused'))
        r.check('ollama','Ollama',r.ollama);r.check('model_gpu','GPU',r.model_gpu)
        self.assertEqual(r.results[0].status,'fail');self.assertIn('Start Ollama',r.results[0].detail)
        self.assertEqual(r.results[1].status,'skip')


class PlaytestAndReportTests(Base):
    def results(self):
        R=self_test.Result
        return [R('offline_commands','x','pass',.1,'answered'),R('telemetry_stream','x','fail',4,'no frames'),
                R('game_actions','x','skip',0,'not connected'),R('action_confirmation','x','pass',0,'confirmed'),R('knowledge','x','pass',0,'ok')]

    def test_fills_checked_steps_but_never_overwrites_manual_results(self):
        path=self.dir/'playtest-results.json'
        playtest.record(path,'P17','fail','I saw it prompt for confirmation')
        playtest.record(path,'P08','pass',self_test.AUTO_PREFIX+'old run')
        filled=self_test.fill_playtest(path,self.results())
        saved=playtest.load(path)
        self.assertEqual(filled,['P03','P08'])
        self.assertEqual(saved['P03']['status'],'pass');self.assertEqual(saved['P03']['note'],self_test.AUTO_PREFIX+'answered')
        self.assertEqual(saved['P08']['status'],'fail')
        self.assertEqual(saved['P17']['note'],'I saw it prompt for confirmation')
        self.assertNotIn('P14',saved)

    def test_report_is_scrubbed_and_refuses_leftover_secrets(self):
        secret='hunter2-passphrase-XYZ'
        results=self.results()+[self_test.Result('ollama','x','fail',1,f'Bearer {secret} at C:\\Users\\pilot\\AppData',{'path':'/home/pilot/x'})]
        values=self_test.Inputs(kb=self.kb,passphrase=secret,settings={'telemetry_passphrase':secret,'volume':40,'model':'qwen2.5:3b'})
        body=self_test.report(results,values,['P03'])
        text=self_test.render(body,secret)
        self.assertNotIn(secret,text);self.assertNotIn('pilot',text);self.assertNotIn('telemetry_passphrase',text)
        data=json.loads(text)
        self.assertEqual(data['kind'],'nexus-self-test');self.assertEqual(data['counts']['pass'],3)
        self.assertEqual(data['settings']['volume'],40);self.assertEqual(data['playtest_filled'],['P03'])
        with self.assertRaisesRegex(ValueError,'secret'):self_test.render({'leak':secret},secret)

    def test_summary_lists_every_check_with_timing(self):
        text=self_test.summary(self.results(),['P03'])
        self.assertTrue(text.startswith('Self-test: 3 pass, 0 warn, 1 fail, 1 skipped'))
        self.assertIn('FAIL  x (4.00 s): no frames',text);self.assertIn('Play-test steps filled in: P03.',text)


@unittest.skipUnless(importlib.util.find_spec('grpc'),'grpcio not installed')
class ProbeTests(unittest.TestCase):
    def test_probe_false_when_nothing_listens_and_true_for_a_server(self):
        import grpc
        from concurrent import futures
        from sc_copilot.official_telemetry import probe
        from test_official_telemetry_resilience import free_port
        port=free_port()
        self.assertFalse(probe(.3,channel_factory=lambda:grpc.insecure_channel(f'127.0.0.1:{port}')))
        server=grpc.server(futures.ThreadPoolExecutor(max_workers=1));port=server.add_insecure_port('127.0.0.1:0');server.start()
        self.addCleanup(server.stop,0)
        self.assertTrue(probe(3,channel_factory=lambda:grpc.insecure_channel(f'127.0.0.1:{port}')))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopGlueTests(Base):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def window(self):
        from PySide6.QtCore import QProcess
        from PySide6.QtWidgets import QLineEdit,QPlainTextEdit,QSpinBox,QTabWidget,QWidget
        w=SimpleNamespace(kb=self.kb,settings_path=self.dir/'desktop-settings.json',closing=False,worker=object(),voice_worker=None,
                          recorder=SimpleNamespace(stream=None),reminder_worker=None,resource_worker=None,action_worker=None,
                          speech=QProcess(),neural=None,live_worker=None,live_state=LiveState(),telemetry_passphrase=None,self_test_worker=None)
        w.model=QLineEdit('qwen2.5:3b');w.voice=QLineEdit('');w.whisper_path=QLineEdit('');w.rate=QSpinBox();w.volume=QSpinBox()
        w.volume.setValue(70);w.diagnostics=QPlainTextEdit();w.tabs=QTabWidget();w.diagnostics_page=QWidget();w.tabs.addTab(QWidget(),'a');w.tabs.addTab(w.diagnostics_page,'Diagnostics')
        return w

    def test_inputs_capture_busy_job_and_settings(self):
        from sc_copilot import self_test_qt
        values=self_test_qt.inputs(self.window())
        self.assertEqual(values.busy,('a question or background job',));self.assertEqual(values.volume,70);self.assertFalse(values.telemetry_connected)

    def test_unexpected_error_names_type_message_and_place(self):
        from sc_copilot import self_test
        def inner():raise TypeError("open() got an unexpected keyword argument 'metadata_errors'")
        try:inner()
        except TypeError as exc:text=self_test.unexpected(exc)
        self.assertTrue(text.startswith("TypeError: open() got an unexpected keyword argument 'metadata_errors' (in test_self_test.py:"),text)
        self.assertIn(', inner)',text);self.assertNotIn('/',text.split('(in ')[1])
        self.assertEqual(self_test.unexpected(KeyError()),'KeyError.')

    def test_report_records_live_voice_session(self):
        from PySide6.QtWidgets import QCheckBox,QPushButton
        from sc_copilot import self_test,self_test_qt
        w=self.window();w.copilot_button=QPushButton();w.copilot_button.setCheckable(True);w.copilot_button.setChecked(True)
        w.speak_replies=QCheckBox();w.speak_replies.setChecked(True);w.background_wake_active=lambda:True   # speak_alerts missing: left out
        values=self_test_qt.inputs(w)
        session=self_test.report([],values)['session']
        self.assertEqual(session['copilot_mode'],True);self.assertTrue(session['speak_replies']);self.assertTrue(session['wake_listening'])
        self.assertNotIn('speak_alerts',session);self.assertFalse(session['whisper_selected']);self.assertEqual(session['performance'],'light')
        self.assertEqual(self_test.session_summary({'performance':'C:/secret','copilot_mode':'yes','speak_alerts':False}),{'speak_alerts':False})

    def test_work_saves_report_and_fills_playtest(self):
        from sc_copilot import self_test_qt
        values=self_test_qt.inputs(self.window())
        text=self_test_qt.work(values,self.dir,probe=lambda:False,open_url=Mock(side_effect=OSError('down')))
        reports=list((self.dir/'reports').glob('Nexus-self-test-*.json'))
        self.assertEqual(len(reports),1);self.assertIn('Report saved:',text);self.assertIn('Self-test:',text)
        self.assertEqual(json.loads(reports[0].read_text())['kind'],'nexus-self-test')
        self.assertEqual(playtest.load(self.dir/'playtest-results.json')['P03']['status'],'pass')

    def test_work_copies_report_to_desktop(self):
        from sc_copilot import self_test_qt
        values=self_test_qt.inputs(self.window());desk=self.dir/'Desktop';desk.mkdir()
        text=self_test_qt.work(values,self.dir,desktop=str(desk),probe=lambda:False,open_url=Mock(side_effect=OSError('down')))
        copies=list(desk.glob('Nexus-self-test-*.json'));saved=list((self.dir/'reports').glob('Nexus-self-test-*.json'))
        self.assertEqual(len(copies),1);self.assertEqual(copies[0].read_text(),saved[0].read_text());self.assertIn('Copy on your Desktop:',text)
        text=self_test_qt.work(values,self.dir/'second',desktop=str(self.dir/'missing'),probe=lambda:False,open_url=Mock(side_effect=OSError('down')))
        self.assertIn('Desktop copy not saved (FileNotFoundError)',text);self.assertIn('Report saved:',text)

    def test_start_runs_on_its_own_worker_even_while_another_job_runs(self):
        from sc_copilot import self_test_qt
        w=self.window()
        with patch.object(self_test_qt,'work',lambda values,data,progress,cancel,**kw:(progress('Self-test: step…'),'Self-test: 1 pass')[1]):
            self.assertTrue(self_test_qt.start(w));self.assertFalse(self_test_qt.start(w))
            worker=w.self_test_worker;self.assertTrue(worker.wait(5000))
            for _ in range(20):self.app.processEvents()
        self.assertIsNone(w.self_test_worker);self.assertEqual(w.tabs.currentIndex(),1)
        text=w.diagnostics.toPlainText()
        self.assertIn('already running',text);self.assertIn('Self-test: step…',text);self.assertIn('Self-test: 1 pass',text)


if __name__=='__main__':unittest.main()
