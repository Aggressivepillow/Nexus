import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.intelligence import route_question
from sc_copilot.location_inventory import rows, save, LIMIT, storage_path
from sc_copilot.desktop_tools import dashboard


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'kb.sqlite'
        self.kb = Knowledge(self.path)

    def stock(self):
        with self.kb.connect() as db:
            return [(p,n,q) for p,n,q,_ in rows(db)]

    def test_legacy_move_and_reopen(self):
        command(self.kb,'/inventory-set MedPen | 10')
        command(self.kb,'/inventory-move MedPen | 4 | Unassigned | Hurston / Lorville')
        command(self.kb,'/inventory-set MedPen | 2 | ArcCorp / Area18')
        command(self.kb,'/inventory-move MedPen | 1 | Hurston / Lorville | ArcCorp / Area18')
        snapshot = self.path.with_suffix('.json')
        snapshot.write_text('{"ships":[{"name":"Test"}]}')
        self.kb.ingest(snapshot)
        self.kb = Knowledge(self.path)
        self.assertEqual(self.stock(),[('ArcCorp / Area18','MedPen',3),('Hurston / Lorville','MedPen',3),('Unassigned','MedPen',6)])
        self.assertIn('Hurston / Lorville · 3',str(dashboard(self.kb,'Fleet')))
        command(self.kb,'/inventory-set medpen | 0 | arccorp / area18')
        self.assertEqual(len(self.stock()),2)

    def test_search_readonly(self):
        save(self.kb,'Hurston / Lorville','Helmet',2)
        save(self.kb,'Hurston / Everus','MedPen',5)
        save(self.kb,'Area18','Helmet',1)
        with self.kb.read_only_advisor():
            report = route_question(self.kb,'What do I have on Hurston?',{})
            self.assertIn('MedPen: 5',report)
            self.assertIn('Helmet: 2',report)
            self.assertNotIn('Area18',report)
            where = route_question(self.kb,'Where did I leave my helmet?',{})
            self.assertIn('Area18',where)
            self.assertIn('Lorville',where)
            self.assertNotIn('Everus',where)

    def test_ship_compartments(self):
        rack = storage_path('Zeus','Weapon rack','Left')
        suit = storage_path('Zeus','Suit locker','2')
        save(self.kb,rack,'Rifle',2)
        save(self.kb,suit,'Helmet',1)
        save(self.kb,'Hurston / Lorville','Helmet',2)
        save(self.kb,rack,'Rifle',1,'Hurston / Lorville')
        self.kb = Knowledge(self.path)
        aboard = route_question(self.kb,'What do I have aboard my Zeus?',{})
        self.assertIn('Weapon rack',aboard)
        self.assertIn('Suit locker',aboard)
        self.assertNotIn('Hurston',aboard)
        detail = route_question(self.kb,"What's in my Zeus weapon rack?",{})
        self.assertIn('Rifle: 1',detail)
        self.assertNotIn('Helmet',detail)
        self.assertEqual(command(self.kb,'/inventory-find Helmet').count('Helmet:'),2)

    def test_atomic_moves(self):
        save(self.kb,'A','Item',4)
        save(self.kb,'B','Item',LIMIT)
        for quantity, dest in [(1,'B'),(5,'C'),(0,'D'),(1,'a'),(-1,'D')]:
            with self.assertRaises(ValueError):
                save(self.kb,'A','Item',quantity,dest)
            self.assertEqual(self.stock(),[('A','Item',4),('B','Item',LIMIT)])

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_editor(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QWidget,QCheckBox
        from sc_copilot.location_inventory_qt import InventoryDialog
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.kb = self.kb
        parent.private_conversation = QCheckBox()
        panel = InventoryDialog(parent)
        panel.place.setCurrentText('Port')
        panel.item.setCurrentText('Tool')
        panel.qty.setValue(5)
        panel.apply(False)
        panel.grid.selectRow(0)
        panel.qty.setValue(2)
        panel.dest.setCurrentText('Ship')
        panel.apply(True)
        panel.location_filter.setText('ship')
        self.assertEqual(panel.grid.rowCount(),1)
        self.assertEqual(panel.grid.item(0,2).text(),'2')
        save(self.kb,storage_path('Zeus','Suit locker'),'Armor',1)
        save(self.kb,storage_path('Zeus','Weapon rack'),'Rifle',1)
        panel.show_all()
        panel.reload()
        self.assertEqual(panel.grid.rowCount(),4)
        ships = next(panel.root.child(i) for i in range(panel.root.childCount()) if panel.root.child(i).text(0)=='Ships')
        panel.tree.setCurrentItem(ships.child(0))
        self.assertEqual(panel.grid.rowCount(),2)
        panel.tree.setCurrentItem(ships.child(0).child(0))
        self.assertEqual(panel.grid.rowCount(),1)
        panel.show_all()
        self.assertEqual(panel.grid.rowCount(),4)
        panel.close()
        parent.close()
