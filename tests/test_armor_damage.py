import json,tempfile,unittest
from pathlib import Path

from sc_copilot import gun_ask
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import route_question


def gun(name,kind,shot,dps,damages,pellets=1):
    return {'name':name,'version':'5.0.0','personal_weapon':{'type':kind,'magazine_size':30,'pellets_per_shot':pellets,
            'damage':{'alpha_total':shot,'dps_total':dps},'damages':[{'name':n,'damage':v} for n,v in damages]}}


def chest(weight,share,version='5.0.0'):
    return {'name':weight+' Core','sub_type':weight,'version':version,
            'suit_armor':{'damage_resistance':{k:{'multiplier':share} for k in ('physical','energy','distortion','stun')}}}


class ArmorDamageTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')
        rows=[('items_WeaponPersonal',gun('Test Rifle','Assault Rifle',10,100,[('physical',10)])),
              ('items_WeaponPersonal',gun('Test Scatter','Shotgun',80,120,[('physical',10)],8)),
              ('items_WeaponPersonal',gun('Test Cannon','Railgun',9000,9000,[('physical',80)])),
              ('items_Char_Armor_Torso',chest('Light',.8)),('items_Char_Armor_Torso',chest('Medium',.7)),('items_Char_Armor_Torso',chest('Heavy',.6)),
              ('items_Char_Armor_Torso',chest('Heavy',.9,'4.0.0'))]
        with self.kb.connect() as db:
            for category,row in rows:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,row['name'],json.dumps(row),'test',row['version']))

    def test_damage_after_armor_of_the_newest_patch(self):
        text=route_question(self.kb,'What does the Test Rifle do against heavy armor?',{})
        self.assertIn('6.0 a shot instead of 10, or 60 damage per second instead of 100',text)
        self.assertIn('8.0 against light and 7.0 against medium',text)
        self.assertIn("don't count shots to kill",text)

    def test_pellets_count_together(self):
        self.assertIn('48.0 a shot instead of 80',gun_ask.armor_reply(self.kb,'how much damage does the Test Scatter do to heavy armor'))

    def test_best_of_a_type_and_best_gun(self):
        self.assertIn('Test Rifle does 7.0',gun_ask.armor_reply(self.kb,'best rifle against medium armor'))
        self.assertIn('does not change which gun is best',gun_ask.armor_reply(self.kb,'best gun against heavy armor'))

    def test_damage_that_does_not_add_up_is_not_worked_out(self):
        self.assertIn('does not add up',gun_ask.armor_reply(self.kb,'Test Cannon vs heavy armor'))

    def test_other_questions_are_left_alone(self):
        for text in ('best heavy armor','what does the Unknown Thing do against heavy armor','what does the Test Rifle do'):
            self.assertIsNone(gun_ask.armor_reply(self.kb,text),text)


if __name__=='__main__':
    unittest.main()
