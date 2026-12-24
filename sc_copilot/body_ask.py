"""Questions about the player's own body, on foot or seated (owner report 2026-12-23: "it doesn't have the information").

Answered without the model from the same readings the Command deck shows (health, oxygen, food, water, temperature) and
from the injuries the game log reported since Nexus started. The telemetry has no injuries per body part and nothing
about what the player carries, so neither is ever guessed. Treatment advice is only what field_notes records. Read-only.
"""
import math
import re
from .game_actions import normalized

PART=r'(?:head|torso|chest|(?:left |right )?(?:arm|leg))'
TAIL=r"(?: (?:right now|now|at the moment|currently|or not|again|level|levels|status|doing|at))*"
TOPICS=tuple((name,re.compile(r'(?:'+pattern+r')'+TAIL)) for name,pattern in (
    ('injury',r"(?:give me (?:an? )?)?injury report|which (?:body )?parts? (?:is|are) (?:hurt|injured)|am i (?:hurt|injured|wounded|bleeding)|(?:do i have|have i got) (?:any |an )?injur(?:y|ies)|what(?:'s| is| are) my injur(?:y|ies)|where am i (?:hurt|injured)"
              r"|what(?:'s| is) wrong with (?:me|my "+PART+r")|how(?:'s| is| are) my (?:injur(?:y|ies)|"+PART+r"s?)|is my "+PART+r" (?:hurt|injured|broken|ok|okay)"
              r"|(?:what (?:should|can|do) i do about|how (?:do|can) i (?:fix|heal|treat)) (?:my |this |the )?(?:injur(?:y|ies)|"+PART+r"s?)|how do i (?:fix|heal|treat) (?:myself|this)"),
    ('health',r"(?:what(?:'s| is)|how(?:'s| is)) my health|how much health (?:do i have|have i got)(?: left)?|am i (?:ok|okay|alright|healthy|dying)"),
    ('hunger',r"am i (?:hungry|starving)|how hungry am i|(?:what(?:'s| is)|how(?:'s| is)) my (?:hunger|food)|do i need (?:to eat|food)"),
    ('thirst',r"am i (?:thirsty|dehydrated)|how thirsty am i|(?:what(?:'s| is)|how(?:'s| is)) my (?:thirst|water|hydration)|do i need (?:to drink|water)"),
    ('oxygen',r"(?:what(?:'s| is)|how(?:'s| is)) my (?:oxygen|o2|air)|how much (?:oxygen|o2|air) (?:do i have|have i got)(?: left)?"),
    ('helmet',r"can i (?:breathe (?:here|out here)|take (?:my |the )?helmet off|take off my helmet)|is (?:the air|it) (?:safe to )?breath(?:e|able)(?: here)?"),
    ('vitals',r"(?:what(?:'s| is| are)|how(?:'s| is| are)) my vitals|(?:check|read me) my vitals|how(?:'s| is) my (?:body|character)")))
GAUGES=(('health','Health'),('oxygen','Oxygen'),('hunger','Food'),('thirst','Water'))
NOTE='A medpen helps your health but won\'t fix the injury.'


def parse(text):
    """The topic of a question about the player's body, or None. Pure."""
    from .voice_request import folded
    from .ship_state import ASK,UNSURE
    if not isinstance(text,str) or len(text)>160:return None
    phrase,_=folded(text)
    if lead:=(UNSURE.match(phrase) or ASK.match(phrase)):phrase=phrase[lead.end():]
    for name,pattern in TOPICS:
        if pattern.fullmatch(phrase):return name
    return None


def percent(values,gauge):
    level,top=values.get(f'actor_{gauge}_current'),values.get(f'actor_{gauge}_max')
    if not all(type(v) in (int,float) and math.isfinite(v) for v in (level,top)) or top<=0 or level<0:return None
    return min(100,100*level/top)


def ago(seconds):
    minutes=int(seconds//60)
    return 'just now' if minutes<1 else 'a minute ago' if minutes==1 else f'{minutes} minutes ago'


def latest(hurts):
    """The newest report for each body part, in the order the parts were first hurt."""
    return [(part,*rest) for part,rest in {part:(severity,tier,seen) for part,severity,tier,seen in hurts}.items()]


def injuries(hurts,now):
    """One sentence per body part, the newest report for it. hurts: (part, severity, tier, time) in the order seen."""
    out=[]
    for part,severity,tier,seen in latest(hurts):
        bed=f' It needs a tier {tier} medical bed'+(' or better.' if tier>1 else '.') if tier else ' It needs a medical bed.'
        start=f'Your {part} has a {severity} injury' if part else f'{severity.capitalize()} injury'
        out.append(f'{start}, reported {ago(now-seen)}.'+bed)
    return out


def readings(values,wanted=GAUGES):
    parts=[f'{label} {value:.0f} percent' for gauge,label in wanted if (value:=percent(values,gauge)) is not None]
    return ', '.join(parts)+'.' if parts else ''


def reply(topic,values,fresh,hurts=(),now=0.0,*,log=True,status='not connected'):
    """A short spoken answer. log: whether the game log (the only source of injuries) is being read."""
    values=values if fresh and values else {}
    hurt=injuries(hurts,now)
    heard=(' '.join(hurt)+' '+NOTE+' I can\'t tell whether it has been treated since.' if hurt else
           'The game log hasn\'t reported an injury since I started.' if log else 'I only hear about injuries from the game log, and it isn\'t being read.')
    if topic=='injury':
        health=readings(values,GAUGES[:1])
        return heard+(' '+health if health else '')
    if not values:return f'I have no live telemetry right now ({str(status).strip().rstrip(".")}), so I can\'t read that.'+(' '+heard if hurt else '')
    if topic=='helmet':
        air=values.get('environment_breathable')
        return 'The game isn\'t reporting the air here.' if type(air) is not bool else 'Yes, the air here is breathable.' if air else 'No, keep your helmet on. The air here isn\'t breathable.'
    if topic=='vitals':
        said=readings(values)
        return (said+(' '+heard if hurt else '')) if said else 'The game isn\'t reporting your vitals right now.'
    label=dict(GAUGES)[topic];value=percent(values,topic)
    if value is None:return f'The game isn\'t reporting your {label.lower()} right now.'
    said=f'{label} {value:.0f} percent.'
    if topic=='health':
        if value<75:said+=' Use a medpen if you have one. I can\'t see what you\'re carrying.'
        if hurt:said+=' '+' '.join(hurt)
    elif topic in ('hunger','thirst') and value<20:said+=' '+('Eat' if topic=='hunger' else 'Drink')+' something soon.'
    return said
