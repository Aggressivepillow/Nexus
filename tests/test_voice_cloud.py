import http.client
import importlib.util
import io
import json
import tempfile
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sc_copilot import handy,learned,passphrase_store,settings,thinking_sound,voice_cloud as cloud


NUMPY=unittest.skipUnless(importlib.util.find_spec('numpy'),'n/a on this platform: voice dependencies (numpy) are installed and tested on Windows CI')


class Server:
    def __init__(self,body):self.body=body;self.asked=[]
    def __call__(self,request,timeout):self.asked.append(request);return io.BytesIO(self.body)


def heard(text,warnings=()):return json.dumps({'text':text,'warnings':list(warnings)})


class Base(unittest.TestCase):
    def setUp(self):
        box=tempfile.TemporaryDirectory();self.addCleanup(box.cleanup);self.data=Path(box.name)
        for name in ('protect','unprotect'):
            p=patch.object(passphrase_store,name,lambda b:bytes(x^7 for x in b));p.start();self.addCleanup(p.stop)


class KeyTests(Base):
    def test_a_key_is_stored_encrypted_and_can_be_deleted(self):
        cloud.save_key(self.data,'openai','  sk-test-0123456789 ')
        self.assertNotIn(b'sk-test',(self.data/'openai-key.dpapi').read_bytes())
        self.assertEqual(cloud.key(self.data,'openai'),'sk-test-0123456789')
        cloud.forget(self.data);self.assertEqual(cloud.key(self.data,'openai'),'')

    def test_nonsense_is_not_a_key(self):
        for bad in ('','two words here now','line\nbreak-abcdefgh'):
            with self.assertRaises(ValueError):cloud.save_key(self.data,'google',bad)


class HearingTests(Base):
    PCM=b'\x00\x01'*16000

    def ask(self,value,*,held,server,service='openai',hints=()):
        cloud.save_key(self.data,service,'key-0123456789');cloud.choose(self.data,hearing=service)
        return json.loads(cloud.heard_better(self.data,value,self.PCM,held=held,names=('nexus','Mira'),hints=hints,opener=server))

    def test_nothing_is_sent_while_hearing_stays_on_the_pc(self):
        server=Server(b'{}')
        self.assertEqual(cloud.heard_better(self.data,heard('nexus lights'),self.PCM,held=True,names=(),opener=server),heard('nexus lights'))
        self.assertEqual(server.asked,[])

    def test_room_talk_without_a_name_is_not_sent(self):
        server=Server(b'{"text":"x"}')
        self.assertEqual(self.ask(heard('what is for dinner'),held=False,server=server)['text'],'what is for dinner')
        self.assertEqual(server.asked,[])

    def test_the_services_words_are_used_and_the_pcs_doubts_stay(self):
        server=Server(b'{"text":"Nexus, gear down."}')
        answer=self.ask(heard('nexus here down',['low confidence']),held=False,server=server)
        self.assertEqual(answer,{'text':'Nexus, gear down.','warnings':['low confidence']})
        self.assertEqual(server.asked[0].full_url,'https://api.openai.com/v1/audio/transcriptions')

    def test_crew_name_can_trigger_online_hearing_without_vocabulary(self):
        server=Server(b'{"text":"Mira, status"}')
        self.ask(heard('Mira status'),held=False,server=server)
        self.assertEqual(len(server.asked),1)
        self.assertNotIn(b'name="keywords[]"',server.asked[0].data)

    def test_google_is_read(self):
        server=Server(json.dumps({'candidates':[{'content':{'parts':[{'text':'gear down'}]}}]}).encode())
        self.assertEqual(self.ask(heard('here down'),held=True,server=server,service='google')['text'],'gear down')

    def test_the_services_are_told_the_same_names_as_the_pc(self):
        words=('Orison','Lorville','Orison','bad\r\nvalue')
        reply=json.dumps({'candidates':[{'content':{'parts':[{'text':'go to Orison'}]}}]}).encode()
        server=Server(reply)
        self.ask(heard('go to horizon'),held=True,server=server,service='google',hints=words)
        sent=json.loads(server.asked[0].data)['generationConfig']['audioTranscriptionConfig']
        self.assertEqual(sent,{'customVocabulary':['Orison','Lorville']})
        server=Server(b'{"text":"go to Orison"}')
        self.ask(heard('go to horizon'),held=True,server=server,hints=words)
        body=server.asked[0].data
        self.assertEqual(body.count(b'name="keywords[]"'),2)
        self.assertIn(b'name="keywords[]"\r\n\r\nLorville\r\n--',body)
        self.assertIn(b'name="keywords[]"\r\n\r\nOrison\r\n--',body)

    def test_refused_names_are_left_off_once(self):
        asked=[]
        def server(request,timeout):
            asked.append(json.loads(request.data))
            if 'generationConfig' in asked[-1]:raise urllib.error.HTTPError(request.full_url,400,'no',{},None)
            return io.BytesIO(json.dumps({'candidates':[{'content':{'parts':[{'text':'gear down'}]}}]}).encode())
        self.assertEqual(self.ask(heard('here down'),held=True,server=server,service='google',hints=('Orison',))['text'],'gear down')
        self.assertEqual(len(asked),2)

    def test_a_bad_key_is_not_asked_twice(self):
        asked=[]
        def server(request,timeout):
            asked.append(request);raise urllib.error.HTTPError(request.full_url,403,'no',{},None)
        self.assertEqual(self.ask(heard('gear down'),held=True,server=server,service='google',hints=('Orison',))['text'],'gear down')
        self.assertEqual(len(asked),1)

    def test_a_line_that_drops_leaves_the_pcs_words(self):
        for error in (http.client.IncompleteRead(b'{'),http.client.BadStatusLine('x'),TimeoutError(),urllib.error.URLError('no network')):
            def server(request,timeout,error=error):raise error
            self.assertEqual(self.ask(heard('gear down'),held=True,server=server,service='google')['text'],'gear down')

    def test_a_failure_leaves_the_pcs_words(self):
        for body in (b'nonsense',b'{}',b'[]'):
            self.assertEqual(self.ask(heard('gear down'),held=True,server=Server(body))['text'],'gear down')


class TalkingTests(Base):
    @NUMPY
    def test_voice_list_and_speech(self):
        listed=Server(json.dumps({'voices':[{'voice_id':'abcdefgh1234','name':'Ava'},{'voice_id':'../x','name':'bad'}]}).encode())
        self.assertEqual(cloud.eleven_voices('k'*12,listed),{'abcdefgh1234':'Ava'})
        cloud.save_key(self.data,'elevenlabs','key-0123456789')
        server=Server(b'\x00\x40\x00\x40\x01')
        pieces=list(cloud.Voices(self.data,None,server).stream('eleven:abcdefgh1234','Hello'))
        self.assertEqual([len(p) for p in pieces],[2]);self.assertAlmostEqual(float(pieces[0][0]),0.5)
        self.assertIn('/v1/text-to-speech/abcdefgh1234?',server.asked[0].full_url)

    def test_thinking_sound_defaults_on_and_respects_a_saved_opt_out(self):
        path=self.data/'settings.json'
        self.assertIs(settings.load(path)['thinking_sound'],True)
        path.write_text('{}',encoding='utf-8')
        self.assertIs(settings.load(path)['thinking_sound'],True)
        settings.update(path,thinking_sound=False)
        settings.update(path,volume=45)
        self.assertIs(settings.load(path)['thinking_sound'],False)

    def test_the_chosen_online_voice_survives_a_save(self):
        path=self.data/'settings.json';settings.update(path,own_voice='eleven:abcdefgh1234',thinking_sound=True)
        saved=settings.load(path)
        self.assertEqual((saved['own_voice'],saved['thinking_sound']),('eleven:abcdefgh1234',True))

    def test_a_picture_must_be_a_picture(self):
        import base64
        good=Server(json.dumps({'data':[{'b64_json':base64.b64encode(b'\x89PNG123').decode()}]}).encode())
        self.assertEqual(cloud.draw_face('k'*12,'a pilot',good),b'\x89PNG123')
        with self.assertRaises(ValueError):cloud.draw_face('k'*12,'a pilot',Server(json.dumps({'data':[{'b64_json':'aGk='}]}).encode()))


class WarningTests(unittest.TestCase):
    def test_an_online_voice_never_replaces_the_recorded_warnings(self):
        from sc_copilot.kokoro_voice import Speaker
        speaker=Speaker(lambda:None,lambda device:None,own_factory=lambda:None);self.addCleanup(speaker.close)
        speaker.configure(own='eleven:abcdefgh1234',own_warnings=True)
        self.assertTrue(speaker._online())
        with patch('sc_copilot.voice_clips.cockpit',return_value=True),patch('sc_copilot.voice_clips.plan',return_value=['clip']):
            self.assertEqual(speaker.recordings(['Missile.']),['clip'])


class SmallThingTests(Base):
    def test_time_and_forget_wordings(self):
        for text,kind in (('what time is it','clock'),("Nexus, what's today's date?",'clock'),('forget the learned commands','unlearn')):
            self.assertEqual(handy.parse(text),(kind,''),text)
        self.assertIsNone(handy.parse('what time is it at Lorville'))
        self.assertEqual(handy.clock(datetime(2026,12,26,9,5)),"It is 9:05 AM Eastern on Saturday, December 26, 2026, by this PC's clock.")

    def test_words_are_learned_on_the_third_pick_only(self):
        for turn in range(3):
            self.assertEqual(learned.recall(self.data,'brighten this place'),'')
            learned.note(self.data,'Brighten this place!','v_lights')
        self.assertEqual(learned.recall(self.data,'brighten this place'),'v_lights')
        learned.note(self.data,'brighten this place','v_other');self.assertEqual(learned.recall(self.data,'brighten this place'),'')
        learned.forget(self.data);self.assertEqual(learned.load(self.data),{})

    def test_what_cannot_be_undone_is_never_learned(self):
        for action in ('v_eject','v_self_destruct','v_weapon_attack1'):
            for _ in range(5):learned.note(self.data,'do the thing',action)
        self.assertEqual(learned.load(self.data),{})

    @NUMPY
    def test_the_thinking_sound_plays_and_never_raises(self):
        played=[]
        thinking_sound.play(None,50,player=lambda samples,rate,device:played.append(len(samples)))
        self.assertTrue(played[0])
        thinking_sound.play(None,50,player=lambda *a,**k:1/0)


if __name__=='__main__':unittest.main()
