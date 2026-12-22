import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import route_question
from sc_copilot.item_value import reply as item_reply
from sc_copilot.shop_ask import parse,reply,shop_name

PATCH='4.10.3-LIVE.1'
def quote(terminal,place,system,price,parent=None):
    return {'terminal_name':terminal,'price_buy':price,'game_version':PATCH,'date_updated':'2026-12-01T00:00:00+00:00',
            'starmap_location':{'name':place,'parent_name':parent or system,'star_system_name':system}}
def gear(name,*quotes,**extra):return {'name':name,'uex_prices':{'purchase':list(quotes)},**extra}


class ShopTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.kb=Knowledge(Path(folder.name)/'kb.sqlite3')
        area=lambda p:quote('Cubby Blast Area18','Area18','Stanton',p,'ArcCorp');rows=[
            ('items_Char_Armor_Torso',gear('Alpha Core',area(1200),quote('Armor Checkmate','Checkmate','Pyro',900))),
            ('items_Char_Armor_Helmet',gear('Alpha Helmet',area(700))),
            ('items_WeaponGun',gear('Test Cannon',quote('Ship Weapons Pyro Gateway (Nyx)','Pyro Gateway','Nyx',5000))),
            ('items_WeaponPersonal',gear('Lost Rifle',sub_type='Medium')),
            ('items_WeaponPersonal',gear('Lost Rifle',area(4000),sub_type='Medium'))]
        with self.kb.connect() as db:
            for category,row in rows:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,row['name'],json.dumps(row),'fixture',PATCH))

    def test_widest_choice_prices_and_source(self):
        said=reply(self.kb,'Where can I buy armor?')
        self.assertTrue(said.startswith('Cubby Blast at Area18 (Stanton) has the widest choice of armor: 2 items.'),said)
        for part in ('In Pyro: the Armor shop at Checkmate (1)','700 aUEC (Alpha Helmet) to 1,200 aUEC','UEX community reports'):self.assertIn(part,said)
        self.assertEqual(route_question(self.kb,'where can I buy armor?',''),said);self.assertEqual(item_reply(self.kb,'where can I buy armor?'),said)

    def test_place_limits_the_answer(self):
        self.assertTrue(reply(self.kb,'who sells armor in Pyro').startswith('The Armor shop at Checkmate (Pyro)'))
        self.assertIn('No shop at checkmate is reported to sell helmets',reply(self.kb,'where can I buy a helmet at Checkmate'))
        nyx=reply(self.kb,'where can I buy ship weapons in Pyro');self.assertIn('No shop at pyro',nyx)   # Pyro Gateway is a station in Nyx

    def test_place_list_and_unknown_place(self):
        said=reply(self.kb,'what can I buy at Area18');self.assertIn('Shops reported at Area18 (Stanton):',said);self.assertIn('Cubby Blast: armor (2)',said)
        self.assertIsNone(reply(self.kb,'what can I buy at Nowhere Town'))

    def test_nothing_reported_is_said(self):self.assertIn('no shop reports for quantum drives',reply(self.kb,'where can I buy a quantum drive'))

    def test_item_stored_twice_uses_the_priced_record(self):self.assertIn('4,000 aUEC',item_reply(self.kb,'where can I buy a Lost Rifle'))

    def test_other_questions_are_left_alone(self):
        for text in ('','/item-value armor','where can I buy a Cutlass Black','where can I sell armor','where is Lorville','is my armor good','where can I buy a friend',None):
            with self.subTest(text=text):self.assertIsNone(parse(text))

    def test_shop_names_drop_the_place_and_station_codes(self):
        self.assertEqual(shop_name(['Ship Weapons Pyro Gateway (Nyx)'],'Pyro Gateway'),'the Ship Weapons shop at Pyro Gateway')
        self.assertEqual(shop_name(['Weapons & Armor PSSA'],"People's Service Station Alpha"),"the Weapons & Armor shop at People's Service Station Alpha")

    def test_damaged_record_does_not_break_the_answer(self):
        with self.kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_Char_Armor_Torso','Bad','{"uex_prices": "purchase','fixture',PATCH))
        self.assertIn('widest choice of armor',reply(self.kb,'where can I buy armor'))


if __name__=='__main__':unittest.main()
