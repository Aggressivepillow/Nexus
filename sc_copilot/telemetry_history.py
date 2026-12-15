"""Opt-in local experimental observations; no raw frames, identities or inferred trips."""
import math
import re
import time

LIMIT=10000
FIELDS=('ship_class','shield_pct','hull_pct')


def exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='telemetry_history'").fetchone() is not None


class History:
    def __init__(self,kb):
        self.kb=kb

    def record(self,digest,values,*,received=None):
        if not isinstance(digest,str) or not re.fullmatch(r'[a-f0-9]{64}',digest):raise ValueError('Invalid descriptor digest.')
        if not isinstance(values,dict) or not values or not set(values)<=set(FIELDS):raise ValueError('Invalid observation fields.')
        received=time.time() if received is None else received
        if type(received) not in (float,int) or not math.isfinite(received) or received<0:raise ValueError('Invalid receipt time.')
        ship=values.get('ship_class')
        if 'ship_class' in values and (not isinstance(ship,str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,100}',ship)):raise ValueError('Invalid ship identifier.')
        for key in ('shield_pct','hull_pct'):
            if key in values and (type(values[key]) not in (float,int) or not math.isfinite(values[key]) or not 0<=values[key]<=100):raise ValueError('Invalid percentage.')
        with self.kb.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS telemetry_history (id INTEGER PRIMARY KEY, received REAL NOT NULL, descriptor TEXT NOT NULL, ship TEXT, shield REAL, hull REAL)')
            db.execute('INSERT INTO telemetry_history(received,descriptor,ship,shield,hull) VALUES(?,?,?,?,?)',(received,digest,ship,values.get('shield_pct'),values.get('hull_pct')))
            db.execute('DELETE FROM telemetry_history WHERE id <= COALESCE((SELECT id FROM telemetry_history ORDER BY id DESC LIMIT 1 OFFSET ?),-1)',(LIMIT,))

    def review(self):
        with self.kb.connect() as db:
            if not exists(db):return 'No recorded experimental observations. Recording is opt-in.'
            rows=db.execute('SELECT received,descriptor,ship,shield,hull FROM telemetry_history ORDER BY id DESC LIMIT ?',(LIMIT,)).fetchall()
        if not rows:return 'No recorded experimental observations.'
        groups={}
        for received,digest,ship,shield,hull in rows:
            key=(digest,ship)
            group=groups.setdefault(key,[0,[],[]])
            group[0]+=1
            if shield is not None:group[1].append(shield)
            if hull is not None:group[2].append(hull)
        lines=[f'Experimental history: {len(rows)} retained observations, {len(groups)} descriptor/ship groups. Local receipt times; not confirmed game state. No interpolation or cross-group comparison.']
        for (digest,ship),(count,shields,hulls) in sorted(groups.items(),key=lambda item:(-item[1][0],item[0][0],item[0][1] or ''))[:20]:
            lines.append(f'{ship or "Unknown ship"} | descriptor {digest} | {count} frames')
            for label,values in [('Shield %',shields),('Hull %',hulls)]:
                lines.append(f'  {label}: min {min(values):g}, max {max(values):g}, present {len(values)}/{count}' if values else f'  {label}: unknown')
        if len(groups)>20:lines.append(f'{len(groups)-20} additional groups omitted.')
        return '\n'.join(lines)

    def recent_assessment(self):
        """Summarize the latest contiguous recorded segment, not a confirmed game session."""
        from .condition_events import THRESHOLDS
        with self.kb.connect() as db:
            if not exists(db):return 'No recorded experimental observations.'
            rows=db.execute('SELECT received,descriptor,ship,shield,hull FROM telemetry_history ORDER BY id DESC LIMIT 601').fetchall()
        if not rows:return 'No recorded experimental observations.'
        latest=rows[0]
        if latest[2] is None:return 'Latest recorded ship class unknown; segment assessment unavailable.'
        segment=[latest]
        for row in rows[1:600]:
            gap=segment[-1][0]-row[0]
            if row[1:3]!=latest[1:3] or not 0<gap<=30:break
            segment.append(row)
        lines=[f'Latest recorded segment: {latest[2]} | {len(segment)} observations | {latest[0]-segment[-1][0]:.0f}s between receipts.',
               'Historical opt-in data; not a confirmed session, trip or unique vehicle.']
        for index,field in ((3,'shield_pct'),(4,'hull_pct')):
            vals=[row[index] for row in segment if row[index] is not None]
            low=sum(v<=THRESHOLDS[field] for v in vals)
            if vals:
                lines.append(f'{field}: minimum {min(vals):g}%, maximum {max(vals):g}%; {low}/{len(vals)} observed readings at/below advisory threshold; coverage {len(vals)}/{len(segment)}.')
            else:lines.append(field+': unknown.')
        if len(segment)==600:lines.append('Segment review capped at 600 observations.')
        lines.append('No inferred duration below threshold, damage cause, performance score or current condition.')
        return '\n'.join(lines)

    def clear(self):
        with self.kb.connect() as db:
            if not exists(db):return 'No experimental history to clear.'
            db.execute('PRAGMA secure_delete=ON')
            count=db.execute('DELETE FROM telemetry_history').rowcount
        return f'Cleared {count} local experimental observations. Existing backups are not changed.'
