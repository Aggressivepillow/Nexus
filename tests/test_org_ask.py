import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import route_question
from sc_copilot.lore import picks
from sc_copilot.org_ask import parse,reply


def article(name,text,*tags,kind='Organizations'):
    return name,{'title':name,'detail':{'title':name,'translations':{'en_EN':text},'categories':[{'name':kind}],'tags':[{'name':t} for t in tags]}}


class OrgTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.kb=Knowledge(Path(folder.name)/'kb.sqlite3')
    def fill(self):
        with self.kb.connect() as db:
            for name,row in (article('Headhunters','The [Headhunters](https://x.test) are a gang. They smuggle.','pyro outlaw faction'),
                             article('Nine Tails','Nine Tails is a gang.','stanton outlaw factions'),article('Rust Society','The Rust Society is a charity.'),
                             article('NovaRiders','The NovaRiders were an outlaw group.','outlaw factions'),article('Hurston','A planet.',kind='Planets'),
                             article('Civilian Defense Force','The CDF helps the Advocacy.')):
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('galactapedia_details',name,json.dumps(row),'fixture','Unknown'))

    def test_player_org_questions(self):
        for key,asks in {'join':('How do I join an org?','nexus, how can I join an organization','where can I find an org'),'create':('how do I make an org','how can I start my own org'),
                         'leave':('how do I leave my org',),'limit':('how many orgs can I join','can I be in two orgs'),'pick':("what's the biggest org",'which org should I join'),
                         'worth':('should I join an org','do I need an org'),'ingame':('what do orgs do','are orgs in the game'),'ranks':('what do org ranks do','what does an org officer do'),
                         'what':('what is an org',"what's an organization"),'halls':('what are guild halls','what is the mercenary guild'),'legion':('who is First Legion',)}.items():
            for text in asks:
                with self.subTest(text=text):
                    self.assertEqual(parse(text),('player',key));said=reply(self.kb,text)
                    self.assertIn('read 2026-12-22',said);self.assertNotIn('the game',said.casefold())
        self.assertEqual(route_question(self.kb,'how do I join an org?',''),reply(self.kb,'how do I join an org?'))

    def test_others_are_left_alone(self):
        for text in ('show my orgs','when is our next org night','/orgs','who are the Nine Tails','how do I join the Nine Tails','how do I join a party','what are ranks','what roles are open',
                     'who won the org war of 2950','what organizations are in Terra','what pirates are near me','',None,'x'*300):
            with self.subTest(text=text):self.assertIsNone(parse(text))

    def test_factions_by_system(self):
        self.fill();said=reply(self.kb,'what gangs are in Pyro?')
        self.assertIn('Headhunters: The Headhunters are a gang.',said);self.assertNotIn('Nine Tails',said);self.assertNotIn('x.test',said)
        self.assertIn('First Legion',reply(self.kb,'what gangs are in Nyx'))
        everyone=reply(self.kb,'what factions are there')
        for name in ('Headhunters (Pyro)','Nine Tails (Stanton)','Rust Society'):self.assertIn(name,everyone)
        for name in ('NovaRiders','Hurston'):self.assertNotIn(name,everyone)
        self.assertNotIn('Rust Society',reply(self.kb,'who are the pirates'))

    def test_without_records_it_says_so(self):self.assertIn('no lore records',reply(self.kb,'what factions are there'))

    def test_short_names_find_their_article(self):
        self.fill();self.assertIn('Civilian Defense Force',str(picks(self.kb,'what is the CDF')))


if __name__=='__main__':unittest.main()
