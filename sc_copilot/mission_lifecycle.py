"""Explicit player-reported mission phases. No game actions or inferred completion."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from contextlib import closing
from collections import deque
import json
import sqlite3
from uuid import uuid4

from . import eastern
from . import ship_preflight as pre, ship_postflight as post
from .manual_awareness import LABELS

LIMIT = 100


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def parse_mission(phrase):
    commands = {'prepare mission': 'prepare', 'report departure': 'depart',
                'report mission arrival': 'arrive', 'complete mission record': 'complete',
                'abandon mission record': 'abandon', 'report mission status': 'status',
                'report mission history': 'history', 'report mission analytics': 'analytics',
                'report mission finances': 'finances', 'report ship profitability': 'ship-profitability',
                'report profession profitability': 'profession-profitability',
                'report selected ship profitability': 'selected-profitability',
                'recommend mission': 'recommendation', 'report mission recommendations': 'recommendation'}
    if phrase in commands:
        return 'mission-'+commands[phrase], ''
    for mission in pre.MISSIONS:
        if phrase == 'prepare '+mission.lower()+' mission':
            return 'mission-prepare', mission
    return None


@dataclass
class Mission:
    ship: str
    kind: str
    started: str
    id: str = field(default_factory=lambda: uuid4().hex)
    phase: str = 'Preparation'
    departed: str = ''
    arrived: str = ''
    departure_checks: tuple = ()
    departure_warnings: tuple = ()
    departure_missing: tuple = ()
    archive: bool = True
    private: bool = False
    revenue: int | None = None
    expenses: int | None = None
    result: str = 'Unknown'
    departure_clock: float | None = None
    duration_seconds: int | None = None
    direct_trip: tuple | None = None
    trip_fuel: dict | None = None


class MissionLedger:
    def __init__(self, path=None):
        self.path = path
        self.active = None
        self.session_records = deque(maxlen=LIMIT)

    def write(self, record, persist):
        if not persist or self.path is None:
            self.session_records.appendleft(record)
            return 'Session-only record.'
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=0.5)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS missions (id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL, ship TEXT NOT NULL, record TEXT NOT NULL)')
                db.execute('INSERT OR IGNORE INTO missions(token,ship,record) VALUES(?,?,?)',
                           (record['id'],record['ship'].casefold(),json.dumps(record)))
                db.execute('DELETE FROM missions WHERE ship=? AND id NOT IN (SELECT id FROM missions WHERE ship=? ORDER BY id DESC LIMIT ?)',
                           (record['ship'].casefold(),record['ship'].casefold(),LIMIT))
            return 'Saved locally.'
        except (sqlite3.Error, OSError) as exc:
            raise OSError('Mission history unavailable. Active record retained; retry or abandon after resolving storage.') from exc

    def records(self, ship):
        records = [r for r in self.session_records if r['ship'].casefold()==ship.casefold()]
        if ship and self.path is not None and self.path.exists():
            try:
                with closing(sqlite3.connect(self.path, timeout=0.5)) as db:
                    rows = db.execute('SELECT record FROM missions WHERE ship=? ORDER BY id DESC LIMIT ?',
                                      (ship.casefold(), LIMIT)).fetchall()
                    records.extend(json.loads(row[0]) for row in rows)
            except (sqlite3.Error,OSError,ValueError,TypeError):
                raise OSError('Mission history unavailable.')
        records.sort(key=lambda r:r['closed'],reverse=True)
        return records[:LIMIT]

    def fleet_records(self):
        """Bound the fleet query; named and unnamed session records remain distinct."""
        records = list(self.session_records)
        if self.path is not None and self.path.exists():
            try:
                with closing(sqlite3.connect(self.path, timeout=0.5)) as db:
                    rows = db.execute('SELECT record FROM missions ORDER BY id DESC LIMIT 1001').fetchall()
                    records.extend(json.loads(row[0]) for row in rows)
            except (sqlite3.Error,OSError,ValueError,TypeError) as exc:
                raise OSError('Mission history unavailable.') from exc
        records.sort(key=lambda r:r['closed'],reverse=True)
        return records[:1000], len(records)>1000

    def history(self, ship, private=False):
        if private:
            return 'Mission history unavailable in private mode.'
        try:
            records = self.records(ship)
        except OSError as exc:
            return str(exc)
        if not records:
            return 'No mission records for this ship.'
        return '\n'.join(f"{r['kind']} · {r['outcome']} · {eastern.shown(r['closed'],True)} · departure checks {len(r['departure_checks'])}/{r['preflight_total']} · postflight reviews {len(r['postflight_checks'])}/{r['postflight_total']}" for r in records[:5])

    def status(self):
        m = self.active
        if m is None:
            return 'No active mission record. Prepare a mission to begin.'
        trip = f' Direct trip · {m.direct_trip[0]} → {m.direct_trip[1]}.' if m.direct_trip else ''
        return f"{m.ship or 'Session only'} · {m.kind} · {m.phase}. Player-reported record only.{trip}"

    def privacy_on(self):
        if self.active:
            self.active.archive = False
            self.active.private = True
            self.active.direct_trip = None
            self.active.trip_fuel = None

    def act(self, owner, action, now, mission='', private=False):
        m = self.active
        ship = owner.hud_history.ship
        if private:
            self.privacy_on()
        if action == 'history':
            return self.history(ship,private)
        if action in ('ship-profitability','profession-profitability','selected-profitability'):
            if private:
                return 'Mission profitability unavailable in private mode.'
            from .mission_analytics import comparison
            try:
                if action=='selected-profitability':
                    return comparison(self.records(ship),'kind')
                records, truncated = self.fleet_records()
                return comparison(records,'ship' if action=='ship-profitability' else 'kind',truncated=truncated)
            except OSError as exc:
                return str(exc)
        if action == 'recommendation':
            from .mission_recommendations import recommendation_report
            return recommendation_report(owner,self,now,private)
        if action == 'analytics':
            if private:
                return 'Mission analytics unavailable in private mode.'
            from .mission_analytics import summarize
            try:
                return summarize(self.records(ship))
            except OSError as exc:
                return str(exc)
        if action == 'finances':
            from .mission_analytics import finance_summary
            return finance_summary(m) if m else 'No active mission record.'
        if action == 'status':
            return self.status()
        if action == 'prepare':
            if m:
                return 'Finish or abandon the current mission record first.'
            kind = pre.selected_mission(owner.manual_awareness,mission)
            pre.checklists_for(owner).reset(kind)
            post.checklists_for(owner).reset(kind)
            self.active = Mission(ship,kind,timestamp(),archive=bool(ship and not private),private=private)
            return self.status()+' New checklists started.'
        if m is None:
            return 'No active mission record. Prepare a mission first.'
        if ship != m.ship:
            return 'Mission ship changed unexpectedly. Restore the original ship.'
        if action == 'depart':
            if m.phase != 'Preparation':
                return 'Departure can only be reported during preparation.'
            store = owner.manual_awareness
            m.departure_checks = tuple(item for item in pre.checklist_items(m.kind)
                                       if item in pre.checklists_for(owner).confirmed[m.kind])
            m.departure_warnings = tuple(store.message(row,now) for row in store.warnings(now))
            m.departure_missing = tuple(label for key,label in LABELS.items() if key not in store.fresh(now))
            m.departed = timestamp()
            m.departure_clock = now
            m.phase = 'Active'
            post.checklists_for(owner).reset(m.kind)
            return self.status()+f' Departure snapshot: {len(m.departure_checks)}/{len(pre.checklist_items(m.kind))} checks, {len(m.departure_warnings)} warnings, {len(m.departure_missing)} missing readings. Not a readiness clearance.'
        if action == 'arrive':
            if m.phase != 'Active':
                return 'Arrival can only be reported during an active mission.'
            m.arrived = timestamp()
            if m.departure_clock is not None and now >= m.departure_clock:
                m.duration_seconds = round(now-m.departure_clock)
            m.phase = 'Postflight'
            post.checklists_for(owner).reset(m.kind)
            return self.status()+' Review turnaround tasks.'
        if action not in ('complete','abandon'):
            return 'Unknown mission action.'
        if action == 'complete' and m.phase != 'Postflight':
            return 'Report mission arrival before completing the record.'
        postchecks = tuple(item for item in post.checklist_items(m.kind)
                           if item in post.checklists_for(owner).confirmed[m.kind])
        record = {'id':m.id,'ship':m.ship,'kind':m.kind,'started':m.started,'departed':m.departed,
                  'arrived':m.arrived,'closed':timestamp(),'outcome':'Record closed' if action=='complete' else 'Abandoned',
                  'departure_checks':m.departure_checks,'departure_warnings':m.departure_warnings,
                  'departure_missing':m.departure_missing,'preflight_total':len(pre.checklist_items(m.kind)),
                  'postflight_checks':postchecks,'postflight_total':len(post.checklist_items(m.kind)),
                  'revenue':m.revenue,'expenses':m.expenses,'result':'Abandoned' if action=='abandon' else m.result,
                  'duration_seconds':m.duration_seconds}
        if action == 'complete' and m.direct_trip and m.result != 'Failed':
            record['direct_trip'] = m.direct_trip
            if m.trip_fuel:
                record['trip_fuel'] = m.trip_fuel
        try:
            result = 'Not saved (private mode).' if m.private or private else self.write(record,m.archive)
        except OSError as exc:
            return str(exc)
        pre.checklists_for(owner).reset(m.kind)
        post.checklists_for(owner).reset(m.kind)
        self.active = None
        if action == 'complete' and not (m.private or private) and getattr(owner,'awards',None) is not None:
            owner.awards.mission(record)
        return f"{record['outcome']}. {len(postchecks)}/{record['postflight_total']} postflight items reviewed. {result} Run a fresh preflight for the next mission."


def ledger_for(owner):
    if not isinstance(getattr(owner,'mission_ledger',None),MissionLedger):
        owner.mission_ledger = MissionLedger()
    return owner.mission_ledger


def private_mode(owner):
    control = getattr(owner,'private_conversation',None)
    return bool(control is not None and control.isChecked())


def active_kind(owner, default=''):
    m = ledger_for(owner).active
    return m.kind if m else default


def command_response(owner, command, now, default=''):
    action, mission = command
    return ledger_for(owner).act(owner,action.removeprefix('mission-'),now,mission or default,private_mode(owner))
