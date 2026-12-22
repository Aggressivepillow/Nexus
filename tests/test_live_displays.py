import os
import unittest
from importlib.util import find_spec
from sc_copilot import official_telemetry as official
from sc_copilot.live_displays import (Attitude,activity,conditions,distance_text,eta_text,life_after,perf_rows,project,
                                      quantum_phase,shield_faces,turn,view,worst)
from sc_copilot.live_telemetry import LiveState,present,project as project_all


def message():
    return official.response_class()()

FLIGHT={'ship_class':'ANVL_Arrow','heading_raw':90.0,'speed_raw':200.0,'vertical_speed_indicator_raw':0.0,'hull_pct':80.0,
        'shield_pct':70.0,'shield_front_pct':90.0,'shield_back_pct':60.0,'shield_left_pct':30.0,'shield_right_pct':10.0,
        'landing_gear':'VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED','vehicle_lights_enabled':True,'boost_engaged':True,
        'master_mode':'VEHICLE_MASTER_MODE_SCM','altitude_raw':1200.0,'vehicle_type':'spaceship','quantum_fuel_pct':50.0,
        'warning_hit':'ANNUNCIATOR_STATE_MAJOR_ON','door_open_state':'DOOR_OPEN_STATE_OPENED','qt_state':'idle'}
BODY={'actor_locomotion':'ACTOR_LOCOMOTION_STATE_ON_FOOT','actor_health_current':20.0,'actor_health_max':100.0,
      'actor_oxygen_current':30.0,'actor_oxygen_max':100.0,'actor_heart_rate_raw':180.0,'actor_body_temperature_current':31.0,
      'actor_hunger_current':4.0,'actor_hunger_max':100.0,'actor_thirst_current':20.0,'actor_thirst_max':100.0,
      'actor_intoxication_level':3,'environment_radiation_raw':2.0,'environment_breathable':False,
      'environment_temperature_raw':-40.0,'actor_gravity_raw':1.0,'actor_pressure_raw':0.2,'crime_stat':3,'armistice_zone':False,
      'jurisdiction':'Hurston Dynamics','location_names':('Stanton','Hurston','Lorville')}
PERF={'perf_fps':18.0,'perf_frame_ms':55.0,'perf_main_ms':20.0,'perf_render_ms':12.0,'perf_gpu_ms':14.0,'perf_vram_used_mb':15800.0,
      'perf_vram_budget_mb':16000.0,'net_ping_ms':90.0,'net_loss_pct':6.0,'server_fps':8.0,'server_hitches':3}


class ProjectionTests(unittest.TestCase):
    def test_vehicle_operator_quantum_and_performance(self):
        msg=message();v=msg.vehicle.state;v.type=1;v.quantum_travel.state=3;v.quantum_travel.spool_ratio=0.5
        msg.actor.state.operator_mode=7
        for n in ('Arbor MH1 Mining Laser','Arbor MH1 Mining Laser','  CF-117   Bulldog ','bad\x07'):msg.weapons.weapons.add(name=n)
        d=msg.game.debug;d.fps=61.23;d.frame_time_ms=16.4;d.gpu_ms=9.0;d.vram.used_mb=9000;d.vram.budget_mb=16000
        d.network.ping_ms=42.0;d.server.fps=29.5
        values=project(msg,present)
        self.assertEqual((values['vehicle_type'],values['operator_mode']),('spaceship','mining'))
        self.assertEqual((values['qt_spool_pct'],values['qt_calibration_pct']),(50.0,0.0))   # Absent ratio inside a present message is 0.
        self.assertEqual((values['perf_fps'],values['perf_gpu_ms'],values['net_ping_ms'],values['server_fps']),(61.2,9.0,42.0,29.5))
        self.assertEqual((values['net_loss_pct'],values['server_hitches'],values['perf_vram_used_mb']),(0.0,0,9000))
        self.assertEqual(project_all(msg)['qt_state'],'aligning')
        self.assertEqual(values['weapon_names'],('Arbor MH1 Mining Laser','CF-117 Bulldog'))

    def test_absent_and_bad_values(self):
        self.assertEqual(project(message(),present),{})
        msg=message();msg.game.debug.fps=float('inf');msg.game.debug.network.packet_loss_percent=250
        values=project(msg,present)
        self.assertNotIn('perf_fps',values);self.assertNotIn('net_loss_pct',values)


class LogicTests(unittest.TestCase):
    def test_activity(self):
        self.assertEqual(activity({}),'offline')
        self.assertEqual(activity({'x':1},'downed'),'downed')
        self.assertEqual(activity({'qt_state':'traveling'}),'quantum')
        self.assertEqual(activity({'actor_locomotion':'ACTOR_LOCOMOTION_STATE_ON_FOOT'}),'on_foot')
        self.assertEqual(activity({'actor_locomotion':'ACTOR_LOCOMOTION_STATE_EVA'}),'eva')
        self.assertEqual(activity({'operator_mode':'turret'}),'combat')
        self.assertEqual(activity({'actor_crew_role':'ACTOR_CREW_ROLE_GUNNER'}),'combat')
        self.assertEqual(activity({'ship_class':'x','warning_missile':'ANNUNCIATOR_STATE_MINOR_FLASHING'}),'combat')
        for mode in ('mining','salvage','scanning','refuel'):self.assertEqual(activity({'operator_mode':mode}),mode)
        self.assertEqual(activity({'operator_mode':'quantum_navigation'}),'quantum')
        self.assertEqual(activity({'ship_class':'x','warning_hit':'ANNUNCIATOR_STATE_NOMINAL'}),'flight')
        self.assertEqual(activity({'actor_health_current':1.0}),'on_foot')
        self.assertEqual(activity({'crime_stat':0}),'offline')

    def test_life_events(self):
        self.assertEqual(life_after(None,('GAME_EVENT_TYPE_ACTOR_DOWNED',)),'downed')
        self.assertEqual(life_after('downed',('GAME_EVENT_TYPE_ACTOR_DEAD',)),'dead')
        self.assertIsNone(life_after('dead',('GAME_EVENT_TYPE_ACTOR_RESPAWN',)))
        self.assertEqual(life_after('downed',('GAME_EVENT_TYPE_ACTOR_ENTER_SEAT',)),'downed')

    def test_attitude_estimates(self):
        self.assertEqual(turn(350,10),20);self.assertEqual(turn(10,350),-20)
        a=Attitude().update({'heading_raw':0.0,'speed_raw':100.0,'vertical_speed_indicator_raw':50.0},0)
        self.assertAlmostEqual(a.climb,30.0,places=3);self.assertEqual(a.bank,0)
        for i in range(1,8):a.update({'heading_raw':(i*10.0)%360,'speed_raw':100.0,'vertical_speed_indicator_raw':0.0},i*0.25)
        self.assertGreater(a.bank,30);self.assertLessEqual(a.bank,60);self.assertEqual(a.climb,0)
        a.update({'heading_raw':float('nan')},3);self.assertIsNone(a.heading)
        slow=Attitude().update({'heading_raw':0.0,'speed_raw':1.0,'vertical_speed_indicator_raw':1.0},0)
        self.assertEqual(slow.climb,0)

    def test_conditions(self):
        found={c.label:c for c in conditions(BODY,'downed')}
        self.assertEqual(found['Downed'].severity,'critical');self.assertEqual(found['Health'].severity,'critical')
        self.assertEqual((found['Oxygen'].severity,found['Oxygen'].area),('serious','chest'))
        self.assertEqual(found['Heart rate'].severity,'serious');self.assertEqual(found['Too cold'].severity,'serious')
        self.assertEqual(found['Hungry'].severity,'critical');self.assertEqual(found['Thirsty'].severity,'minor')
        self.assertEqual(found['Overdosed'].severity,'critical');self.assertIn('Radiation',found);self.assertIn('Unbreathable air',found)
        self.assertEqual(worst(found.values()),3)
        self.assertEqual(conditions({'actor_health_current':100.0,'actor_health_max':100.0,'actor_heart_rate_raw':70.0}),[])
        self.assertEqual(conditions({},'dead')[0].label,'Dead')
        hot=conditions({'actor_body_temperature_current':39.0,'actor_heart_rate_raw':35.0,'actor_intoxication_level':1})
        self.assertEqual([c.label for c in hot],['Heart rate','Too hot','Mildly intoxicated'])
        self.assertEqual(conditions({'actor_health_current':5.0,'actor_health_max':0.0}),[])

    def test_shields_quantum_and_text(self):
        self.assertEqual(shield_faces(FLIGHT),(90.0,60.0,30.0,10.0))
        self.assertEqual(shield_faces({'shield_front_pct':1.0,'shield_back_pct':2.0}),(1.0,2.0))
        self.assertEqual(shield_faces({'shield_pct':40.0}),(40.0,));self.assertEqual(shield_faces({}),())
        self.assertEqual(quantum_phase({'qt_state':'aligning','qt_spool_pct':40.0}),'spooling')
        self.assertEqual(quantum_phase({'qt_state':'aligning','qt_spool_pct':100.0}),'calibrating')
        self.assertEqual(quantum_phase({'qt_state':'traveling'}),'traveling');self.assertIsNone(quantum_phase({}))
        self.assertEqual((distance_text(5.0),distance_text(12345.0),distance_text(2.5e6),distance_text(None)),('5.0 km','12.3 Mm','2.50 Gm','—'))
        self.assertEqual((eta_text(75),eta_text(3725),eta_text(-1)),('1:15','1:02:05','—'))

    def test_perf_rows(self):
        rows={label:(value,sev) for label,value,sev in perf_rows(PERF)}
        self.assertEqual(rows['Game FPS'],('18','serious'));self.assertEqual(rows['Frame time'],('55.0 ms','serious'))
        self.assertEqual(rows['Video memory'][1],'minor');self.assertEqual(rows['Packet loss'],('6.0%','serious'))
        self.assertEqual(rows['Server FPS'],('8','minor'));self.assertEqual(rows['Server hitches'],('3','ok'))
        self.assertEqual(perf_rows({}),[])

    def test_view_and_live_state(self):
        v=view('Receiving frames',FLIGHT,True)
        self.assertEqual((v.activity,v.tab,v.label,v.ship,v.crime),('combat','ship','Combat','ANVL_Arrow',None))
        self.assertEqual(view('x',FLIGHT,False).activity,'offline')
        self.assertEqual(view('x',{'vehicle_type':'ground','speed_raw':1.0},True).ship,'Ground')
        state=LiveState();state.update(BODY,100,events=('GAME_EVENT_TYPE_ACTOR_DOWNED',))
        lv=state.live_view(101);self.assertEqual((lv.activity,lv.tab,lv.crime),('downed','body',3))
        state.clear('stopped');self.assertIsNone(state.life);self.assertEqual(state.live_view(101).activity,'offline')


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def make(self,values,events=(),now=100.0):
        from sc_copilot.live_displays_qt import LiveDisplaysWindow
        state=LiveState();state.update(values,now,events=events);clock=[now]
        window=LiveDisplaysWindow(state,clock=lambda:clock[0]);window.resize(900,620)
        return window,state,clock

    def paint_all(self,window):
        for i in range(window.tabs.count()):
            window.tabs.setCurrentIndex(i);window.tick()
            image=window.tabs.currentWidget().grab().toImage();self.assertFalse(image.isNull())

    def test_every_activity_paints(self):
        cases=[FLIGHT,{**FLIGHT,'warning_hit':'ANNUNCIATOR_STATE_NOMINAL','qt_state':'off'},{**FLIGHT,'operator_mode':'mining'},
               {**FLIGHT,'operator_mode':'salvage'},{**FLIGHT,'operator_mode':'scanning'},{**FLIGHT,'operator_mode':'refuel'},
               {**FLIGHT,'qt_state':'aligning','qt_spool_pct':50.0,'qt_calibration_pct':20.0,'qt_destination':'Everus Harbor'},
               {**FLIGHT,'qt_state':'aligning','qt_spool_pct':100.0,'qt_calibration_pct':60.0},
               {**FLIGHT,'qt_state':'traveling','qt_eta_s':80.0,'qt_remaining_km':2.5e6,'qt_destination':'Everus Harbor'},
               {**FLIGHT,'qt_state':'cooldown'},{**FLIGHT,'vehicle_type':'ground'},{**FLIGHT,'vehicle_type':'gravlev'},{**FLIGHT,'vehicle_type':'boat'},
               {**BODY,**PERF},{**BODY,'actor_locomotion':'ACTOR_LOCOMOTION_STATE_EVA','crime_stat':0,'armistice_zone':True},
               {'actor_health_current':100.0,'actor_health_max':100.0,'actor_heart_rate_raw':70.0}]
        for values in cases:
            with self.subTest(values=sorted(values)[:3]):
                window,_,_=self.make(values);self.paint_all(window);window.close()
        for events in (('GAME_EVENT_TYPE_ACTOR_DOWNED',),('GAME_EVENT_TYPE_ACTOR_DEAD',)):
            window,_,_=self.make(BODY,events);self.paint_all(window);window.close()

    def test_offline_and_stale(self):
        from sc_copilot.live_displays_qt import LiveDisplaysWindow
        window=LiveDisplaysWindow(LiveState(),clock=lambda:5.0);view=window.tick()
        self.assertEqual(view.activity,'offline');self.paint_all(window)
        window,state,clock=self.make({'crime_stat':0,'actor_heart_rate_raw':60.0});self.paint_all(window)   # On foot but no gauges.
        clock[0]=200.0;self.assertFalse(window.tick().fresh)

    def test_auto_switch_and_manual_pick(self):
        window,state,clock=self.make(FLIGHT);window.tick()
        self.assertEqual(window.tabs.currentIndex(),0)
        clock[0]=101;state.update({**FLIGHT,'qt_state':'traveling','qt_remaining_km':1000.0},101);window.tick()
        self.assertEqual(window.tabs.currentIndex(),1)
        window.tabs.setCurrentIndex(3);clock[0]=101.1;window.tick();self.assertEqual(window.tabs.currentIndex(),3)   # Stays on your pick.
        for at in (102,103,104):   # The Quantum tab stays for the arrival flash, then back to Ship.
            clock[0]=at;state.update({**FLIGHT,'warning_hit':'ANNUNCIATOR_STATE_NOMINAL','qt_state':'idle'},at);window.tick()
        self.assertEqual(window.tabs.currentIndex(),0)
        q=window.views['quantum'];self.assertIsNotNone(q.exit_at);q.grab()
        window.auto.setChecked(False);clock[0]=110;state.update(BODY,110);self.assertEqual(window.tick().scene,'on_foot');self.assertEqual(window.tabs.currentIndex(),0)

    def test_displays_paint_at_any_size_with_controls_docked_or_not(self):
        for values in (FLIGHT,BODY,{**BODY,**PERF},{**FLIGHT,'qt_state':'traveling','qt_remaining_km':9.0,'qt_eta_s':5.0}):
            window,_,_=self.make(values);window.show()
            for size in ((340,300),(700,420),(1900,500),(600,1200)):window.resize(*size);self.app.processEvents();self.paint_all(window);self.assertIs(window.panel.docked,window.tabs.cornerWidget() is window.panel.top)
            self.assertTrue(window.auto.isVisible());window.close()

    def test_struck_shield_face_flashes_and_dials_glide(self):
        window,state,clock=self.make(FLIGHT);window.tick();ship=window.views['ship'];self.assertEqual(ship.struck,{})
        clock[0]=100.02;state.update({**FLIGHT,'shield_left_pct':10.0,'speed_raw':400.0},100.02);window.tick();self.assertEqual(ship.struck,{2:100.02})
        self.assertGreater(ship.shown_faces[2],25);ship.grab();clock[0]=101.5;state.update({**FLIGHT,'shield_left_pct':10.0},101.5);window.tick();self.assertAlmostEqual(ship.shown_faces[2],10,places=0)

    def test_quantum_progress_and_status_history(self):
        window,state,clock=self.make({**FLIGHT,**PERF,'qt_state':'traveling','qt_remaining_km':1000.0})
        window.tick();clock[0]=101;state.update({**FLIGHT,**PERF,'qt_state':'traveling','qt_remaining_km':400.0},101);window.tick()
        self.assertEqual(window.views['quantum'].start_km,1000.0);window.views['quantum'].grab()
        self.assertEqual(len(window.views['status'].history['perf_fps']),2)

    def test_show_hide_and_open(self):
        from sc_copilot.live_displays_qt import open_live_displays
        from PySide6.QtWidgets import QWidget
        parent=QWidget();parent.live_state=LiveState()
        dialog=open_live_displays(parent);self.assertTrue(dialog.timer.isActive())
        self.assertIs(open_live_displays(parent),dialog)
        parent.live_state=LiveState();parent.live_state.update(FLIGHT);self.assertEqual(dialog.tick().activity,'combat')   # Follows a reconnect.
        dialog.hide();self.assertFalse(dialog.timer.isActive());parent.close()

    def test_embedded_panel_shares_fits_with_pop_out(self):
        from sc_copilot.live_displays_qt import LiveDisplaysPanel,embedded_panel,open_live_displays
        from PySide6.QtWidgets import QWidget
        parent=QWidget();parent.live_state=LiveState()
        panel=embedded_panel(parent);self.assertIsInstance(panel,LiveDisplaysPanel);self.assertIsNotNone(panel.pop_out_button)
        parent.live_state.update(FLIGHT);self.assertEqual(panel.tick().activity,'combat')   # Reads the window's current LiveState.
        panel.pop_out_button.click();dialog=parent.live_displays_window;self.assertTrue(dialog.timer.isActive())
        self.assertIs(dialog.views['tools'].fits,panel.views['tools'].fits)   # One saved-fit store for both.
        self.assertFalse(panel.timer.isActive())   # Hidden panel does not repaint.
        dialog.hide();parent.close()


if __name__=='__main__':
    unittest.main()
