import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from sc_copilot import fps_tuner

XML=(b'<Attributes Version="35">\r\n <Attr name="SysSpec_ShadowMaps" value="3"/>\r\n <Attr name="VSync" value="1"/>\r\n'
     b' <Attr name="FOV" value="67.6"/>\r\n <Attr name="Upscaling" value="2"/>\r\n</Attributes>\r\n')


def game(root):
    live=Path(root)/'LIVE';folder=live/'USER'/'Client'/'0'/'Profiles'/'default';folder.mkdir(parents=True)
    (folder/'attributes.xml').write_bytes(XML);return live


class FileTests(unittest.TestCase):
    def test_only_the_named_values_change_and_nothing_is_added(self):
        new=fps_tuner.changed(XML,{'SysSpec_ShadowMaps':'1','SysSpec_WaterSim':'1'})
        self.assertEqual(new,XML.replace(b'"SysSpec_ShadowMaps" value="3"',b'"SysSpec_ShadowMaps" value="1"'))
        with self.assertRaises(ValueError):fps_tuner.changed(XML,{'VSync':'0"/><x'})

    def test_read_and_write_the_games_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path=fps_tuner.settings_file(game(temp));fps_tuner.write(path,{'VSync':'0'})
            self.assertEqual(fps_tuner.read(path)['VSync'],'0')
            path.write_bytes(b'nothing')
            with self.assertRaises(ValueError):fps_tuner.read(path)


class RunTests(unittest.TestCase):
    values={'SysSpec_ShadowMaps':'3','VSync':'1','Upscaling':'2'}

    def test_keeps_only_clear_gains(self):
        run=fps_tuner.plan(self.values,{},['SysSpec_ShadowMaps','VSync'])
        self.assertEqual(run['total'],3)
        self.assertTrue(fps_tuner.record(run,50))
        self.assertEqual(fps_tuner.wanted(run),{'SysSpec_ShadowMaps':'1','VSync':'1'})
        self.assertTrue(fps_tuner.record(run,51))       # 2%: noise, not worth the picture
        self.assertEqual(fps_tuner.wanted(run),{'SysSpec_ShadowMaps':'3','VSync':'0'})
        self.assertFalse(fps_tuner.record(run,60))
        self.assertEqual(run['best'],{'SysSpec_ShadowMaps':'3','VSync':'0'})
        self.assertEqual([r['kept'] for r in run['results']],[False,False,True])
        self.assertIn('no clear gain',fps_tuner.line(run['results'][1]))

    def test_a_value_the_game_put_back_is_not_kept(self):
        run=fps_tuner.plan(self.values,{},['VSync']);fps_tuner.record(run,50);fps_tuner.record(run,90,reverted=True)
        self.assertEqual(run['best'],{'VSync':'1'})

    def test_a_setting_the_player_changed_in_game_can_be_tried(self):
        seen=fps_tuner.learn({},{'Upscaling':'0'});fps_tuner.learn(seen,self.values)
        self.assertIn('Upscaling',[n for n,_,_ in fps_tuner.tunable(self.values,seen)])
        self.assertEqual(fps_tuner.plan(self.values,seen,['Upscaling'])['queue'],[['Upscaling','0']])

    def test_settings_nexus_depends_on_are_never_learned(self):
        values={'GameTelemetryEnabled':'1','Width':'5120','AudioMasterVolume':'1'}
        self.assertEqual(fps_tuner.tunable(values,{n:['0',v] for n,v in values.items()}),[])

    def test_nothing_to_try(self):
        with self.assertRaises(ValueError):fps_tuner.plan({'VSync':'0'},{},['VSync'])

    def test_sampler_skips_loading_and_takes_the_middle(self):
        sampler=fps_tuner.Sampler(warmup=10,measure=20,least=3)
        for now,fps in ((0,5),(10,40),(20,60),(29,None)):sampler.add(now,fps)
        self.assertFalse(sampler.done())
        sampler.add(30,50)
        self.assertTrue(sampler.done());self.assertEqual(sampler.score(),50)


class LiveTests(unittest.TestCase):
    def test_spoken_commands_are_whole_sentences_only(self):
        self.assertEqual(fps_tuner.spoken('Measure now.'),'measure')
        self.assertEqual(fps_tuner.spoken('skip this one'),'skip')
        self.assertIsNone(fps_tuner.spoken('flight ready'))
        self.assertIsNone(fps_tuner.spoken('are we ready to jump'))

    def test_upscaling_is_suggested_first_and_only_clear_gains_stay(self):
        test=fps_tuner.live_plan({'VSync':'1'},{},['VSync'])
        self.assertEqual(test['suggest'],['Upscaling: a different choice','Upscaling method: a different choice','VSync: Off'])
        self.assertFalse(fps_tuner.live_record(test,None,50))
        self.assertFalse(fps_tuner.live_record(test,'A',51))
        self.assertTrue(fps_tuner.live_record(test,'B',60))
        self.assertEqual(test['best_fps'],60)
        self.assertIn('put it back',fps_tuner.live_line(test['results'][1]))


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class PageTests(unittest.TestCase):
    def test_a_whole_run_from_start_to_best(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QLabel
        app=QApplication.instance() or QApplication([])
        from sc_copilot.fps_tuner_qt import PerformancePage

        class Off:
            def isChecked(self):return False
        class Telemetry:
            fps=50
            def snapshot(self):return 0,{'perf_fps':self.fps},True
        class Owner:
            speak_alerts=Off();live_state=Telemetry()

        with tempfile.TemporaryDirectory() as temp:
            live=game(temp);data=Path(temp)/'data';data.mkdir();now=[0];open_=[False];owner=Owner()
            def make():return PerformancePage(owner,data,QLabel,running=lambda:open_[0],live=lambda:live,clock=lambda:now[0])
            page=make();path=fps_tuner.settings_file(live)
            page.rows['SysSpec_ShadowMaps'][0].setChecked(False)
            open_[0]=True;page.start();self.assertIsNone(page.run_now())      # not while the game runs
            open_[0]=False;page.start();page.timer.stop();self.assertTrue(list((data/'game_backups').iterdir()))

            def play(fps):
                owner.live_state.fps=fps
                for _ in range(400):
                    now[0]+=2;page.tick(True)
                    if page.state['phase']=='measured':break
                for _ in range(3):page.tick(False)
            play(50)
            self.assertEqual(fps_tuner.read(path)['VSync'],'0')
            page=make();page.timer.stop()      # Nexus restarted mid-run
            page.clock=lambda:now[0]
            play(70)
            self.assertIsNone(page.run_now())
            self.assertEqual(fps_tuner.read(path)['VSync'],'0')
            self.assertIn('Best: 70 FPS',page.status.text())
            page.undo();self.assertEqual(path.read_bytes(),XML)

            # live test: the game stays open and nothing is written
            self.assertFalse(page.take('measure now','wake'))
            def measure(fps):
                owner.live_state.fps=fps
                for _ in range(60):
                    now[0]+=2;page.tick()
                    if page.measuring is None:break
            page.start_live();measure(50)
            self.assertTrue(page.take('measure now','wake'));measure(65)
            self.assertIn('keep that change',page.status.text())
            self.assertTrue(page.take('finish the test','wake'))
            self.assertIn('Kept: Upscaling: a different choice',page.status.text())
            self.assertEqual(path.read_bytes(),XML)
            page.deleteLater();app.processEvents()


if __name__=='__main__':unittest.main()
