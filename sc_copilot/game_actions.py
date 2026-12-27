"""Player-confirmed game actions through CIG's official telemetry action API.

Rules (owner decisions 2026-12-18 and 2026-12-19, CIG Developer Terms section 4 and the SDK acceptable-use note):
- Only actions that the running game lists in ListTriggerableActions. Since 2026-12-19 that includes combat,
  targeting and destructive ids (the owner unblocked them); they get the same single-use confirmation as the rest.
- Each action starts from a deliberate player input (typed command, voice phrase or button). One input sends at
  most one action, except that one sentence may name up to 3 (owner decision 2026-12-20, Window.send_chain: all or
  nothing, each through the rate limits, never a RISKY one). Since 2026-12-20 (owner decision) actions run straight from that input, except RISKY ids
  (self-destruct, eject, emergency exit, jettison), which always need a second, separate confirmation, as does anything the local model picked.
  The player can choose 'all' (always confirm) or 'never' in Settings (needs_confirmation). Proposals expire.
- No loops, timers, macros, sequences or telemetry-driven triggers. The local model may only pick one id from the
  allowed list to create a proposal (origin 'model', action_intent.model_pick); it can never confirm or send.
"""
import json
import math
import re
import secrets
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

ACTION_NAME=re.compile(r'[a-z][a-z0-9_]{0,79}\Z')
CONFIRM_PHRASES=('confirm action','confirm game action')
CANCEL_PHRASES=('cancel action','cancel game action')
PROPOSAL_TTL=15.0
MIN_INTERVAL=1.0        # Per action, stricter than the game's 200 ms limit.
WINDOW=60.0
WINDOW_LIMIT=10         # Actions per minute across all actions.
MAX_BINDINGS=100
# Defaults only for action ids that CIG's own SDK docs or samples name. Others are bound by the player.
DEFAULT_BINDINGS={
    'toggle landing gear':'v_toggle_landing_system',
    'lower landing gear':'v_deploy_landing_system',
    'extend landing gear':'v_deploy_landing_system',
    'activate scanner ping':'v_invoke_ping',
    'scanner ping':'v_invoke_ping',
    'reset g meter':'v_ifcs_reset_gmeter_max',
}


def blocked(name):
    """True for malformed action ids. Combat and destructive ids are allowed (owner decision 2026-12-19)."""
    return not isinstance(name,str) or not ACTION_NAME.fullmatch(name)


def normalized(text):
    if not isinstance(text,str) or len(text)>200 or any(ord(c)<32 for c in text):return ''
    return ' '.join(text.strip().casefold().rstrip('.?!').split())


def allowed_actions(catalog):
    """The game's list minus malformed ids."""
    return tuple(a for a in catalog if not blocked(a.name))


def clean_bindings(raw):
    """Phrase -> action id. Invalid entries are dropped."""
    if not isinstance(raw,dict):return {}
    result={}
    for phrase,name in list(raw.items())[:MAX_BINDINGS]:
        phrase=normalized(phrase)
        if not phrase or len(phrase)>80 or phrase in CONFIRM_PHRASES+CANCEL_PHRASES or phrase.startswith('/'):continue
        if blocked(name):continue
        result[phrase]=name
    return result


def bindings_path():
    from .core import DATA
    return Path(DATA)/'game-action-bindings.json'


def load_bindings(path=None):
    path=Path(path or bindings_path())
    try:
        with path.open('rb') as stream:raw=stream.read(65537)
    except OSError:return dict(DEFAULT_BINDINGS)
    if len(raw)>65536:return dict(DEFAULT_BINDINGS)
    try:
        from .core import strict_small_json
        data=strict_small_json(raw.decode('utf-8'))
    except (ValueError,UnicodeDecodeError):return dict(DEFAULT_BINDINGS)
    return clean_bindings(data.get('bindings') if isinstance(data,dict) and data.get('format')=='nexus-action-bindings-v1' else None)


def save_bindings(bindings,path=None):
    from .safe_store import write
    write(path or bindings_path(),json.dumps({'format':'nexus-action-bindings-v1','bindings':clean_bindings(bindings)},indent=1,sort_keys=True),format='nexus-action-bindings-v1')


@dataclass(frozen=True)
class Proposal:
    token:str
    action:str
    category:str
    hold_ms:int
    origin:str
    created:float
    def describe(self):
        hold=f', held for {self.hold_ms/1000:g} s' if self.hold_ms else ''
        picked='The local AI picked this from the game\'s action list; check it is what you meant. ' if self.origin=='model' else ''
        return picked+f'Pending game action: {self.action} ({self.category or "uncategorised"}{hold}). Say "confirm action" or press Confirm within {PROPOSAL_TTL:g} seconds. Say "cancel action" to drop it.'


class Gate:
    """At most one pending proposal; single-use confirmation; client-side rate limits."""
    def __init__(self,clock=time.monotonic):
        self.clock=clock;self.pending=None;self.last={};self.sent=deque()

    def propose(self,action,*,hold_ms=0,origin='typed'):
        if blocked(action.name):raise ValueError('Not a valid game action id.')
        if type(hold_ms) is not int or not 0<=hold_ms<=10000:raise ValueError('Hold must be 0 to 10000 ms.')
        if hold_ms and not action.holdable:raise ValueError('The game does not allow holding this action.')
        if origin not in ('typed','voice','button','model'):raise ValueError('Unknown input origin.')
        # A new proposal replaces the old one; nothing queues.
        self.pending=Proposal(secrets.token_hex(8),action.name,action.category,hold_ms,origin,self.clock())
        return self.pending

    def reserve_chain(self,actions,origin):
        # Trial reservations include earlier steps, so duplicates and quota overruns reject the entire request.
        if not 2<=len(actions)<=3:raise ValueError('Expected two or three actions. Nothing sent.')
        trial=Gate(self.clock)
        trial.last=self.last.copy()
        trial.sent=self.sent.copy()
        proposals=[]
        for action in actions:
            trial.propose(action,origin=origin)
            proposals.append(trial.confirm())
        self.pending=None
        self.last,self.sent=trial.last,trial.sent
        return proposals

    def cancel(self):
        had=self.pending is not None;self.pending=None;return had

    def confirm(self,token=None):
        """Consume the pending proposal. token (from the button) must match when given."""
        proposal,self.pending=self.pending,None
        now=self.clock()
        if proposal is None:raise LookupError('No pending game action to confirm.')
        if token is not None and token!=proposal.token:raise LookupError('That confirmation is for an older action. Nothing sent.')
        if not 0<=now-proposal.created<=PROPOSAL_TTL:raise TimeoutError('The pending action expired. Nothing sent.')
        while self.sent and now-self.sent[0]>WINDOW:self.sent.popleft()
        if len(self.sent)>=WINDOW_LIMIT:raise PermissionError('Action limit reached (10 per minute). Nothing sent.')
        if now-self.last.get(proposal.action,-math.inf)<MIN_INTERVAL:raise PermissionError('Same action sent less than a second ago. Nothing sent.')
        self.last[proposal.action]=now;self.sent.append(now)
        return proposal


# Ids that can't be undone in the game. They always wait for "confirm action", in every mode, and are only matched by
# the player's explicit words (action_intent.EXPLICIT). 2026-12-21: "open the cargo" jettisoned and "stop eject" ejected.
RISKY=re.compile(r'(?:^|_)(?:destruct|selfdestruct|eject|ejection|emergency_exit|jettison)(?:_|$)')
CONFIRM_MODES=('risky','all','never')


def destructive(name):
    """An action the game can't undo, or a name that isn't one."""
    return not isinstance(name,str) or bool(RISKY.search(name))


# Ids an AI guess never fires by itself: firing on the wrong guess can't be taken back either (a crime, a lost missile).
GUESS_ASKS=re.compile(r'(?:^|_)(?:attack\d*|fire|missiles?|bombs?|torpedo(?:es)?)(?:_|$)')


def needs_confirmation(name,mode='risky',origin='typed',picks=False):
    """Whether a requested action must wait for "confirm action". Destructive ids always do. An id the local model picked does unless
    the player lets its picks run (owner decision 2026-12-26), and weapon fire picked by the model still does."""
    if destructive(name) or mode=='all' or mode not in CONFIRM_MODES:return True
    return origin=='model' and (not picks or bool(GUESS_ASKS.search(name)))


HOLD=re.compile(r'^(?P<name>[a-z][a-z0-9_]{0,79})(?:\s+hold\s+(?P<ms>\d{1,5})\s*ms)?$')


def parse(text,catalog,bindings):
    """Recognise a player's action request. Returns ('confirm'|'cancel'|'list',None) or ('propose',(Action,hold_ms)),
    ('refuse',message) or None when the text is not an action request."""
    phrase=normalized(text)
    if not phrase:return None
    if phrase in CONFIRM_PHRASES:return 'confirm',None
    if phrase in CANCEL_PHRASES:return 'cancel',None
    if phrase in ('/actions','list game actions'):return 'list',None
    from .ship_state import asks
    if asks(text):return None   # "landing gear up?" asks; only "landing gear up" is the bound command
    by_name={a.name:a for a in catalog}
    if phrase.startswith('/action '):
        match=HOLD.fullmatch(phrase[8:].strip())
        if not match:return 'refuse','Usage: /action <action_id> [hold <ms> ms]. Use /actions to list what the game allows.'
        name=match['name'];hold=int(match['ms'] or 0)
    elif phrase in bindings:
        name=bindings[phrase];hold=0
    else:return None
    if blocked(name):return 'refuse','Not a valid game action id. Use /actions to list what the game offers.'
    if not by_name:return 'refuse','Nexus has no game action list yet. It loads when telemetry connects with Game Telemetry Actions on; or use /actions.'
    if name not in by_name:return 'refuse',f'The game is not offering {name} right now. Connect telemetry with actions enabled, then use /actions.'
    if hold and not by_name[name].holdable:return 'refuse','The game does not allow holding this action.'
    if hold>10000:return 'refuse','Hold must be 10000 ms or less.'
    return 'propose',(by_name[name],hold)


def catalog_report(catalog):
    allowed=allowed_actions(catalog);refused=len(catalog)-len(allowed)
    if not catalog:return 'The game listed no triggerable actions. Set Game Telemetry Actions to Yes in the game options.'
    groups={}
    for a in allowed:groups.setdefault(a.category or 'other',[]).append(a.name+(' (holdable)' if a.holdable else ''))
    lines=[f'Game actions offered by the game: {len(catalog)}. Nexus allows {len(allowed)}'+(f'; {refused} refused as malformed.' if refused else '.')]
    for category in sorted(groups):lines.append(category+': '+', '.join(sorted(groups[category])))
    refused_ids=sorted({a.name for a in catalog}-{a.name for a in allowed})
    if refused_ids:lines.append('Refused (malformed id): '+', '.join(refused_ids))
    lines.append('Use /action <action_id> or a bound voice phrase. Self-destruct, eject, emergency exit and jettison always wait for "confirm action".')
    return '\n'.join(lines)
