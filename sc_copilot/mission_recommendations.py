"""Local recommendations limited to player-confirmed capabilities and retained records."""
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3
from .ship_preflight import MISSIONS
from .mission_analytics import profitability, money, percentage
from .manual_awareness import LABELS

MIN_SAMPLE = 3
GOALS = ('Profit per hour', 'Success rate')


@dataclass(frozen=True)
class Preferences:
    supported: tuple = ()
    preferred: tuple = ()
    goal: str = GOALS[0]

    def __post_init__(self):
        if (not isinstance(self.supported,tuple) or not isinstance(self.preferred,tuple)
                or len(set(self.supported))!=len(self.supported)
                or len(set(self.preferred))!=len(self.preferred)
                or any(k not in MISSIONS for k in self.supported)
                or any(k not in self.supported for k in self.preferred)
                or self.goal not in GOALS):
            raise ValueError('Choose supported professions, a preferred subset, and a listed goal.')


def profile_key(ship):
    if not isinstance(ship,str) or not 1<=len(ship)<=64 or not ship.isprintable():
        raise ValueError('Select a named ship first.')
    return ship.casefold()


class PreferenceStore:
    def __init__(self,path=None):
        self.path=path
        self.session={}

    def load(self,ship,default=Preferences()):
        key=profile_key(ship)
        if self.path is None:
            return self.session.get(key,default)
        if not self.path.exists():
            return default
        try:
            with closing(sqlite3.connect(self.path,timeout=0.5)) as db:
                row=db.execute('SELECT profile FROM preferences WHERE ship=?',(key,)).fetchone()
            if not row:
                return default
            raw=json.loads(row[0])
            return Preferences(tuple(raw['supported']),tuple(raw['preferred']),raw['goal'])
        except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
            raise OSError('Cannot read local mission preferences.') from exc

    def save(self,ship,profile):
        key=profile_key(ship)
        if not isinstance(profile,Preferences):
            raise ValueError('Invalid mission preferences.')
        if self.path is None:
            self.session[key]=profile
            return
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(self.path,timeout=0.5)) as db,db:
                db.execute('CREATE TABLE IF NOT EXISTS preferences (ship TEXT PRIMARY KEY, profile TEXT NOT NULL)')
                db.execute('INSERT OR REPLACE INTO preferences(ship,profile) VALUES(?,?)',
                           (key,json.dumps(dict(supported=profile.supported,preferred=profile.preferred,goal=profile.goal))))
        except (sqlite3.Error,OSError) as exc:
            raise OSError('Cannot save local mission preferences.') from exc


def evidence(records,kind):
    rows=[r for r in records if r.get('kind')==kind]
    profit=profitability(rows)
    success=sum(r.get('outcome')=='Record closed' and r.get('result')=='Successful' for r in rows)
    failure=sum(r.get('outcome')=='Record closed' and r.get('result')=='Failed' for r in rows)
    abandoned=sum(r.get('outcome')=='Abandoned' for r in rows)
    known=success+failure+abandoned
    return dict(kind=kind,net_hour=profit['net_hour'],timed=profit['timed'],
                known=known,success_rate=100*success/known if known else None,records=len(rows))


def recommend(records,profile):
    if not profile.supported:
        return 'No supported professions confirmed. Open Mission preferences for this ship and confirm its capabilities.'
    rows=[evidence(records,k) for k in MISSIONS if k in profile.supported]
    eligible=[r for r in rows if r['timed']>=MIN_SAMPLE and r['known']>=MIN_SAMPLE]
    lines=[f'Goal: {profile.goal}. Ship capabilities and preferences are player-confirmed.']
    if eligible:
        # Prefer positive earnings when optimizing profit; preferred roles break ties or lead when sufficiently documented.
        # Success-rate ranking includes abandoned outcomes, not merely successful returns.
        def rank(r):
            primary=r['net_hour'] if profile.goal==GOALS[0] else r['success_rate']
            secondary=r['success_rate'] if profile.goal==GOALS[0] else r['net_hour']
            return (primary,secondary,r['kind'] in profile.preferred,r['timed'],r['known'])
        candidates=sorted(eligible,key=rank,reverse=True)
        preferred=[r for r in candidates if r['kind'] in profile.preferred]
        # Do not prefer an observed loss over a positive alternative in profit mode.
        if profile.goal==GOALS[0] and candidates[0]['net_hour']>0:
            preferred=[r for r in preferred if r['net_hour']>0]
        best=(preferred or candidates)[0]
        if profile.goal==GOALS[0] and best['net_hour']<=0:
            lines.append('No supported profession with positive observed hourly profit. Review the costs before choosing.')
        else:
            lines.append(f"Historical candidate: {best['kind']}. "
                         + ('Selected from preferred professions. ' if preferred else 'Selected by your goal. ')
                         + 'Verify equipment, mission availability and preflight in game.')
    else:
        lines.append(f'Insufficient comparable history to rank supported professions. Need at least {MIN_SAMPLE} timed financial records and {MIN_SAMPLE} known outcomes per profession.')
    for r in rows:
        rate=money(r['net_hour'])+'/h' if r['net_hour'] is not None else 'unknown'
        lines.append(f"{r['kind']}{' (preferred)' if r['kind'] in profile.preferred else ''}: "
                     f"net {rate}, success {percentage(r['success_rate'])}, "
                     f"{r['timed']} timed financial records, {r['known']} known outcomes.")
    lines.append('Success denominator includes explicit failures and abandonments; unknown outcomes are excluded. Historical rates exclude preparation and turnaround and do not guarantee earnings.')
    return '\n'.join(lines)


def store_for(ledger):
    if getattr(ledger,'mission_preferences',None) is None:
        path=ledger.path.with_name('mission-preferences.sqlite3') if ledger.path is not None else None
        ledger.mission_preferences=PreferenceStore(path)
    return ledger.mission_preferences


def recommendation_report(owner,ledger,now,private=False):
    if private:
        return 'Personalized mission recommendations unavailable in private mode.'
    ship=owner.hud_history.ship
    if not ship:
        return 'Select a named ship and confirm its mission capabilities first.'
    if ledger.active:
        return 'A mission record is active. Close or abandon it before choosing the next mission.'
    try:
        profile=store_for(ledger).load(ship)
        from .installed_loadout import load
        from .mission_gear import review
        row, gaps = load(ledger, ship)
        notes = review(getattr(owner, 'kb', None), ship, profile.supported, row, gaps)
        available = tuple(role for role in profile.supported if role not in gaps)
        preferred = tuple(role for role in profile.preferred if role in available)
        if profile.supported and not available:
            report = 'No recommendation. All supported professions have missing equipment.'
        else:
            report = recommend(ledger.records(ship), Preferences(available, preferred, profile.goal))
        report = '\n'.join([*notes, report])
    except (OSError,ValueError) as exc:
        return str(exc)
    store=owner.manual_awareness
    warnings=store.warnings(now)
    missing=[label for key,label in LABELS.items() if key not in store.fresh(now)]
    lines=[ship+' mission recommendations.']
    if warnings:
        lines.append('Review current warnings first: '+store.message(warnings[0],now))
        if len(warnings)>1:
            lines.append(f'{len(warnings)-1} additional warnings; review ship status.')
    if missing:
        lines.append('Unknown or expired readings: '+', '.join(missing)+'.')
    lines.append(report)
    return '\n'.join(lines)
