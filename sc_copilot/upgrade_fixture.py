"""Synthetic upgrade fixture. Never use an actual player's database."""
import json
import os
import sqlite3
from pathlib import Path
from contextlib import closing

def checked_root(path):
    if os.environ.get('GITHUB_ACTIONS')!='true' or not os.environ.get('RUNNER_TEMP'):
        raise ValueError('Upgrade fixture is CI-only.')
    root=Path(path).resolve();base=Path(os.environ['RUNNER_TEMP']).resolve()
    if root==base or not root.is_relative_to(base) or not root.name.startswith('sc-copilot-upgrade-data-'):
        raise ValueError('Expected isolated CI upgrade data directory.')
    return root

def seed(path):
    root=checked_root(path);root.mkdir(exist_ok=False)
    with closing(sqlite3.connect(root/'knowledge.sqlite')) as db,db:
        db.execute('CREATE VIRTUAL TABLE records USING fts5(category, name, body, source UNINDEXED, version UNINDEXED)')
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','CI Fixture',json.dumps({'name':'CI Fixture','version':'fixture.10001'}),'Synthetic','fixture.10001'))
        db.execute('CREATE TABLE history (id INTEGER PRIMARY KEY, question TEXT, answer TEXT)')
        db.execute("INSERT INTO history VALUES (1,'Fixture question','Fixture answer')")
        db.execute('CREATE TABLE preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        db.execute("INSERT INTO preferences VALUES ('private','on'),('ship','CI Fixture')")
        db.execute('CREATE TABLE hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
        db.execute("INSERT INTO hangar VALUES (1,'CI Fixture','Fixture port')")
        db.execute('CREATE TABLE inventory (name TEXT PRIMARY KEY COLLATE NOCASE, quantity INTEGER NOT NULL CHECK(quantity>0))')
        db.execute("INSERT INTO inventory VALUES ('Fixture spare',2)")
    (root/'desktop-settings.json').write_text(json.dumps({'model':'qwen2.5:3b','volume':43,'speak_alerts':False}),encoding='utf-8')

def verify(path):
    root=checked_root(path)
    if not (root/'knowledge.sqlite').is_file():raise ValueError('Fixture database missing.')
    with closing(sqlite3.connect((root/'knowledge.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
        checks=[
            db.execute('PRAGMA quick_check').fetchall()==[('ok',)],
            db.execute('SELECT name,version FROM records').fetchall()==[('CI Fixture','fixture.10001')],
            db.execute('SELECT question,answer FROM history').fetchall()==[('Fixture question','Fixture answer')],
            dict(db.execute('SELECT key,value FROM preferences')).get('private')=='on',
            dict(db.execute('SELECT key,value FROM preferences')).get('ship')=='CI Fixture',
            db.execute('SELECT id,name,location FROM hangar').fetchall()==[(1,'CI Fixture','Fixture port')],
            db.execute('SELECT name,quantity FROM inventory').fetchall()==[('Fixture spare',2)]]
        if not all(checks):raise ValueError('Upgrade fixture database preservation failed.')
    settings=json.loads((root/'desktop-settings.json').read_text(encoding='utf-8'))
    if settings.get('volume')!=43 or settings.get('speak_alerts') is not False:raise ValueError('Upgrade fixture settings changed.')
    return True

def window_check():
    root=checked_root(os.environ['SC_COPILOT_DATA'])
    verify(root)
    from PySide6.QtWidgets import QApplication
    from .desktop import Window
    app=QApplication([]);w=Window()
    try:
        if not w.private_conversation.isChecked() or w.volume.value()!=43 or w.speak_alerts.isChecked():
            raise ValueError('Restored UI preferences not applied.')
        with w.kb.connect() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_scope'").fetchone():
                raise ValueError('Current session schema not created.')
        verify(root)
    finally:w.close();app.processEvents()
    return 0
