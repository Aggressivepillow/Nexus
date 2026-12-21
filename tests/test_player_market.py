"""Deals with other players, UEX marketplace averages and transfer planning."""
import io,json,tempfile,unittest
from pathlib import Path
from sc_copilot import player_market as pm
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command as slash

UUID='02d4cd2e-fa98-4086-aee1-6b2dfce8ea27'
ITEM={'name':'P4-AR Rifle','uuid':UUID,'version':'4.10.3','uex_prices':{'purchase':[{'price_buy':4138,'terminal_name':'Guns Gaslight','game_version':'4.10'}]}}
def row(**k):return {'item_name':'P4-AR Rifle','operation':'sell','currency':'UEC','price_avg':9000,'price_avg_month':8500,'price_avg_week':9100,'quality_tier':0,'listings_count':3,'unit':'','game_version':'4.10',**k}


class PlayerMarketTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'kb.json';path.write_text(json.dumps({'items_WeaponPersonal':[ITEM]}));self.kb=Knowledge(Path(tmp.name)/'kb.sqlite3');self.kb.ingest(path)

    def test_parse(self):
        self.assertEqual(pm.parse('I just sold a P4-AR to a player for 12k'),('deal',{'side':'sold','item':'P4-AR','quantity':1,'total':12000}))
        self.assertEqual(pm.parse('bought 20 medpens from my friend for 1,500 aUEC'),('deal',{'side':'bought','item':'medpens','quantity':20,'total':1500}))
        self.assertEqual(pm.parse('what do players charge for a P4-AR?'),('price','P4-AR'));self.assertEqual(pm.parse('how much should I ask for a P4-AR from another player'),('price','P4-AR'))
        self.assertEqual(pm.parse('how do I send 3.5m to a friend'),('send',3500000));self.assertEqual(pm.parse("what's the aUEC transfer limit?"),('send',None));self.assertEqual(pm.parse('what is the transfer limit'),('send',None));self.assertEqual(pm.parse('I bought 20 SCU of gold from my friend for 1.2 million')[1]['item'],'gold')
        for text in ('I sold my cargo for 12k','what is a P4-AR worth','sold the Cutlass to the terminal for 5k','how do I transfer cargo to my ship','fuel transfer limit','/deals','',None):self.assertIsNone(pm.parse(text),text)
        self.assertEqual(route('what do players pay for a P4-AR')[0],'market')

    def test_uncertain_speech_never_saves_a_deal(self):
        text='I sold a P4-AR to a player for 12k'
        self.assertEqual(route(text)[0],'deal');self.assertEqual(wake_command(text),'deal');self.assertIsNone(wake_command(text,('uncertain',)))

    def test_deals(self):
        self.assertIn('No player deals',slash(self.kb,'/deals'))
        self.assertIn('Saved deal 1: sold 1 P4-AR Rifle for 12,000 aUEC',pm.reply(self.kb,pm.parse('I sold a P4-AR to a player for 12k')))
        self.assertIn('(5,000 each)',slash(self.kb,'/deal-add bought | P4-AR | 2 | 10k | Bob'))
        text=slash(self.kb,'/deals');self.assertIn('sold 12,000 aUEC, bought 10,000 aUEC, difference +2,000 aUEC',text);self.assertIn('(Bob)',text)
        self.assertIn('usually around 12,000 each; shops sell it for 4,138',pm.price(self.kb,'p4-ar',spoken=True))
        self.assertIn('Deal removed',slash(self.kb,'/deal-remove 1'));self.assertIn('No deal',slash(self.kb,'/deal-remove 1'))
        for bad in ('/deal-add gave | x | 1 | 5','/deal-add sold | x | 0 | 5','/deal-add sold | x | 1 | -5','/deal-add sold | x | 1 | lots','/deal-remove x'):self.assertIn('Advisor input',slash(self.kb,bad),bad)

    def test_uex_answer_is_validated_kept_and_labelled(self):
        asked=[]
        def fetcher(name,uuid):asked.append((name,uuid));return pm.clean([row(),row(operation='buy',price_avg_month=5000),row(quality_tier=5,price_avg_month=30000),row(currency='USD',price_avg_month=1),row(price_avg_month=float('nan'),price_avg=-1),'junk',row(operation='steal')])
        text=pm.fetched_price(self.kb,'p4-ar',fetcher=fetcher)
        self.assertEqual(asked,[('P4-AR Rifle',UUID)]);self.assertIn('players on UEX ask about 8,500 aUEC',text);self.assertIn('Buyers offer about 5,000',text);self.assertIn('quality 800 to 899',text);self.assertIn('asking prices',text)
        self.assertIn('8,500',pm.price(self.kb,'p4-ar',spoken=True))                # kept for offline questions
        def down(*a):raise OSError()
        self.assertIn('unavailable',pm.fetched_price(self.kb,'p4-ar',fetcher=down));self.assertIn('No player listings',pm.fetched_price(self.kb,'p4-ar',fetcher=lambda *a:[]))
        with self.assertRaises(ValueError):pm.clean({'a':1})

    def test_fetch_request(self):
        seen=[]
        class Opener:
            def open(self,request,timeout):seen.append(request.full_url);return io.BytesIO(json.dumps({'status':'ok','data':[row()]}).encode())
        self.assertEqual(len(pm.fetch('P4-AR Rifle',UUID,opener=Opener())),1);pm.fetch('Odd & name',opener=Opener())
        self.assertEqual(seen,[pm.URL+'?item_uuid='+UUID,pm.URL+'?item_name=Odd+%26+name'])
        class Bad:
            def open(self,request,timeout):return io.BytesIO(b'{"status":"error"}')
        with self.assertRaises(ValueError):pm.fetch('x',opener=Bad())

    def test_transfer(self):
        self.assertIn('3,500,000 aUEC needs 4 transfers: 3 of 995,000 and one of 515,000',pm.transfer(3_500_000));self.assertIn('at least 2 days',pm.transfer(25_000_000))
        self.assertIn('needs 1 transfer.',pm.transfer(995_000,spoken=True));self.assertIn('Players reported',pm.transfer());self.assertIn('Advisor input',slash(self.kb,'/transfer-plan 0'))


if __name__=='__main__':unittest.main()
