"""Readings the game leaves out because they are "no" or zero (play-test 2026-12-22). Frames in the game's own message
format, sent and received as bytes, so what is left out really is left out. Synthetic values; not flown."""
import importlib.util
import unittest

BLOCKS=('speed_raw','heading_raw','hydrogen_fuel_pct','boost_critical','boost_reserves_raw','quantum_spooled','environment_breathable','actor_gravity_raw','actor_oxygen_current')


@unittest.skipUnless(importlib.util.find_spec('google.protobuf'),'protobuf not installed')
class MissingReadingTests(unittest.TestCase):
    def read(self,fill):
        from sc_copilot.official_telemetry import response_class
        from sc_copilot.live_telemetry import project
        cls=response_class();msg=cls();fill(msg)
        return project(cls.FromString(msg.SerializeToString()))

    def ship(self,fill=lambda v:None,kind=1):
        def go(msg):v=msg.vehicle.state;v.class_name='AEGS_Sabre_Raven';v.type=kind;fill(v)
        return self.read(go)

    def test_a_block_that_did_not_arrive_stays_unknown(self):
        empty=self.read(lambda m:None);self.assertEqual(empty,{})
        values=self.ship()
        for key in BLOCKS:self.assertNotIn(key,values)
        self.assertIs(values['vehicle_lights_enabled'],False)                    # the ship itself is the block
        for key in ('door_open_state','door_lock_state','qt_state','qt_spool_pct','quantum_fuel_pct','hull_pct'):self.assertNotIn(key,values)
        self.assertNotIn('boost_engaged',self.ship(lambda v:setattr(v.flight.instruments,'speed',5)))   # dials without a boost block

    def test_standing_still_with_everything_empty(self):
        def fill(v):v.flight.instruments.boost.SetInParent();v.flight.instruments.quantum_fuel=0;v.health=0;v.master_mode.mode=2
        values=self.ship(fill)
        self.assertEqual({k:values[k] for k in ('speed_raw','heading_raw','vertical_speed_indicator_raw','hydrogen_fuel_pct','quantum_fuel_pct','hull_pct','boost_reserves_raw')},
                         dict.fromkeys(('speed_raw','heading_raw','vertical_speed_indicator_raw','hydrogen_fuel_pct','quantum_fuel_pct','hull_pct','boost_reserves_raw'),0))
        for key in ('boost_engaged','boost_critical','quantum_spooled'):self.assertIs(values[key],False)
        self.assertNotIn('altitude_raw',values);self.assertNotIn('radar_altitude_raw',values)   # no planet near, so no height
        self.assertNotIn('landing_gear',values)

    def test_empty_hydrogen_tank_is_called_out_but_not_for_a_vehicle_without_one(self):
        from sc_copilot.fuel_advisor import Tracker
        values=self.ship(lambda v:setattr(v.flight.instruments,'speed',5));t=Tracker()
        t.update(values,100);t.update(values,101.5);self.assertIn('0% (critical)',t.drain(values,101.5,101.5)[0])
        for kind in (2,3,4):self.assertNotIn('hydrogen_fuel_pct',self.ship(lambda v:setattr(v.flight.instruments,'speed',5),kind))
        self.assertEqual(self.ship(lambda v:setattr(v.flight.instruments,'hydrogen_fuel',.5),2)['hydrogen_fuel_pct'],50)

    def test_doors_and_quantum_drive(self):
        def fill(v):v.doors.open_state=2;v.doors.lock_state=1;v.quantum_travel.state=3
        values=self.ship(fill)
        self.assertEqual((values['door_open_state'],values['door_lock_state']),('DOOR_OPEN_STATE_CLOSED','DOOR_LOCK_STATE_UNLOCKED'))
        self.assertEqual((values['qt_state'],values['qt_spool_pct'],values['qt_calibration_pct']),('aligning',0,0))
        self.assertNotIn('qt_eta_s',values)                                       # only sent while traveling
        values=self.ship(lambda v:(v.doors.SetInParent(),v.quantum_travel.SetInParent()))
        for key in ('door_open_state','door_lock_state','qt_state'):self.assertNotIn(key,values)   # "unspecified" is not closed or off

    def test_gear_down_tip_needs_a_jump_not_a_finished_mode_switch(self):
        from sc_copilot.anticipation import Anticipator
        def fill(state,spool=0):
            def go(v):v.flight.state.gear=3;v.master_mode.mode=2;v.master_mode.spooled=True;v.quantum_travel.state=state;v.quantum_travel.spool_ratio=spool
            return go
        for state,spool in ((1,0),(2,0),(2,1),(5,.5)):                            # off, idle, idle but spooled, cooling down
            values=self.ship(fill(state,spool));self.assertIs(values['quantum_spooled'],True);self.assertIs(values['landed'],False)
            self.assertEqual(Anticipator().update(values,100),[],(state,spool))
        self.assertEqual([t.kind for t in Anticipator().update(self.ship(fill(3,.2)),100)],['gear'])

    def test_bad_air_reaches_the_warning_and_the_body_display(self):
        from sc_copilot.live_displays import conditions
        from sc_copilot.survival_advisor import Tracker,WARNING
        def fill(m):
            m.actor.environment.external_temperature=-120
            m.actor.vitals.oxygen.max=100;m.actor.vitals.oxygen.current=80;m.actor.vitals.heart_rate=75
        values=self.read(fill);self.assertIs(values['environment_breathable'],False)
        self.assertEqual((values['actor_gravity_raw'],values['actor_pressure_raw'],values['environment_radiation_raw'],values['actor_intoxication_level']),(0,0,0,0))
        t=Tracker();t.update(values,100);t.update(values,101.5);self.assertEqual(t.drain(values,101.5,101.5),(WARNING,))
        self.assertEqual([c.label for c in conditions(values)],['Unbreathable air'])
        self.assertNotIn('environment_breathable',self.read(lambda m:setattr(m.actor.vitals,'heart_rate',75)))

    def test_no_oxygen_left_is_zero_but_an_empty_gauge_is_no_reading(self):
        from sc_copilot.live_displays import conditions
        def fill(m):m.actor.vitals.oxygen.max=100;m.actor.vitals.body_temperature.SetInParent()
        values=self.read(fill);self.assertEqual(values['actor_oxygen_current'],0)
        self.assertEqual([(c.label,c.severity) for c in conditions(values)],[('Oxygen','critical')])   # and no "too cold" at 0 degrees
        self.assertNotIn('actor_body_temperature_current',values)

    def test_a_wallet_of_zero_is_not_yet_known(self):
        self.assertNotIn('actor_uec_balance',self.read(lambda m:setattr(m.actor.state,'locomotion',1)))

    def test_weapons_that_are_not_ready(self):
        from sc_copilot.ship_state import answer
        def fill(m):m.vehicle.state.class_name='AEGS_Gladius';m.vehicle.state.power.weapons=True;m.weapons.weapons.add(name='Badger');m.weapons.weapons.add(name='Panther')
        values=self.read(fill)
        self.assertEqual((values['weapon_entries_reported'],values['weapon_ready_reported'],values['weapon_preset_index']),(2,0,0))
        self.assertIn('none of them are ready',answer('are my weapons ready?',values,True))


if __name__=='__main__':unittest.main()
