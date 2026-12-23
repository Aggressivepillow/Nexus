"""place_ask, ship_ask, armor_ask and the wordings added with them, on synthetic records."""
import json
import unittest
from test_answer_check import Base,MINES
from sc_copilot import armor_ask,crew_members,field_notes,gun_ask,item_value,money_log,part_pick,place_ask,ship_ask
from sc_copilot.intelligence import route_question


class PlaceTests(Base):
    def ask(self,text):return place_ask.reply(self.kb,text)
    def test_planets_moons_and_cities(self):
        self.assertEqual(self.ask('What planets are in Stanton?'),'Stanton has 4 planets: Hurston, Crusader, ArcCorp and microTech.')   # not the leftover "Green"
        self.assertEqual(self.ask("list Hurston's moons"),'Hurston has 4 moons: Arial, Aberdeen, Magda and Ita.')
        self.assertIn('Daymar',self.ask('what moons does Crusader have'));self.assertIn('Everus Harbor',self.ask('what stations are near Hurston'))
        self.assertIn('Lorville',self.ask('what cities are in Stanton'));self.assertIn('no moons',self.ask('what moons does microTech have'))
    def test_where_to_mine(self):
        text=self.ask('where can I mine Quantanium?')
        self.assertIn('Quantainium, with a mining ship: ',text);self.assertIn('Daymar',text);self.assertIn('Asteroid fields are not in my lists',text)
        self.assertIn('by hand',self.ask('where can I find hadanite'));self.assertIn('Look in caves',self.ask('where can I find Janalite'))
        self.assertIn('living there: ',self.ask('where can I find marok'))
        self.assertIn('Janalite (in caves)',self.ask('what can I mine on Daymar'));self.assertIn('nothing to mine',self.ask('what can I mine on Arial'))
    def test_worth_needs_saved_prices(self):
        self.assertIn("don't have saved ore prices",self.ask('what is the most valuable ore'));self.assertIn("don't have a saved price for Iron",self.ask('is iron worth mining'))
        with self.kb.connect() as db:
            item_value.commodity_rows(db)
            for name,price in (('Iron (Raw)',400),('Quantainium',25000)):
                db.execute('INSERT INTO market_cache(commodity,fetched,body) VALUES(?,?,?)',(name,1,json.dumps([{'price_sell':price,'terminal_name':'TDD Lorville','star_system_name':'Stanton'}])))
        self.assertIn('Quantainium 25,000 aUEC; Iron (Raw) 400 aUEC',self.ask('what is the most valuable ore'))
        self.assertIn('number 2 of the 2',self.ask('is iron worth mining'))
        self.assertIn('TDD Lorville (Stanton) (2)',item_value.reply(self.kb,'where can I sell cargo in Stanton'));self.assertIn('No saved price',item_value.reply(self.kb,'where can I sell cargo in Pyro'))
    def test_shops_and_distances(self):
        self.assertIn('Cubby Blast Area18 is at Area18 in Stanton',self.ask('where is the Cubby Blast'))
        self.assertIn('no distance',self.ask('how far is Hurston from microTech'))
    def test_other_questions_are_left_alone(self):
        for text in ('where is my ship','where can I find work','where is Lorville','where can I find armor','what planets are nice','how far is my ship from here','where can I find a P4-AR','/location-info Hurston','where am I','where do I get the Arclight blueprint',''):
            self.assertIsNone(self.ask(text),text)
    def test_sections(self):
        self.assertEqual(place_ask.sections(MINES),{'Ship':['Quantainium','Iron'],'Hand':['Hadanite','Janalite (Caves only)'],'Creatures':['Marok']})
        self.assertEqual(place_ask.sections('Plain text.\nIron'),{})


class ShipTests(Base):
    def ask(self,text):return ship_ask.reply(self.kb,text)
    def test_makers(self):
        text=self.ask('what does Drake make?');self.assertIn('Cutlass Black',text);self.assertNotIn('Gladius',text);self.assertIsNone(self.ask('what does Anvil make'))
        self.assertEqual(ship_ask.families(['Cutlass Black','Cutlass Blue','Corsair','Caterpillar','Caterpillar Pirate']),['Caterpillar (standard, Pirate)','Corsair','Cutlass (Black, Blue)'])
    def test_budget(self):
        text=self.ask('what ship can I buy with 2 million aUEC');self.assertIn('Most cargo: MISC Hull C',text);self.assertNotIn('Liberator',text);self.assertIn('UEX',text)
        self.assertIn('does not buy a ship yet',self.ask('what can I buy with 500k'));self.assertIn('Strongest fighter: Vanguard Warden',self.ask("what's the best fighter under 2 million"))
        self.assertTrue(self.ask('best ship for mining under 5 million').startswith('For mining with 5,000,000 aUEC: MOLE'))
        self.assertEqual(ship_ask.parse('what can I buy with a million credits')[1],1e6);self.assertIsNone(ship_ask.parse('what can I buy with 5 credits'))
    def test_extremes_and_selling(self):
        self.assertIn('real money it is the',self.ask("what's the most expensive ship"));self.assertIn('smallest ship is the',self.ask('smallest ship'))
        self.assertIn("can't sell a ship",self.ask('where do I sell my ship'))
        for text in ('best fighter','cheapest ship','biggest ship','what ship should I buy first','where can I sell titanium','what does the Gladius cost'):self.assertIsNone(self.ask(text),text)


class GearTests(Base):
    def test_armor(self):
        text=armor_ask.reply(self.kb,"what's the best armor?");self.assertTrue(text.startswith('Heavy armor takes 40% off'));self.assertIn('medium 30% and light 20%',text);self.assertIn('Big Core, 4,800 aUEC',text)
        self.assertTrue(armor_ask.reply(self.kb,'best medium armor').startswith('Medium armor takes 30%'))
        for text in ('where can I buy armor','best armor for my ship','what is the best gun','how much is heavy armor'):self.assertIsNone(armor_ask.reply(self.kb,text),text)
    def test_gun_numbers(self):
        self.assertIn('12 per shot, 162 damage per second',gun_ask.named_reply(self.kb,"What's the damage of the P4-AR?"))
        for text in ("what's the range of the Gladius",'how much damage does it do','best rifle'):self.assertIsNone(gun_ask.named_reply(self.kb,text),text)
    def test_part_prices(self):
        self.assertIn('Alpha Wall, 1,200 aUEC',part_pick.price_reply(self.kb,'how much is a size 1 shield?'));self.assertIn('no size 3 shield',part_pick.price_reply(self.kb,'how much is a size 3 shield'))
        self.assertIsNone(part_pick.price_reply(self.kb,'how much is an Alpha Wall'));self.assertIsNotNone(part_pick.parse('which quantum drive is the fastest'))
    def test_router_reaches_them(self):
        for text,word in (('what moons does Hurston have','Arial'),('what does Drake make','Cutlass'),('best heavy armor','40%'),('what does a size 1 shield cost','Alpha Wall'),('where can I buy a tractor beam','tractor beams')):
            self.assertIn(word,str(route_question(self.kb,text,{})),text)


class WordingTests(unittest.TestCase):
    def test_field_notes(self):
        for text,title in (('how do I revive someone','Reviving'),('how do I escape an interdiction','Quantum interdiction'),('what is quantum interdiction','Quantum interdiction'),('will there be a wipe','Wipes'),('how do I set my spawn point','Medical beds'),
                           ('how do I trade with Wikelo','Wikelo'),('how do I open my mobiGlas','Basic keys'),('how do I use quantum travel','Quantum travel')):
            self.assertTrue(field_notes.picks(text)[0][1].startswith(title),text)
    def test_money_log(self):
        self.assertEqual(money_log.asked("what's my profit this week"),('log','week',''));self.assertEqual(money_log.asked('what did I earn this week'),('earned','week',''))
        self.assertEqual(money_log.asked('what did I sell last')[0],'last-in');self.assertIsNone(money_log.asked('how much did I make today'))
        told=money_log.said('I just sold 32 SCU of titanium at Area18 for 200k');self.assertEqual((told['what'],told['place'],told['amount']),('32 SCU of titanium','Area18',200000))
    def test_roster(self):
        for text in ("who's on duty",'who are my crew members','introduce the crew'):self.assertTrue(crew_members.roster_asked(text),text)
        self.assertFalse(crew_members.roster_asked('who is on Hurston'))


if __name__=='__main__':unittest.main()
