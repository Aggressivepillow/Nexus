"""Knowledge-base facts for the contract the player tracks, from the official telemetry's tracked contract.

Mission records come from the Star Citizen Wiki API (/api/missions): uuid, title, mission_giver, reward_min/max,
reward_currency, reputation_gained, has_chain, has_prerequisites, once_only, illegal, max_crime_stat,
fail_if_became_criminal and time_to_complete_minutes. The game's contract_id is matched to the uuid first, then
the title (and giver) is matched. Telemetry ids and titles are local data, so nothing leaves this computer.
"""
import json
import math

def missions(kb):
    with kb.connect() as db:
        for (body,) in db.execute("SELECT body FROM records WHERE category='missions'"):
            try:row=json.loads(body)
            except ValueError:continue
            if isinstance(row,dict):yield row

def find(kb,contract_id=None,title=None,giver=None):
    """(record, how) for the tracked contract, or (None, reason)."""
    by_title=[]
    want_id=contract_id.casefold() if isinstance(contract_id,str) and contract_id.strip() else None
    want_title=' '.join(title.split()).casefold() if isinstance(title,str) and title.strip() else None
    for row in missions(kb):
        if want_id and isinstance(row.get('uuid'),str) and row['uuid'].casefold()==want_id:return row,'contract id'
        if want_title and isinstance(row.get('title'),str) and ' '.join(row['title'].split()).casefold()==want_title:by_title.append(row)
    if giver and len(by_title)>1:
        narrowed=[r for r in by_title if isinstance(r.get('mission_giver'),str) and r['mission_giver'].casefold()==giver.casefold()]
        if narrowed:by_title=narrowed
    if len(by_title)==1:return by_title[0],'title'
    if by_title:return None,f'{len(by_title)} missions share this title; facts not shown to avoid mixing variants.'
    return None,'Not in the knowledge base (refresh missions, or the contract is generated).'

def money(value):
    return f'{value:,.0f}' if type(value) in (int,float) and math.isfinite(value) and value>0 else None

def facts(row,values):
    lines=[]
    low,high=money(row.get('reward_min')),money(row.get('reward_max'))
    currency=row.get('reward_currency') if isinstance(row.get('reward_currency'),str) else 'UEC'
    if low and high and high!=low:lines.append(f'Reward {low} to {high} {currency}.')
    elif low or high:lines.append(f'Reward {low or high} {currency}.')
    rep=row.get('reputation_gained')
    if isinstance(rep,list):
        gains=[f'{g["amount"]:+,} with {g["faction"]}' for g in rep[:4] if isinstance(g,dict) and type(g.get('amount')) is int and isinstance(g.get('faction'),str)]
        if gains:lines.append('Reputation '+', '.join(gains)+'.')
    flags=[label for key,label in (('illegal','illegal'),('has_chain','part of a chain'),('has_prerequisites','has prerequisites'),('once_only','one time only')) if row.get(key) is True]
    if flags:lines.append('This contract is '+', '.join(flags)+'.')
    minutes=row.get('time_to_complete_minutes')
    if type(minutes) in (int,float) and math.isfinite(minutes) and minutes>0:lines.append(f'Typical time to complete: {minutes:.0f} min.')
    crime=values.get('crime_stat')
    if type(crime) is int:
        if row.get('fail_if_became_criminal') is True and crime>0:lines.append(f'Warning: this contract fails if you become a criminal, and your CrimeStat is {crime}.')
        limit=row.get('max_crime_stat')
        if type(limit) is int and crime>limit:lines.append(f'Warning: CrimeStat {crime} is above this contract\'s limit of {limit}.')
    return lines

def report(kb,values):
    """Lines about the tracked contract, or [] when no contract is tracked."""
    title=values.get('contract_title')
    if not title:return []
    row,how=find(kb,values.get('contract_id'),title,values.get('contract_giver'))
    if row is None:return ['Contract facts: '+how]
    return [f'Contract facts (knowledge base, matched by {how}):']+(facts(row,values) or ['No reward or reputation data in the record.'])+['Knowledge-base values can lag the live game; the in-game contract is authoritative.']
