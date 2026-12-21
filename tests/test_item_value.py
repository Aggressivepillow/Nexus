import json,sqlite3,tempfile,time,unittest
from pathlib import Path
from sc_copilot.core import Knowledge,answer
from sc_copilot.gameplay import command
from sc_copilot.intelligence import route_question
from sc_copilot import item_value
from sc_copilot.item_value import parse,reply
from sc_copilot.copilot_voice import route
from sc_copilot.community_cache import save_quotes

PATCH='4.10.3-LIVE.13165946'

def quote(terminal,system,buy=None,sell=None,rent=None,date='2026-12-01T00:00:00+00:00',version=PATCH):
    return {'price_buy':buy,'price_sell':sell,'price_rent':rent,'terminal_id':1,'terminal_name':terminal,
            'starmap_location':{'name':'X','star_system_name':system},'date_updated':date,'game_version':version}

class ItemValueTests(unittest.TestCase):
    def setUp(self):
        item_value.LAST.update(name=None,at=0.0)
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.kb=Knowledge(Path(self.folder.name)/'kb.sqlite')
        rows=[
            ('items_WeaponPersonal','P4-AR Rifle',{'name':'P4-AR Rifle','is_base_variant':True,'uex_prices':{'purchase':[
                quote('Live Fire Lorville','Stanton',buy=4623),quote('Skutters Grim HEX','Stanton',buy=4800),
                quote('Old Shop','Stanton',buy=1,version='3.0.0-LIVE.1')]}}),
            ('items_WeaponPersonal','P4-AR "Boneyard" Rifle',{'name':'P4-AR "Boneyard" Rifle','uex_prices':{'purchase':[quote('Live Fire Pyro Gateway (Nyx)','Nyx',buy=4623)]}}),
            ('items_Char_Armor_Torso','5MA Chimalli Core',{'name':'5MA Chimalli Core','uex_prices':{'purchase':[
                quote('Cubby Blast Area18','Stanton',buy=1200,sell=300),quote('Garrity Defense','Stanton',buy=1250,sell=450)]}}),
            ('items_Food','Mystery Relic',{'name':'Mystery Relic','is_lootable':True,'uex_prices':{'purchase':[]}}),
            ('ships','Cutlass Black',{'name':'Cutlass Black','msrp':110,'uex_prices':{'purchase':[quote('New Deal Lorville','Stanton',buy=2010960)],
                'rental':[quote('Traveler Baijini','Stanton',rent=52920)]}}),
            ('commodities_index','Laranite',{'name':'Laranite'}),
        ]
        with self.kb.connect() as db:
            for category,name,body in rows:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,name,json.dumps(body),'fixture',PATCH))
        save_quotes(self.kb,'Quantanium',[
            {'commodity_name':'Quantanium','terminal_name':'Area18 TDD','game_version':PATCH,'price_sell':88.5,'price_buy':0,'star_system_name':'Stanton','date_modified':1},
            {'commodity_name':'Quantanium','terminal_name':'Orison TDD','game_version':PATCH,'price_sell':90.25,'price_buy':0,'star_system_name':'Stanton','date_modified':1}],now=time.time()-600)

    def test_parse_casual_phrasings(self):
        cases={
            'hey can i sell this item?':('sell','',True),
            'Copilot, can I sell my P4-AR?':('sell','p4-ar',True),
            "do you know what this item is worth?":('value','',True),
            "what's a Cutlass Black worth":('value','cutlass black',True),
            'how much does Quantanium sell for':('value','quantanium',True),
            'where can I sell quantanium':('sell','quantanium',True),
            'is this worth anything':('value','',True),
            'how much does the P4-AR cost?':('buy','p4-ar',True),
            'how much is a P4-AR rifle':('value','p4-ar rifle',False),
            'hey nexus, what is the value of the 5MA Chimalli Core':('value','5ma chimalli core',True),
            'how much can i get for the gun i just found':('value','',True),
            'do you know if i can sell quantanium':('sell','quantanium',True),
            'hey do you know how much a p4-ar sells for':('value','p4-ar',True),
        }
        for text,expected in cases.items():
            with self.subTest(text=text):self.assertEqual(parse(text),expected)
        for text in ('how much fuel is left','how much is left in my tank','what should i do next','/item-value x','tell me a rumor','how much is my quantum fuel'):
            with self.subTest(text=text):self.assertIsNone(parse(text))

    def test_item_sell_and_value(self):
        sell=reply(self.kb,'can I sell the 5MA Chimalli Core?')
        self.assertIn('Yes, shops buy the 5MA Chimalli Core. Best reported price is 450 aUEC at Garrity Defense (Stanton).',sell)
        self.assertIn('Cubby Blast Area18 (Stanton) 300 aUEC',sell)
        self.assertIn('patch 4.10.3',sell)
        value=reply(self.kb,"what's a P4-AR worth?")
        self.assertIn('New in shops it costs 4,623 aUEC to 4,800 aUEC, cheapest at Live Fire Lorville (Stanton).',value)
        self.assertNotIn('1 aUEC',value)   # older patch quotes are ignored
        self.assertIn('1 other variant',value)
        nosell=reply(self.kb,'can I sell the P4-AR Rifle')
        self.assertIn('No shop is reported to buy the P4-AR Rifle back',nosell)

    def test_followup_uses_last_item_and_pronoun_without_one_asks(self):
        self.assertIn("Which item? I can't see what you're holding",reply(self.kb,'hey can i sell this item'))
        reply(self.kb,'what is the 5MA Chimalli Core worth')
        self.assertIn('Best reported price is 450 aUEC',reply(self.kb,'can I sell it?'))
        item_value.LAST['at']-=item_value.FOLLOWUP_SECONDS+1
        self.assertIn('Which item?',reply(self.kb,'can I sell it?'))

    def test_commodity_from_market_cache(self):
        text=reply(self.kb,'where can I sell Quantanium')
        self.assertIn('Yes, Quantanium sells. Best reported price is 90.25 aUEC per SCU at Orison TDD (Stanton).',text)
        self.assertIn('saved 10 minutes ago',text)
        self.assertIn('/prices Laranite',reply(self.kb,'what is laranite worth'))

    def test_ship_cannot_be_sold_for_auec(self):
        text=reply(self.kb,'can I sell my cutlass black?')
        self.assertIn("can't sell the Cutlass Black for aUEC",text)
        self.assertIn('2,010,960 aUEC',text)
        self.assertIn('Rental from 52,920 aUEC',text)
        self.assertIn('$110.00',text)

    def test_loot_only_item_and_unknown_name(self):
        self.assertIn("don't have any shop price for the Mystery Relic",reply(self.kb,'what is the mystery relic worth'))
        self.assertIn('It shows up as loot.',reply(self.kb,'what is the mystery relic worth'))
        self.assertIn("I don't know an item called zorblax",reply(self.kb,'can i sell zorblax'))
        self.assertIsNone(reply(self.kb,'how much is a zorblax'))   # weak phrasing with no match goes to the model

    def test_ambiguous_names_ask(self):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_Food','Ration Bar Red','{}','fixture',PATCH))
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_Food','Ration Bar Blue','{}','fixture',PATCH))
        self.assertEqual(reply(self.kb,'what is a ration bar worth'),'Which one? Ration Bar Red or Ration Bar Blue?')

    def test_router_voice_and_slash_command(self):
        routed=route_question(self.kb,'can I sell the 5MA Chimalli Core?',{})
        self.assertTrue(routed.startswith('Yes, shops buy'))
        self.assertEqual(route('Hey, can I sell this item?'),('ask','Hey, can I sell this item?'))
        self.assertIn('Best reported price is 450',answer('can I sell the 5MA Chimalli Core?',self.kb,None))
        self.assertIn('sells for up to 450 aUEC',command(self.kb,'/item-value 5MA Chimalli Core'))
        self.assertIn('No local item',command(self.kb,'/item-sell zorblax'))
        self.assertIsNone(route_question(self.kb,'what should i do about pirates',{}))

    def test_damaged_records_do_not_raise(self):
        with self.kb.connect() as db:
            db.execute("UPDATE records SET body='{not json' WHERE name='5MA Chimalli Core'")
        self.assertIn("I don't know an item called",reply(self.kb,'can I sell the 5MA Chimalli Core?'))
        with self.kb.connect() as db:db.execute('DROP TABLE records')
        self.assertIn('could not read the local price data',reply(self.kb,'can I sell the 5MA Chimalli Core?'))

if __name__=='__main__':unittest.main()
