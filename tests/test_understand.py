"""New wordings and follow-ups (sc_copilot/understand.py). The model's replies are made up here: no model is asked."""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from test_answer_check import Base
from sc_copilot import understand as u
from sc_copilot.action_intent import instruction
from sc_copilot.copilot_voice import route, topic
from sc_copilot.prompt_boundary import untrusted

FRESH = 'Everus Harbor is closest.'


class Model:
    """Stands in for the Ollama provider and keeps what it was asked."""
    performance = (4096, 300, '30m'); temperature = .7

    def __init__(self, reply): self.reply = reply; self.asked = []; self.used = None

    def chat(self, messages, *args, **kwargs):
        self.asked.append(messages); Model.seen = self
        if isinstance(self.reply, Exception): raise self.reply
        return self.reply if isinstance(self.reply, str) else json.dumps(self.reply)


def use(name, **details): return {'use': name, 'details': details}


SAMPLE = {'place': 'Hurston', 'ship': 'Gladius', 'other': 'Arrow', 'item': 'Test Core', 'scu': '96', 'hours': '2', 'size': '1'}


def every_pick():
    """Each entry of USES with every allowed value, with and without its optional details."""
    for name, (_, kinds, needed) in u.USES.items():
        lists = [k for k, v in kinds.items() if isinstance(v, tuple)] or [None]
        for listed in lists:
            for value in kinds[listed] if listed else (None,):
                for full in (False, True):
                    details = {k: v if isinstance(v, str) and k != listed else None for k, v in SAMPLE.items() if k in kinds and (full or k in needed)}
                    for k in needed:
                        if isinstance(kinds[k], tuple) and k != listed: details[k] = kinds[k][0]
                    if listed: details[listed] = value
                    yield name, details


class WordingTests(Base):
    def test_every_wording_reaches_an_answer_without_the_model(self):
        for name, details in every_pick():
            question = u.wording(name, details)
            with self.subTest(question=question):
                routed = route(question)
                reached = routed is not None and routed[0] != 'ask' or topic(question) is not None or u.settled(self.kb, question, {}) or name in ('ship_part', 'compare')
                self.assertTrue(reached)

    def test_wordings_reach_the_helper_they_are_meant_for(self):
        kinds = {'refuel': 'refuel', 'trade_run': 'trade', 'earn': 'work', 'plan': 'work', 'contracts': 'contracts', 'fight': 'fight', 'escape': 'fight', 'hide': 'signature',
                 'gun': 'gun', 'claim': 'claim', 'earned': 'night', 'events': 'events', 'price': 'ask', 'buy': 'ask', 'sell': 'ask'}
        for name, details in every_pick():
            if name in kinds:
                with self.subTest(name=name, details=details): self.assertEqual(route(u.wording(name, details))[0], kinds[name])

    def test_no_wording_is_an_action_or_saves_anything(self):
        for name, details in every_pick():
            question = u.wording(name, details)
            with self.subTest(question=question):
                self.assertIsNone(instruction(question)); self.assertTrue(u.answers(question))
                self.assertNotEqual((route(question) or ('',))[0], 'deal')
        for text in ('lower the landing gear', 'eject', 'power off'): self.assertFalse(u.answers(text), text)


class ListeningTests(Base):
    """What may reach the model from an open microphone, and what a gauge question no longer swallows."""
    def test_talk_in_the_room_never_reaches_the_model(self):
        for text in ('did you feed the dog, what time is it', 'I like pizza', 'my car needs gas', 'who can come to dinner tonight?', 'that movie was great, how did you like it?', 'the hull is fine', '/ship Gladius', 'x' * 500):
            with self.subTest(text=text): self.assertFalse(u.maybe(self.kb, text))

    def test_a_request_about_flying_may(self):
        for text in ("I'm almost out of gas, anywhere to top up by Lorville?", 'my hull is chewed up, who can patch my ship up', 'I have 96 scu free, what should I fill it with?',
                     'some guy in a Gladius keeps jumping me, how do I deal with him', 'got any bounty work in Pyro?', 'I need a bed, anywhere near Lorville'):
            with self.subTest(text=text): self.assertTrue(u.maybe(self.kb, text))

    def test_asking_for_help_is_not_asking_for_the_gauge(self):
        for text in ("I'm almost out of gas, anywhere to top up by Lorville?", 'my hull is chewed up, who can patch my ship up', 'how did my wallet do tonight'):
            with self.subTest(text=text): self.assertIsNone(topic(text))
        for text, name in (('how is my fuel', 'fuel'), ('am I low on gas', 'fuel'), ("what's my hull at", 'hull'), ('how much money do I have', 'money'), ('where am i', 'location')):
            with self.subTest(text=text): self.assertEqual(topic(text), name)

    def test_every_wording_passes_the_listening_filter(self):
        from sc_copilot.answer_check import heard
        for name, details in every_pick():
            question = u.wording(name, details)
            with self.subTest(question=question): self.assertTrue(heard(question))


class CheckedTests(Base):
    def got(self, reply, text, previous='', answer=''): return u.checked(self.kb, reply if isinstance(reply, str) else json.dumps(reply), text, previous, answer)

    def test_picks_become_fixed_questions(self):
        for reply, text, want in (
                (use('refuel', place='Hurston'), 'nearly dry, anywhere to top up by Hurston?', 'where can I refuel near Hurston'),
                (use('service', what='repair'), 'who can patch me up', 'where can I repair my ship'),
                (use('trade_run', scu=96), 'I have 96 scu free, what goes in it', 'best trade run with 96 scu'),
                (use('plan', hours=2), 'I only have two hours tonight', 'plan my next 2 hours'),
                (use('escape', ship='Cutlass'), 'a cutty is all over me', 'how do I escape a cutlass black'),
                (use('escape', ship='Cutty'), 'a Cutty is all over me', 'how do I escape a cutlass black'),
                (use('buy', item='guns'), 'I need new guns, who sells them', 'where can I buy guns'),
                (use('my_ship', about='crimestat'), 'do the cops want me', 'what is my crimestat'),
                ({'use': 'fuel'}, 'how am I doing on juice', 'how is my fuel')):
            with self.subTest(text=text): self.assertEqual((self.got(reply, text) or '').casefold(), want.casefold())

    def test_nothing_the_player_did_not_say_gets_through(self):
        for reply, text in (
                (use('refuel', place='Lorville'), 'I need gas near Levski'), (use('escape', ship='Gladius'), 'someone is all over me'),
                (use('plan', hours=96), 'I have 96 scu, what now'), (use('price', item='Test Core'), 'what does that armor cost'),
                (use('compare', ship='Gladius', other='Arrow'), 'is the Gladius better than the rest'), (use('ship_part', part='shield', size=3), 'best size 2 shield for me')):
            with self.subTest(text=text): self.assertIsNone(self.got(reply, text))

    def test_details_nobody_said_are_left_out_when_they_can_be(self):
        for reply, text, want in (
                (use('refuel', place='Lorville'), 'I need gas', 'where can I refuel'), (use('service', what='clinic', place='nearest'), 'I need a doc', 'where is the nearest clinic'),
                (use('ship_part', part='shield', size=1), 'best shield for me', 'what is the best shield'), (use('plan', hours=8), 'map out my night', 'plan my evening'), (use('plan', hours=1), 'what do I do for the next hour', 'plan my next 1 hours'),
                (use('contracts', kind='racing', system='Stanton'), 'any races on', 'what racing contracts are there')):
            with self.subTest(text=text): self.assertEqual(self.got(reply, text), want)

    def test_a_family_of_ships_is_compared_by_its_plain_model(self):
        names = ['F7C-M Super Hornet Mk II', 'F7C Hornet Mk I', 'F7C Hornet Mk II', 'F7A Hornet Mk II', 'F7 Hornet Mk Wikelo', 'Avenger Titan', 'Avenger Titan Renegade', 'Nomad']
        for said, want in (('hornet', 'F7C Hornet Mk II'), ('titan', 'Avenger Titan'), ('Nomad', 'Nomad'), ('nothing', 'nothing')):
            with self.subTest(said=said): self.assertEqual(u.base_ship(names, said), want)

    def test_a_note_does_not_hide_a_chase_or_a_search_for_work(self):
        for text in ('got a Mantis trying to pull me out of quantum, how do I lose him', 'I want to salvage for somebody, is there work like that', 'how long does it take to get a new Constellation after it dies'):
            with self.subTest(text=text): self.assertFalse(u.certain(text))
        for text in ('how do I quantum travel', 'how do I salvage', 'how long is the Carrack', "what's the best ship for salvage", 'which ship is best for mining', 'fastest ship'):
            with self.subTest(text=text): self.assertTrue(u.certain(text))

    def test_bad_model_output_changes_nothing(self):
        for reply in ('', 'refuel', '{', '[]', '{"use":"eject"}', '{"use":["refuel"]}', '{"use":"service","details":"repair"}', '{"use":"service","details":{"what":"bribe"}}',
                      '{"use":"price","details":{"item":"/reset"}}', '{"use":"answer","question":"lower the landing gear"}', '{"use":null}', '{"a":' * 500, 'x' * 5000):
            with self.subTest(reply=reply[:40]): self.assertIsNone(self.got(reply, 'can you sort me out with something'))

    def test_a_rewritten_question_is_never_an_action_or_a_saved_deal(self):
        for full in ('lower the landing gear', 'I sold 96 SCU of Agricium for 250k'):
            with self.subTest(full=full): self.assertIsNone(self.got({'use': 'answer', 'question': full}, 'do that one again', full, ''))

    def test_a_leaning_question_may_take_the_name_from_the_last_one(self):
        last = 'where can I refuel near Hurston'
        self.assertEqual(self.got(use('service', what='clinic', place='Hurston'), 'is there a hospital there too?', last, FRESH), 'where is the nearest clinic to Hurston')
        self.assertEqual(self.got(use('service', what='clinic', place='Hurston'), 'where is a hospital', last, FRESH), 'where is the nearest clinic')   # not leaning: near the ship
        full = {'use': 'answer', 'question': 'is the Gladius good in a fight?'}
        self.assertEqual(self.got(full, 'is it good in a fight?', 'how fast is the Gladius', ''), 'is the Gladius good in a fight?')
        self.assertIsNone(self.got({'use': 'answer', 'question': 'is the Idris good in a fight?'}, 'is it good in a fight?', 'how fast is the Gladius', ''))


class WarmTests(unittest.TestCase):
    def test_reads_the_fixed_part_ahead_with_the_context_of_the_answers(self):
        class Asker(Model):
            def configured(self, profile): return self
            def chat(self, messages): Asker.used = self.performance; return super().chat(messages)
        model = Asker('x'); own = {'ai_gpu': 'dedicated'}
        with patch('sc_copilot.intelligence.ai_own_gpu', return_value=True), patch('sc_copilot.core.available_memory_bytes', return_value=32 * 1024**3):
            u.warm(model, own)
            self.assertEqual(model.asked[0][0], u.messages('where can I park', 'a', 'b')[0])      # the part Ollama can reuse
            self.assertEqual(Asker.used[:2], (4096, 1))
            u.warm(model, {'performance': 'offline'}); u.warm(model, {'workload': 'gameplay'}); self.assertEqual(len(model.asked), 1)


class FollowUpTests(Base):
    def test_swaps_the_ship_place_or_size(self):
        for last, text, want in (
                ('how much cargo does the Avenger Titan hold', 'and what about the Nomad?', 'how much cargo does the Nomad hold'),
                ('how fast is the Gladius', 'how about the arrow', 'how fast is the arrow'),
                ('where can I refuel near Lorville', 'and near Everus Harbor?', 'where can I refuel near Everus Harbor'),
                ('where can I refuel', 'what about near Lorville', 'where can I refuel near Lorville'),
                ('what is the best size 1 shield', 'and size 2?', 'what is the best size 2 shield')):
            with self.subTest(text=text): self.assertEqual((u.follow_up(self.kb, text, last) or '').casefold(), want.casefold())

    def test_price_and_shop_of_the_ship_just_asked_about(self):
        last = 'how much cargo does the Nomad hold'
        self.assertEqual(u.follow_up(self.kb, 'and how much is it?', last), 'how much is a Nomad'); self.assertEqual(u.follow_up(self.kb, 'where can I buy one', last), 'where can I buy a Nomad')
        self.assertIsNone(u.follow_up(self.kb, 'how much is it', 'what is the best rifle'))

    def test_one_is_the_thing_just_recommended(self):
        gun = 'By damage per second, the P4-AR Rifle: 24 per shot.'; part = 'Best size 1 cooler for the Gladius, which has 2: Glacier (38 coolant segments, grade A military). Next: Bracer (30 coolant segments).'
        for text, before, reply, want in (('where do I buy one', 'what is the best rifle', gun, 'where can I buy a P4-AR Rifle'), ('how much is it', 'what is the best rifle', gun, 'how much is a P4-AR Rifle'),
                ('where can I get one', 'best cooler for my Gladius', part, 'where can I buy a Glacier'),
                ('where do I buy one', 'best shield', 'Best size 1 shield: AllStop (3,168 HP). Best size 2 shield: CoverAll (10,560 HP).', None),      # one per size: which one is open
                ('where do I buy one', 'what is the best rifle', '', None), ('where do I buy one', 'what is the best FPS weapon', gun, None), ('where do I buy one', 'how is my fuel', gun, None)):
            with self.subTest(text=text, before=before): self.assertEqual(u.follow_up(self.kb, text, before, reply), want)

    def test_the_next_trade_good(self):
        self.assertEqual(u.follow_up(self.kb, 'and Agricium', 'where can I sell gold'), 'where can I sell Agricium'); self.assertEqual(u.follow_up(self.kb, 'what about gold?', 'where can I sell Laranite?'), 'where can I sell gold?')
        self.assertIsNone(u.follow_up(self.kb, 'and gold', 'how is my fuel'))

    def test_leaves_everything_else_alone(self):
        for last, text in (('', 'what about the Nomad'), ('who are the Vanduul', 'what about the Nomad'), ('how fast is the Gladius', 'what about lunch'),
                           ('how fast is the Gladius', 'and near Lorville'), ('how fast is the Gladius', 'thanks'), ('Gladius or Arrow', 'and the Nomad?'),
                           ('how fast is the Gladius', '/ship Nomad'), ('how fast is the Gladius', 'and ' + 'x' * 300)):
            with self.subTest(text=text): self.assertIsNone(u.follow_up(self.kb, text, last))

    def test_a_question_is_remembered_for_two_minutes(self):
        talk = u.Talk(); self.assertEqual(talk.last(), ('', ''))
        talk.asked('how fast is the Gladius', now=100); talk.answered('1193 m/s.'); talk.answered('a later line')
        self.assertEqual(talk.last(now=219), ('how fast is the Gladius', '1193 m/s.'))
        self.assertEqual(talk.last(now=221), ('', '')); self.assertEqual(talk.last(now=99), ('', ''))
        talk.forget(); self.assertEqual(talk.last(now=101), ('', ''))
        talk.answered('no question before it'); self.assertEqual(talk.reply, '')


class ResolveTests(Base):
    PROFILE = {'performance': 'light'}

    def found(self, model, text, profile=None, **extra): return u.resolve(model, self.kb, text, profile or self.PROFILE, **{'available': 16 * 1024**3, **extra})

    def test_says_who_answers(self):
        self.assertEqual(self.found(Model(use('refuel')), 'my tank is nearly dry'), ('where can I refuel', True))
        self.assertEqual(self.found(Model(use('my_ship', about='money')), 'how rich am I'), ('what is my balance', True))
        question, helper = self.found(Model(use('buy', item='Test Core')), 'which store carries the Test Core'); self.assertFalse(helper); self.assertIn('Test Core', question)

    def test_the_model_is_not_asked_when_the_answer_is_already_clear(self):
        for text in ('how fast is the Gladius', 'who are the Vanduul', 'why do ships overheat', 'what is Pyro', '/ship Gladius', 'what is a good starter ship for cargo'):
            model = Model(use('refuel'))
            with self.subTest(text=text): self.assertIsNone(self.found(model, text)); self.assertEqual(model.asked, [])

    def test_the_limits_of_the_ordinary_answer_hold(self):
        for profile, free in (({'performance': 'offline'}, 16), ({'performance': 'light', 'workload': 'gameplay'}, 16), ({'performance': 'light', 'adaptive': 'on'}, 0)):
            model = Model(use('refuel'))
            with self.subTest(profile=profile): self.assertIsNone(self.found(model, 'my tank is nearly dry', profile, available=free * 1024**3)); self.assertEqual(model.asked, [])

    def test_only_the_allowed_lookups_are_offered_and_accepted(self):
        model = Model(use('refuel')); self.assertIsNone(self.found(model, 'my tank is nearly dry', only={'price', 'my_ship'}))
        offered = model.asked[0][0]['content']; self.assertIn('- price:', offered); self.assertNotIn('- refuel:', offered); self.assertNotIn('- escape:', offered)
        self.assertEqual(self.found(Model(use('refuel')), 'my tank is nearly dry', only={'refuel'}), ('where can I refuel', True))

    def test_a_failing_model_changes_nothing(self):
        for error in (OSError('down'), ValueError('bad'), KeyError('message')): self.assertIsNone(self.found(Model(error), 'my tank is nearly dry'))

    def test_what_the_model_is_asked(self):
        model = Model(use('refuel')); u.pick(model, self.kb, 'my tank is nearly dry', 'how fast is the Gladius', '1193 m/s')
        used = Model.seen; system, user = used.asked[0]
        self.assertEqual(used.performance, (4096, u.PREDICT, '30m')); self.assertEqual(used.temperature, 0); self.assertEqual(model.performance, (4096, 300, '30m'))
        self.assertEqual(system, u.messages('another')[0])   # never changes, so Ollama keeps it read in
        self.assertEqual(user['content'], untrusted({'previous question': 'how fast is the Gladius', 'its answer': '1193 m/s', 'request': 'my tank is nearly dry'}))
        self.assertLess(len(system['content']) + 1200, 4096 * 3)
        small = Model(use('refuel')); small.performance = (2048, 100, '1m'); self.assertIsNone(u.pick(small, self.kb, 'my tank is nearly dry')); self.assertEqual(small.asked, [])


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class WindowTests(unittest.TestCase):
    """The window with a made-up model: typed and spoken, no microphone, speaker or game."""
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from sc_copilot.core import Knowledge
        from test_answer_check import DATA
        self.app = QApplication.instance() or QApplication([])
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); folder = Path(self.tmp.name)
        source = folder / 'records.json'; source.write_text(json.dumps(DATA))
        data = patch.object(desktop, 'DATA', folder); data.start(); self.addCleanup(data.stop)
        self.w = w = desktop.Window(); w.kb.ingest(source); self.addCleanup(self.done)
        w.copilot_saved = [False] * 4; w.copilot_enabling = True; w.tray_wake.setChecked(True); w.followup_voice.setChecked(True); w.copilot_enabling = False
        w.background_wake_deadline = w.conversation_deadline = time.monotonic() + 600
        self.reply = {}; self.prompts = []; test = self
        def chat(provider, messages, *args, **kwargs): test.prompts.append(messages); return json.dumps(test.reply) if 'pick which of' in messages[0]['content'] else 'A plain answer.'
        model = patch.multiple('sc_copilot.core.Ollama', chat=chat, _chat=chat); model.start(); self.addCleanup(model.stop)
        memory = patch('sc_copilot.core.available_memory_bytes', return_value=16 * 1024**3); memory.start(); self.addCleanup(memory.stop)
        speak = patch.object(w, 'speak'); self.speak = speak.start(); self.addCleanup(speak.stop)
        sent = patch('sc_copilot.official_telemetry.trigger'); self.sent = sent.start(); self.addCleanup(sent.stop)

    def done(self): self.w.copilot_saved = None; self.w.close(); self.app.processEvents()

    def settle(self):
        until = time.monotonic() + 10
        while self.w.worker is not None and time.monotonic() < until: self.app.processEvents(); time.sleep(.005)
        self.app.processEvents(); self.assertIsNone(self.w.worker)

    def typed(self, text): self.w.question.setText(text); self.w.ask(); self.settle(); return self.w.output.toPlainText()

    def picks(self): return sum('pick which of' in p[0]['content'] for p in self.prompts)

    def test_a_new_wording_gets_the_fixed_answer(self):
        self.reply = use('refuel', place='Hurston'); shown = self.typed("I'm nearly dry, anywhere to top up by Hurston?")
        self.assertIn('Understood as: where can I refuel near Hurston', shown); self.assertIn('Everus Harbor', shown); self.assertEqual(len(self.prompts), 1)
        self.sent.assert_not_called()

    def test_a_spoken_new_wording_is_answered_out_loud(self):
        self.reply = use('refuel', place='Hurston'); self.w.submit_background_voice('where might I top up by Hurston', origin='wake'); self.settle()
        self.assertIn('Understood as: where can I refuel near Hurston', self.w.output.toPlainText()); self.assertIn('Everus Harbor', self.speak.call_args[0][0]); self.sent.assert_not_called()

    def test_a_follow_up_needs_no_model_to_be_understood(self):
        self.typed('where can I refuel near Lorville'); shown = self.typed('and what about near Hurston?')
        self.assertIn('Follow-up understood as: where can I refuel near Hurston', shown); self.assertEqual(self.prompts, [])

    def heard_in_the_room(self, text, warnings=()):
        """What the open microphone does with a sentence, up to the end of any model call."""
        w = self.w; w.transcription_generation = w.transcript_gate.generation; w.background_capture = True; w.background_origin = 'wake'; w.open_heard = True
        w.transcript(json.dumps({'text': text, 'warnings': list(warnings)})); pending = w.background_pending; w.release_voice_worker(); self.settle(); self.settle(); return pending

    def test_a_request_heard_in_the_room_is_answered(self):
        self.reply = use('refuel', place='Hurston'); pending = self.heard_in_the_room("I'm almost out of gas, anywhere to top up by Hurston?")
        self.assertEqual(pending[1], 'unsure'); self.assertIn('Understood as: where can I refuel near Hurston', self.w.output.toPlainText())
        self.assertIn('Everus Harbor', self.speak.call_args[0][0]); self.sent.assert_not_called()

    def test_talk_the_model_does_not_take_for_a_question_gets_no_answer(self):
        for self.reply in ({'use': 'answer'}, {'use': 'eject'}, 'hello'):
            self.heard_in_the_room('the cargo came in late, what can you do'); self.speak.assert_not_called()
        self.assertEqual(self.picks(), 3); self.assertIn('did not sound like a question', self.w.voice_note[0]); self.assertNotIn('Heard:', self.w.output.toPlainText()); self.sent.assert_not_called()

    def test_talk_for_somebody_else_is_ignored(self):
        for text in ('what do you want for dinner?', 'that contract at work is killing me', 'are you in the Gladius or the Arrow?'):
            with self.subTest(text=text): self.assertIsNone(self.heard_in_the_room(text)); self.assertIn('meant for somebody else', self.w.voice_note[0])
        self.speak.assert_not_called(); self.assertEqual(self.prompts, [])
        self.assertIsNotNone(self.heard_in_the_room('Nexus, what do you want for dinner?')); self.assertIsNotNone(self.heard_in_the_room('I just finished the bounty contract for 25k'))
        self.assertEqual(self.typed('what do you want for dinner?').count('A plain answer.'), 2)

    def test_a_recommendation_is_followed_to_the_shop(self):
        self.typed('what is the best rifle'); self.assertIn('Follow-up understood as: where can I buy a Test Rifle', self.typed('where do I buy one')); self.assertEqual(self.prompts, [])

    def test_a_misheard_name_is_put_right_and_shown(self):
        self.heard_in_the_room('where can I refuel near lore vill'); shown = self.w.output.toPlainText()
        self.assertIn('as: where can I refuel near Lorville', shown); self.assertIn('Everus Harbor', self.speak.call_args[0][0]); self.assertEqual(self.prompts, [])

    def test_the_model_does_not_hear_the_rest(self):
        self.reply = use('refuel'); self.heard_in_the_room('I like pizza'); self.heard_in_the_room("I'm almost out of gas, anywhere to top up?", ['low confidence'])
        self.w.understand.setChecked(False); self.heard_in_the_room("I'm almost out of gas, anywhere to top up?"); self.assertEqual(self.prompts, [])

    def test_switched_off_it_asks_the_model_once(self):
        self.w.understand.setChecked(False); self.reply = use('refuel'); shown = self.typed('my tank is nearly dry')
        self.assertNotIn('Understood as', shown); self.assertEqual(self.picks(), 0)
        from sc_copilot.settings import DEFAULTS, load
        self.assertTrue(DEFAULTS['understand']); self.assertFalse(load(self.w.settings_path)['understand'])

    def test_private_mode_keeps_no_question(self):
        self.typed('where can I refuel near Lorville'); self.assertTrue(self.w.talk.question)
        self.w.private_conversation.setChecked(True); self.assertEqual(self.w.talk.question, '')
        self.typed('where can I refuel near Hurston'); self.assertEqual((self.w.talk.question, self.w.talk.reply), ('', ''))

    def test_warnings_and_fixed_commands_never_wait_for_the_model(self):
        self.reply = use('refuel'); self.typed('where can I refuel near Hurston'); self.w.submit_background_voice('status report', origin='wake'); self.settle()
        self.assertEqual(self.prompts, [])


if __name__ == '__main__': unittest.main()
