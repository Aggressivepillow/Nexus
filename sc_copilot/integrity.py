"""Explicit SQLite and FTS integrity check; no repair or data export."""
import sqlite3


def check(kb):
    # FTS integrity-check is a control statement, not a mutation of indexed content.
    # Roll back regardless of outcome. No application records are repaired or replaced.
    with kb.connect() as db:
        try:
            db.execute('BEGIN IMMEDIATE')
            status=db.execute('PRAGMA quick_check(10)').fetchall()
            if status!=[('ok',)]:return 'Database quick_check FAILED. Preserve a copy and inspect a trusted backup; no repair attempted.'
            db.execute("INSERT INTO records(records) VALUES('integrity-check')")
            rows=db.execute('SELECT count(*) FROM records').fetchone()[0]
            history=db.execute('SELECT count(*) FROM history').fetchone()[0]
            return f'Database quick_check and FTS5 integrity-check passed. {rows:,} knowledge records; {history:,} conversation exchanges. No repair or external validation performed.'
        except sqlite3.DatabaseError:
            return 'Database or FTS5 integrity-check FAILED or could not run. No repair attempted; check exclusive access and a trusted backup.'
        finally:db.rollback()
