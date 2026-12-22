import importlib.util
import json
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

from sc_copilot.kokoro_voice import Speaker

numpy=importlib.util.find_spec('numpy')
if numpy:
    import numpy as np
    from sc_copilot import pocket_voice


def speech(seconds,rate=24000,level=0.4):
    return (level*np.sin(2*np.pi*220*np.arange(int(seconds*rate))/rate)).astype(np.float32)


def write_wav(path,samples,rate,width=2,channels=1):
    data=np.repeat(samples[:,None],channels,axis=1).ravel()
    if width==1:raw=((data*127)+128).astype(np.uint8).tobytes()
    elif width==3:raw=b''.join(int(v*8388607).to_bytes(3,'little',signed=True) for v in data)
    else:raw=(data*(32767 if width==2 else 2147483647)).astype('<i2' if width==2 else '<i4').tobytes()
    with wave.open(str(path),'wb') as f:
        f.setnchannels(channels);f.setsampwidth(width);f.setframerate(rate);f.writeframes(raw)


@unittest.skipUnless(numpy,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
class Recordings(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.dir=Path(temp.name)

    def test_reads_common_wav_widths_and_rates_as_24k_mono(self):
        for width,rate,channels in ((1,24000,1),(2,44100,2),(3,48000,1),(4,16000,2)):
            path=self.dir/f'{width}.wav';write_wav(path,speech(1,rate),rate,width,channels)
            got=pocket_voice.read_wav(path)
            self.assertEqual(len(got),24000,(width,rate))
            self.assertAlmostEqual(float(np.abs(got[2000:-2000]).max()),0.4,delta=0.02)

    def test_resampling_removes_what_the_new_rate_cannot_hold(self):
        high=(0.5*np.sin(2*np.pi*18000*np.arange(48000)/48000)).astype(np.float32)
        self.assertLess(float(np.abs(pocket_voice.resample(high,48000)[1000:-1000]).max()),0.02)

    def test_refuses_what_is_not_a_plain_wav(self):
        path=self.dir/'x.wav';path.write_bytes(b'ID3 not a wave file')
        with self.assertRaisesRegex(ValueError,'PCM'):pocket_voice.read_wav(path)

    def test_prepare_trims_caps_and_levels(self):
        quiet=np.concatenate((np.zeros(48000),speech(40,level=0.1),np.zeros(48000))).astype(np.float32)
        got=pocket_voice.prepare(quiet)
        self.assertEqual(len(got),30*24000);self.assertAlmostEqual(float(np.abs(got).max()),0.9,places=3)

    def test_prepare_refuses_short_or_silent(self):
        for bad in (speech(2),np.zeros(24000*10,dtype=np.float32),np.zeros(0,dtype=np.float32)):
            with self.assertRaises(ValueError):pocket_voice.prepare(bad)


@unittest.skipUnless(numpy,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
class Voices(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.dir=Path(temp.name)

    def test_a_voice_needs_permission_confirmed(self):
        for answer in (False,None,'yes'):
            with self.assertRaisesRegex(ValueError,'permission'):pocket_voice.add(self.dir,'Me',speech(8),confirmed=answer)
        self.assertEqual(pocket_voice.listing(self.dir),{})

    def test_add_list_and_remove(self):
        key=pocket_voice.add(self.dir,'  My   voice ',speech(8),confirmed=True)
        self.assertEqual(pocket_voice.listing(self.dir),{key:'My voice'})
        self.assertEqual(len(pocket_voice.read_wav(pocket_voice.folder(self.dir)/(key+'.wav'))),8*24000)
        with self.assertRaisesRegex(ValueError,'already'):pocket_voice.add(self.dir,'MY VOICE',speech(8),confirmed=True)
        with self.assertRaisesRegex(ValueError,'name'):pocket_voice.add(self.dir,'  ',speech(8),confirmed=True)
        pocket_voice.remove(self.dir,key)
        self.assertEqual(pocket_voice.listing(self.dir),{});self.assertEqual(list(pocket_voice.folder(self.dir).glob('*.wav')),[])

    def test_keeps_a_limited_number(self):
        for i in range(pocket_voice.MAX_VOICES):pocket_voice.add(self.dir,f'v{i}',speech(5),confirmed=True)
        with self.assertRaisesRegex(ValueError,'Delete one'):pocket_voice.add(self.dir,'one more',speech(5),confirmed=True)

    def test_ignores_a_damaged_or_hostile_index(self):
        root=pocket_voice.folder(self.dir);root.mkdir()
        for text in ('not json','[]',json.dumps({'../../x':{'name':'a'},'0123456789ab':{'name':'no recording'}})):
            (root/'index.json').write_text(text,encoding='utf-8')
            self.assertEqual(pocket_voice.listing(self.dir),{})
        with self.assertRaises(ValueError):pocket_voice.remove(self.dir,'../index')


class Text(unittest.TestCase):
    @unittest.skipUnless(numpy,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
    def test_long_sentences_are_split_at_punctuation_then_words(self):
        count=lambda t:len(t.split())
        self.assertEqual(pocket_voice.split_text('one two, three four, five',count,3),['one two,','three four, five'])
        self.assertEqual(pocket_voice.split_text('a b c d e',count,2),['a b','c d','e'])
        self.assertEqual(pocket_voice.split_text('   ',count),[])

    @unittest.skipUnless(numpy,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
    def test_prompt_is_capitalised_and_closed(self):
        self.assertEqual(pocket_voice.prompt('gear down'),('Gear down.',5))
        self.assertEqual(pocket_voice.prompt('Your landing gear is down now!'),('Your landing gear is down now!',3))


class Audio(list):
    """Enough of a numpy array for the speaker: scaling and slicing."""
    def __mul__(self,factor):return Audio(x*factor for x in self)
    def __getitem__(self,part):return Audio(list.__getitem__(self,part))


class Own:
    def __init__(self,fail=False,after=0):self.fail=fail;self.after=after;self.said=[];self.warmed=[]
    def warm(self,key):
        if self.fail:raise ValueError('missing')
        self.warmed.append(key)
    def stream(self,key,text):
        self.said.append((key,text))
        for i in range(3):
            if self.fail and i>=self.after:raise RuntimeError('boom')
            yield Audio([0.5]*100)


class Kokoro:
    def __init__(self):self.texts=[]
    def synth(self,text,speed=1.0,voice=None,mood=None,strength=1.0):
        self.texts.append(text);return Audio([1.0]*100)


class Speaking(unittest.TestCase):
    def speaker(self,own,effect='off',**more):
        written=[];events=[];done=threading.Event();kokoro=Kokoro()
        class Output:
            def __init__(self,device=None):pass
            def write(self,block):written.extend(block)
            def close(self):pass
        def event(kind,gen):
            events.append(kind)
            if kind in ('finished','failed'):done.set()
        speaker=Speaker(lambda:kokoro,Output,event,own_factory=lambda:own)
        speaker.configure(volume=100,voice='nexus_signature',effect=effect,own='0123456789ab',**more)
        return speaker,kokoro,written,events,done

    def test_the_ship_computer_speaks_with_the_own_voice_piece_by_piece(self):
        own=Own();speaker,kokoro,written,events,done=self.speaker(own)
        speaker.say('Hello there.');self.assertTrue(done.wait(5))
        self.assertEqual(own.said,[('0123456789ab','Hello there.')]);self.assertEqual(kokoro.texts,[])
        self.assertEqual(written.count(0.5),300);self.assertEqual(events,['started','finished']);self.assertFalse(speaker.active())

    def test_warnings_stay_acted_unless_the_player_asks_for_their_own_voice(self):
        speaker,*_=self.speaker(Own())
        self.assertIsNotNone(speaker.recordings(['Shields down!']))
        speaker.configure(voice='am_michael',own='0123456789ab')
        self.assertIsNotNone(speaker.recordings(['Shields down!']),'also when the Kokoro voice behind it is not a Nexus one')
        speaker.configure(voice='nexus_signature',own='0123456789ab',clips=False)
        self.assertIsNone(speaker.recordings(['Shields down!']))
        speaker.configure(voice='nexus_signature',own='0123456789ab',own_warnings=True)
        self.assertIsNone(speaker.recordings(['Shields down!']))

    def test_crew_members_keep_their_voices(self):
        own=Own();speaker,kokoro,_,_,done=self.speaker(own)
        speaker.say('Cleared to land.',voice='am_michael');self.assertTrue(done.wait(5))
        self.assertEqual((own.said,kokoro.texts),([],['Cleared to land.']))

    def test_a_broken_own_voice_falls_back_to_kokoro(self):
        own=Own(fail=True);speaker,kokoro,written,events,done=self.speaker(own)
        speaker.say('Fuel is low.');self.assertTrue(done.wait(5))
        self.assertEqual(kokoro.texts,['Fuel is low.']);self.assertEqual(events,['own_failed','started','finished'])
        done.clear();speaker.say('Still here.');self.assertTrue(done.wait(5))
        self.assertEqual(len(own.said),1,'it is not tried again')

    def test_a_failure_part_way_does_not_repeat_the_line(self):
        own=Own(fail=True,after=1);speaker,kokoro,written,events,done=self.speaker(own)
        speaker.say('Fuel is low.');self.assertTrue(done.wait(5))
        self.assertEqual((kokoro.texts,written.count(0.5)),([],100));self.assertIn('own_failed',events)

    def test_warm_loads_the_voice_and_no_own_factory_means_kokoro(self):
        own=Own();speaker,*_=self.speaker(own);speaker.warm()
        for _ in range(500):
            if own.warmed:break
            time.sleep(0.01)
        self.assertEqual(own.warmed,['0123456789ab'])
        plain=Speaker(lambda:Kokoro(),lambda d=None:None);plain.configure(own='0123456789ab');self.assertEqual(plain.own,'')


class Setting(unittest.TestCase):
    def test_warnings_in_the_own_voice_are_off_by_default(self):
        from sc_copilot.settings import validate
        self.assertIs(validate({})['own_voice_warnings'],False)

    def test_only_a_voice_id_is_kept(self):
        from sc_copilot.settings import validate
        self.assertEqual(validate({'own_voice':'0123456789ab'})['own_voice'],'0123456789ab')
        for bad in ('../x','abc',7):self.assertEqual(validate({'own_voice':bad})['own_voice'],'')


class Session:
    """Stands in for one onnxruntime session; the main model signals the end after three frames."""
    def __init__(self,name,log):self.name=name;self.log=log;self.steps=0
    def run(self,_,feed):
        self.log.append(self.name)
        if self.name=='text_conditioner.onnx':return [np.zeros((1,feed['token_ids'].shape[1],4),np.float32)]
        if self.name=='flow_lm_flow_int8.onnx':return [np.ones((1,2),np.float32)]
        if self.name=='mimi_encoder.onnx':return [np.zeros((1,5,4),np.float32)]
        if self.name=='mimi_decoder_int8.onnx':return [np.full((1,feed['latent'].shape[1]*10),0.25,np.float32),feed['cache']+1]
        making=feed['sequence'].shape[1]==1
        self.steps=self.steps+1 if making else 0
        return [np.zeros((1,4),np.float32),np.array([[0.0 if self.steps>20 else -9.0]]),feed['cache']+1]


@unittest.skipUnless(numpy,'n/a on this platform: voice dependencies (misaki, numpy) are installed and tested on Windows CI')
class Engine(unittest.TestCase):
    def engine(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);root=Path(temp.name)
        manifest=[{'input_name':'cache','dtype':'float32','shape':[1],'fill':'zeros','index':0}]
        (root/'bundle.json').write_text(json.dumps(dict(sample_rate=24000,latent_dim=2,conditioning_dim=4,frame_rate=12.5,
            insert_bos_before_voice=True,flow_lm_state_manifest=manifest,mimi_state_manifest=manifest)),encoding='utf-8')
        np.save(root/'bos_before_voice.npy',np.zeros((1,1,4),np.float32))
        log=[]
        class Options:pass
        class Runtime:
            SessionOptions=Options
            InferenceSession=staticmethod(lambda path,options,providers:Session(Path(path).name,log))
        class Tokens:
            encode=staticmethod(lambda text:[1]*(len(text.split())+20))
        return pocket_voice.PocketEngine(root,rt=Runtime,tokenizer=Tokens,seed=1),log

    def test_streams_pieces_and_stops_at_the_end_signal(self):
        engine,log=self.engine();voice=engine.voice(speech(5))
        self.assertIn('mimi_encoder.onnx',log)
        pieces=list(engine.stream('plot the route',voice))
        self.assertEqual([len(p) for p in pieces],[80,80,90])     # 8, 8 and the remaining 9 frames
        self.assertTrue(all(p.dtype==np.float32 for p in pieces))
        self.assertEqual(float(voice['cache'][0]),1.0,'the saved voice state is not changed by speaking')

    def test_a_missed_end_signal_cannot_run_on(self):
        engine,_=self.engine();voice=engine.voice(speech(5))
        engine.main.run=lambda _,feed:[np.zeros((1,4),np.float32),np.array([[-9.0]]),feed['cache']+1]
        self.assertLess(sum(len(p) for p in engine.stream('hi',voice)),10*200)

    def test_saved_voice_is_loaded_once_and_names_follow_pronunciations(self):
        engine,log=self.engine()
        with tempfile.TemporaryDirectory() as data:
            key=pocket_voice.add(data,'Me',speech(6),confirmed=True)
            (Path(data)/'pronunciations.txt').write_text('Hurston = Hur ston\n',encoding='utf-8')
            voices=pocket_voice.OwnVoices(data,engine=engine);heard=[]
            engine.stream=lambda text,state:(heard.append(text),iter(()))[1]
            list(voices.stream(key,'Hurston ahead.'));list(voices.stream(key,'Again.'))
            self.assertEqual(heard,['hur ston ahead.','Again.']);self.assertEqual(log.count('mimi_encoder.onnx'),1)
            with self.assertRaisesRegex(ValueError,'deleted'):voices.warm('ffffffffffff')


if __name__=='__main__':
    unittest.main()
