"""Summaries of explicit player reports. Missing amounts are not zero."""
from datetime import datetime

OUTCOMES = ('Unknown', 'Successful', 'Failed')
MAX_AMOUNT = 10**12


def parse_amount(text):
    text = text.strip()
    if not text:
        return None
    if not text.isascii() or not text.isdecimal() or len(text)>13 or int(text)>MAX_AMOUNT:
        raise ValueError('Enter a whole aUEC amount from 0 to 1 trillion, or leave blank for unknown.')
    return int(text)


def update_finances(mission, revenue, expenses, outcome):
    revenue, expenses = parse_amount(revenue), parse_amount(expenses)
    if outcome not in OUTCOMES:
        raise ValueError('Choose a listed mission outcome.')
    mission.revenue, mission.expenses, mission.result = revenue, expenses, outcome


def money(value):
    return 'Unknown' if value is None else f'{value:,} aUEC'


def finance_summary(mission):
    net = None if mission.revenue is None or mission.expenses is None else mission.revenue-mission.expenses
    return f'Manual mission totals: revenue {money(mission.revenue)}, expenses {money(mission.expenses)}, net {money(net)}. Reported outcome: {mission.result}.'


def duration(record):
    if 'duration_seconds' in record:
        value = record['duration_seconds']
        return value if type(value) is int and value>=0 else None
    # Legacy records: timestamps are player-reported, not actual flight telemetry.
    try:
        seconds = (datetime.fromisoformat(record['arrived'])-datetime.fromisoformat(record['departed'])).total_seconds()
        return round(seconds) if seconds>=0 else None
    except (KeyError,ValueError,TypeError,OverflowError):
        return None


def valid_amount(value):
    return type(value) is int and 0<=value<=MAX_AMOUNT


def coverage(records, field, total):
    eligible = [r for r in records if type(r.get(total)) is int and r[total]>0
                and isinstance(r.get(field),(list,tuple)) and len(r[field])<=r[total]]
    denominator = sum(r[total] for r in eligible)
    return (100*sum(len(r[field]) for r in eligible)/denominator) if denominator else None


def percentage(value):
    return 'Unknown' if value is None else f'{value:.1f}%'


def summarize(records):
    if not records:
        return 'No mission records for this ship.'
    departed = [r for r in records if r.get('departed')]
    arrived = [r for r in departed if r.get('arrived')]
    abandoned = sum(r.get('outcome')=='Abandoned' for r in records)
    closed = [r for r in records if r.get('outcome')=='Record closed']
    success = sum(r.get('result')=='Successful' for r in closed)
    failure = sum(r.get('result')=='Failed' for r in closed)
    unknown = len(closed)-success-failure
    durations = [d for r in arrived if (d:=duration(r)) is not None]
    paired = [r for r in records if valid_amount(r.get('revenue')) and valid_amount(r.get('expenses'))]
    revenue = sum(r['revenue'] for r in paired)
    expenses = sum(r['expenses'] for r in paired)
    prep = coverage(departed,'departure_checks','preflight_total')
    post = coverage(arrived,'postflight_checks','postflight_total')
    recent = coverage(departed[:5],'departure_checks','preflight_total')
    prior = coverage(departed[5:10],'departure_checks','preflight_total')
    lines = [f'{len(records)} archived or session records. {len(closed)} closed; {abandoned} abandoned.',
             f'Explicit outcomes among closed records: {success} successful, {failure} failed, {unknown} unknown.',
             f'Success rate among reported success/failure: {percentage(100*success/(success+failure) if success+failure else None)}.',
             f'Average reported departure-to-arrival duration: {round(sum(durations)/len(durations)/60,1)} minutes ({len(durations)} records).' if durations else 'Duration unknown; no valid departure-to-arrival pairs.',
             f'Preparation completion at departure: {percentage(prep)}. Turnaround review after arrival: {percentage(post)}.',
             f'Latest five departures: {percentage(recent)}; preceding five: {percentage(prior)}.',
             f'Financial coverage: {len(paired)} of {len(records)} records with both totals.',
             f'Paired totals: revenue {money(revenue)}, expenses {money(expenses)}, net {money(revenue-expenses)}.' if paired else 'Net unknown; no complete financial totals.',
             'All values are player-reported. Missing data is excluded; record closure does not establish success.']
    return '\n'.join(lines)
