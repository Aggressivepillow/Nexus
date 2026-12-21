"""Actions that can't be undone: only explicit words reach them, and they always wait for "confirm action".

IDS is the action list Star Citizen 5.0 offered in the owner's 0.9.6 self-test (190 ids, seated in a Sabre Raven).
"""
import itertools,unittest
from sc_copilot.action_intent import VERBS,instruction,match,model_pick
from sc_copilot.conversation import parts
from sc_copilot.copilot_voice import wake_command
from sc_copilot.game_actions import CONFIRM_MODES,destructive,needs_confirmation
from sc_copilot.official_telemetry import Action

IDS="""emote_agree emote_angry emote_atease emote_attention emote_blah emote_bored emote_bow emote_burp emote_cheer emote_chicken emote_clap emote_come
emote_cry emote_dance emote_disagree emote_failure emote_flex emote_flirt emote_gasp emote_gloat emote_greet emote_laugh emote_launch emote_point
emote_rude emote_salute emote_sit emote_sleep emote_smell emote_taunt emote_threaten emote_wait emote_wave emote_whistle foip_cyclechannel
foip_viewownplayer headtrack_enabled headtrack_recenter_device hmd_recenter hmd_theater_mode_toggle hmd_toggle mobiglas pc_pit_inventory
toggle_flashlight tractor_beam_vehicle_decrease_distance tractor_beam_vehicle_increase_distance v_atc_loading_area_request v_atc_request
v_close_all_doors v_dec_scan_focus_level v_deploy_landing_system v_eject v_emergency_exit v_enter_remote_turret_1 v_enter_remote_turret_2
v_enter_remote_turret_3 v_flight_advanced_hud_off v_flight_advanced_hud_on v_flight_advanced_hud_toggle v_flightready v_ifcs_command_off
v_ifcs_command_on v_ifcs_command_toggle v_ifcs_core_off v_ifcs_core_on v_ifcs_core_toggle v_ifcs_gravity_compensation_off
v_ifcs_gravity_compensation_on v_ifcs_gravity_compensation_toggle v_ifcs_gsafe_off v_ifcs_gsafe_on v_ifcs_proximity_assist_off
v_ifcs_proximity_assist_on v_ifcs_proximity_assist_toggle v_ifcs_reset_gmeter_max v_ifcs_speed_limiter_down v_ifcs_speed_limiter_off
v_ifcs_speed_limiter_on v_ifcs_speed_limiter_toggle v_ifcs_speed_limiter_up v_ifcs_stability_off v_ifcs_stability_on v_ifcs_stability_toggle
v_ifcs_throttle_set_normal v_ifcs_throttle_set_sticky v_ifcs_throttle_swap_mode v_ifcs_toggle_esp v_ifcs_toggle_gforce_safety
v_ifcs_vector_decoupling_off v_ifcs_vector_decoupling_on v_ifcs_vector_decoupling_toggle v_ifcs_wind_compensation_off v_ifcs_wind_compensation_on
v_ifcs_wind_compensation_toggle v_inc_scan_focus_level v_invoke_ping v_jettison_volatile_cargo v_light_amplification_off v_light_amplification_on
v_light_amplification_toggle v_lights v_lights_off v_lights_on v_lock_all_doors v_lock_all_ports v_master_mode_cycle v_master_mode_set_nav
v_master_mode_set_scm v_mining_use_consumable1 v_mining_use_consumable2 v_mining_use_consumable3 v_mining_use_permanent_modifier v_open_all_doors
v_operator_mode_cycle_back v_operator_mode_cycle_forward v_power_set_off v_power_set_on v_power_set_shields_off v_power_set_shields_on
v_power_set_thrusters_off v_power_set_thrusters_on v_power_set_weapons_off v_power_set_weapons_on v_power_toggle v_power_toggle_shields
v_power_toggle_thrusters v_power_toggle_weapons v_retract_landing_system v_salvage_cycle_modifiers_focused v_salvage_cycle_modifiers_left
v_salvage_cycle_modifiers_right v_salvage_cycle_modifiers_structural v_salvage_decrease_beam_spacing v_salvage_focus_all_heads
v_salvage_focus_disintegrate v_salvage_focus_fracture v_salvage_focus_left v_salvage_focus_right v_salvage_increase_beam_spacing
v_salvage_reset_gimbal v_salvage_toggle_beam_spacing_axis v_salvage_toggle_gimbal_mode v_scanning_trigger_scan v_self_destruct v_set_flight_mode
v_set_guns_mode v_set_mining_mode v_set_quantum_mode v_set_refuel_mode v_set_salvage_mode v_set_scan_mode v_starmap v_target_hail
v_toggle_all_doorlocks v_toggle_all_doors v_toggle_all_portlocks v_toggle_docking_request v_toggle_landing_system v_toggle_mining_laser_type
v_toggle_qdrive_engagement v_transform_cycle v_transform_deploy v_transform_retract v_unlock_all_doors v_unlock_all_ports v_vtol_off v_vtol_on
v_vtol_toggle v_weapon_gimbals_state_set_locked v_weapon_gimbals_state_set_unlocked v_weapon_gimbals_state_toggle
v_weapon_pip_combination_type_set_combined_weapon_group v_weapon_pip_combination_type_set_single v_weapon_pip_combination_type_toggle
v_weapon_pip_fade_off v_weapon_pip_fade_on v_weapon_pip_fade_toggle v_weapon_pip_prec_line_off v_weapon_pip_prec_line_on v_weapon_pip_prec_line_toggle
v_weapon_pip_set_lag v_weapon_pip_set_lead v_weapon_pip_toggle_lead_lag v_weapon_staggered_fire_off v_weapon_staggered_fire_on
v_weapon_staggered_fire_toggle v_weapon_ui_scale_off v_weapon_ui_scale_on v_weapon_ui_scale_toggle visor_wipe""".split()
CATALOG=tuple(Action(n,'spaceship_general',False) for n in IDS)
DANGER={'v_eject','v_emergency_exit','v_jettison_volatile_cargo','v_self_destruct'}


def picked(text):
    result=match(text,CATALOG)
    return result[1].name if result and result[0]=='propose' else result


class DestructiveTests(unittest.TestCase):
    def test_the_list(self):
        self.assertEqual(len(IDS),190);self.assertEqual({n for n in IDS if destructive(n)},DANGER)
        self.assertFalse(destructive('v_unlock_all_doors'));self.assertTrue(destructive(None))

    def test_always_confirmed(self):
        for name,mode,origin in itertools.product(DANGER,CONFIRM_MODES,('typed','voice','button','model')):
            self.assertTrue(needs_confirmation(name,mode,origin),(name,mode,origin))
        self.assertFalse(needs_confirmation('v_lights'));self.assertFalse(needs_confirmation('v_lights','never'))

    def test_explicit_words_propose_them(self):
        for text,name in {'eject':'v_eject','Nexus, eject now!':'v_eject','please eject me':'v_eject','activate eject':'v_eject',
                          'emergency exit':'v_emergency_exit','jettison the volatile cargo':'v_jettison_volatile_cargo','jettison my cargo':'v_jettison_volatile_cargo',
                          'self destruct':'v_self_destruct','start the self-destruct sequence':'v_self_destruct','initiate self destruct':'v_self_destruct'}.items():
            self.assertEqual(picked(text),name,text);self.assertIsNotNone(instruction(text),text)
        self.assertEqual(wake_command('eject',(),catalog=CATALOG),'instruction');self.assertIsNone(wake_command('eject',('uncertain',),catalog=CATALOG))

    def test_negated_or_cancelling_words_never_do(self):
        for name in ('eject','the eject','emergency exit','the emergency exit','jettison','jettison cargo','self destruct','the self destruct sequence'):
            for lead in ('stop','cancel','abort','disable','deactivate','turn off','switch off','disengage',"don't","do not",'never','no','not','lock','close','undo','stop the','please don\'t'):
                self.assertIn(match(f'{lead} {name}',CATALOG),(None,('none',None)),f'{lead} {name}')

    def test_word_overlap_never_does(self):
        objects=sorted({t for n in DANGER for t in n.split('_')}|{'cargo','the cargo','my cargo','cargo bay','cargo doors','exit','the exit','emergency','volatile','self','destruct','ejection seat'})
        for verb,thing in itertools.product(VERBS,objects):
            name=picked(f'{verb} {thing}')
            if isinstance(name,str) and name in DANGER:self.assertRegex(f'{verb} {thing}',r'^(?:activate|start|engage) (?:eject|jettison)$')
        for text in ('open the cargo','lock cargo','eject the cargo','should I eject','did he eject?','how do I self destruct','eject the disc','emergency'):
            self.assertIn(match(text,CATALOG),(None,('none',None)),text)
        self.assertEqual(parts('turn on the lights and open the cargo'),['turn on the lights','open the cargo'])

    def test_verb_has_to_suit_the_action(self):
        for text in ('lock target','open fire','lock the engines','close the shields','stop mining mode','turn off guns','stop scanning','stop flight ready','disable refuel'):
            self.assertIn(match(text,CATALOG),(None,('none',None)),text)
        for text,name in {'turn off the lights':'v_lights_off','open the doors':'v_open_all_doors','lock the doors':'v_lock_all_doors','retract the landing gear':'v_retract_landing_system',
                          'open the map':'v_starmap','close mobiglas':'mobiglas','turn off the shields':'v_power_set_shields_off','deploy landing gear':'v_deploy_landing_system',
                          'turn off vtol':'v_vtol_off','scan':'v_invoke_ping','unlock the ports':'v_unlock_all_ports','engage quantum drive':'v_toggle_qdrive_engagement'}.items():self.assertEqual(picked(text),name,text)

    def test_model_is_never_offered_them(self):
        seen=[]
        class Provider:
            performance=(4096,);temperature=0
            def chat(self,messages):seen.append(messages[1]['content']);return '{"action": "v_eject"}'
        self.assertIsNone(model_pick(Provider(),'open the cargo',CATALOG));self.assertEqual(len(seen),1)
        for name in DANGER:self.assertNotIn(name,seen[0])


if __name__=='__main__':unittest.main()
