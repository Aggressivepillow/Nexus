from decimal import Decimal
import importlib.util
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sc_copilot.shopping_route import route, open_route, offers_for

EDGES = [('Home','A',2),('A','Home',2),('A','B',1),('B','A',1)]
OFFERS = {('A',1): {'Shield':(Decimal(100),'Shield A'), 'Cooler':(Decimal(50),'Cooler A')},
          ('B',2): {'Shield':(Decimal(10),'Shield B')}}
NODES = {k:k[0] for k in OFFERS}
PARTS = {'Shield','Cooler'}


class RouteTests(unittest.TestCase):
    def test_consolidate_or_save(self):
        fast = route(EDGES,'Home',OFFERS,NODES,PARTS,1)
        self.assertIn('4 min · 1 shopping',fast)
        self.assertIn('154.00 aUEC',fast)
        cheap = route(EDGES,'Home',OFFERS,NODES,PARTS,1,True)
        self.assertIn('6 min · 2 shopping',cheap)
        self.assertIn('66.00 aUEC',cheap)
        self.assertIn('Shield B',cheap)
        self.assertIn('Shield A',route(EDGES,'Home',OFFERS,NODES,PARTS,100,True))
        self.assertIn('1 shopping',route(EDGES,'Home',OFFERS,{k:'A' for k in OFFERS},PARTS,1,True))

    def test_missing_and_origin(self):
        self.assertIn('No complete',route(EDGES[:1],'Home',OFFERS,NODES,PARTS,0))
        self.assertIn('No mapped',route(EDGES,'Home',OFFERS,{},PARTS,0))
        self.assertIn('0 min',route(EDGES,'A',OFFERS,NODES,PARTS,0))
        with self.assertRaises(ValueError):
            route(EDGES,'Home',OFFERS,NODES,PARTS,None)

    def test_noncheapest_terminal_retained(self):
        from datetime import datetime, timezone
        item = SimpleNamespace(description='Example',quotes=[
            (1,'A',Decimal(1),datetime.now(timezone.utc)),(2,'B',Decimal(2),datetime.now(timezone.utc))])
        with patch('sc_copilot.shopping_route.alternatives',return_value=[item]):
            offers = offers_for(None,'Test',('stamp','','',''),['Shield'])
        self.assertEqual(offers[('B',2)]['Shield'][0],2)

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_dialog(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget, QDialog, QComboBox, QLineEdit, QPushButton, QPlainTextEdit
        from sc_copilot.installed_loadout import save
        from sc_copilot.mission_lifecycle import MissionLedger
        from sc_copilot.mission_recommendations import store_for, Preferences
        app = QApplication.instance() or QApplication([])
        ledger = MissionLedger()
        parent = QWidget()
        parent.owner = SimpleNamespace(hud_history=SimpleNamespace(ship='Test'),kb=object(),mission_ledger=ledger)
        save(ledger,'Test',('','',''),{'Mining':'Shield','Combat':'Cooler'})
        store_for(ledger).save('Test', Preferences(('Mining','Combat')))
        with patch('sc_copilot.shopping_route.travel_legs',return_value=EDGES), \
             patch('sc_copilot.shopping_route.offers_for',return_value=OFFERS), \
             patch.object(QDialog,'exec',return_value=0):
            open_route(parent)
        dialog = parent.findChild(QDialog)
        dialog.findChild(QComboBox).setCurrentText('Home')
        dialog.findChild(QLineEdit).setText('1')
        dialog.findChild(QPushButton).click()
        self.assertIn('154.00',dialog.findChild(QPlainTextEdit).toPlainText())
        parent.close()
