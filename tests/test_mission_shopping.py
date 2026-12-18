from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sc_copilot.core import Knowledge
from sc_copilot.mission_gear import review
from sc_copilot.mission_shopping import candidate


def quote(price, days=1, version='v1', terminal='Station'):
    return dict(price_buy=price, terminal_name=terminal, terminal_id=1, game_version=version,
                date_updated=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat())


class ShoppingTests(unittest.TestCase):
    def test_price_filters_and_shop_lead(self):
        q = quote(4)
        item = dict(name='Shield',version='v1',shops=[dict(shop='Shop A',location={'name':'Port B'})],
                    uex_prices=dict(purchase=[q,dict(q,price_buy=5),quote(1,days=31),
                                              quote(2,version='v2'),quote(1,days=-1)]))
        choice = candidate(item, {'name':'Mount'})
        self.assertIsNone(choice.price)
        self.assertIn('Shop A at Port B',choice.display())
        self.assertIn('sale unconfirmed',choice.display())

    def test_budget_and_ranking(self):
        with TemporaryDirectory() as root:
            kb = Knowledge(Path(root)/'kb.sqlite')
            def port(kind):
                return dict(name=kind,editable=True,sizes=dict(min=1,max=2),compatible_types=[dict(type=kind)])
            with kb.connect() as db:
                def add(category,title,**data):
                    body = json.dumps(dict(name=title,version='v1',**data))
                    db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(category,title,body,'fixture','v1'))
                add('ships','Test',ports=[port('Shield'),port('QuantumDrive')])
                for title,kind,price in [('A','Shield',500),('B','Shield',300),('C','Shield',150.5),
                                         ('Drive','QuantumDrive',999)]:
                    add('items_'+kind,title,type=kind,size=1,required_tags=[],
                        uex_prices=dict(purchase=[quote(1,days=3),quote(price,terminal='Hangar')]))
            def report(gaps):
                return ' '.join(review(kb,'Test',tuple(gaps),('stamp','','',''),gaps))
            gaps = {'Combat':'Shield','Mining':'Shield','Exploration':'Quantum drive'}
            result = report(gaps)
            self.assertIn('Estimated total 1,149.50 aUEC',result)
            self.assertIn('150.50 aUEC at Hangar', result)
            self.assertNotIn('500.00 aUEC', result)
            gaps['Hauling']='Other equipment'
            result = report(gaps)
            self.assertIn('Known subtotal 1,149.50 aUEC (2 of 3',result)
            self.assertNotIn('Estimated total',result)
