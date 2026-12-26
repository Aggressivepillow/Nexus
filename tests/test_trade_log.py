"""Trades read from the game log: the line parser and the money log's use of it. Synthetic lines and telemetry only."""
import tempfile
import time
import unittest
from pathlib import Path

from sc_copilot import game_log
from sc_copilot import money_log as ml

ME='200000000001'
GUID='12345678-aaaa-bbbb-cccc-1234567890ab'


def line(call,fields,player=ME):
    return f'<2026-12-26T20:00:00.000Z> [Notice] <CEntityComponentUIProvider::{call}> Sending - playerId[{player}] shopId[5] shopName[SCShop_Dumpers_Depot] {fields} [Team_X]'


BUY=line('SendShopBuyRequest','kioskId[0] client_price[1400.000000] itemClassGUID[x] itemName[behr_rifle_01] quantity[1] currencyType[aUEC]')
CARGO=line('SendCommodityBuyRequest',f'kioskId[1] price[250000.000000] shopPricePerCentiSCU[26.0] resourceGUID[{GUID}] autoLoading[1] quantity[9600 cSCU]')
SELL=line('SendCommoditySellRequest',f'kioskId[1] amount[300000.000000] resourceGUID[{GUID}] quantity[96]')


class ParseTests(unittest.TestCase):
    def test_shop_and_commodity_requests(self):
        e=game_log.trade(BUY,ME)
        self.assertEqual((e.kind,e.extra,e.amount,e.name,e.full,e.count),('trade','bought',1400,'behr_rifle_01','Dumpers Depot',1))
        e=game_log.trade(CARGO,ME)
        self.assertEqual((e.extra,e.amount,e.name,e.count),('bought',250000,GUID,9600))
        self.assertEqual(game_log.trade(SELL,ME).extra,'sold')

    def test_others_merits_and_garbage_are_ignored(self):
        self.assertIsNone(game_log.trade(BUY,'999999999'))
        self.assertIsNone(game_log.trade(BUY.replace('Dumpers_Depot','Klescher_Kiosk'),ME))
        self.assertIsNone(game_log.trade(BUY.replace('1400.000000','abc'),ME))
        self.assertIsNone(game_log.trade('nothing here',ME))

    def test_refusal(self):
        base='<x> [Notice] <A::RpcShopFlowResponse> Received ShopFlowResponse - playerId[1] result[%s] type[Buying]'
        self.assertEqual(game_log.refused(base%'InsufficientFunds').kind,'trade-refused')
        self.assertIsNone(game_log.refused(base%'Success'))

    def test_the_reader_passes_them_on(self):
        now=game_log.stamp_of(BUY)
        reader=game_log.Reader('unused',clock=lambda:now);reader.player=ME
        self.assertEqual([e.kind for e in reader.feed([BUY])],['trade'])


class KeeperTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.now=time.mktime((2026,12,26,20,0,0,0,0,-1));self.k=ml.Keeper(Path(tmp.name)/'money.json',clock=lambda:self.now)

    def frame(self,balance,wait=1):
        self.now+=wait;self.k.update({'actor_uec_balance':balance},self.now)

    def rows(self):return [(e['amount'],e['kind'],e['what'],e['seen']) for e in self.k.log.entries]

    def hear(self,text):self.k.event(game_log.trade(text,ME),self.now)

    def test_log_then_wallet(self):
        self.frame(500000);self.hear(CARGO);self.frame(250000);self.frame(250000,wait=4)
        self.assertEqual(self.rows(),[(-250000,'bought','96 SCU of cargo',True)])
        self.assertEqual(self.k.log.entries[0]['place'],'Dumpers Depot')

    def test_wallet_then_log(self):
        self.frame(5000);self.frame(3600);self.frame(3600,wait=4);self.hear(BUY)
        self.assertEqual(self.rows(),[(-1400,'bought','behr rifle 01',True)])

    def test_without_telemetry_it_is_kept_outside_the_wallet(self):
        self.hear(SELL);self.now+=ml.TRADE_WAIT+1;self.k.update({},self.now)
        self.assertEqual(self.rows(),[(300000,'sold','cargo',False)]);self.assertTrue(self.k.log.entries[0]['likely'])

    def test_refused_requests_are_dropped(self):
        self.hear(BUY);self.k.event(game_log.Event('trade-refused'),self.now);self.now+=60;self.k.update({},self.now)
        self.assertEqual(self.rows(),[])

    def test_private_mode_keeps_nothing(self):
        self.k.log.private=True;self.hear(BUY);self.now+=60;self.k.update({},self.now);self.assertEqual(self.rows(),[])

    def test_the_players_word_replaces_the_logs_name(self):
        self.frame(5000);self.hear(BUY);self.frame(3600);self.frame(3600,wait=4)
        self.k.command('I bought a P4-AR for 1400');self.k.state('bought','P4-AR',1400)
        self.assertEqual(len(self.rows()),1);self.assertEqual(self.rows()[0][2],'P4-AR')

    def test_saved_and_read_back(self):
        self.hear(SELL);self.k.close();again=ml.Keeper(self.k.log.path,clock=lambda:self.now)
        self.assertTrue(again.log.entries[0]['auto'])


if __name__=='__main__':unittest.main()
