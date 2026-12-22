"""Conversation layer for typed and spoken co-pilot input: replies to Nexus's own questions, multi-part commands,
undo, session notes, recall, recap, grounded cargo answers and one-question follow-ups.

Pure apart from the SessionMemory it is given and read-only database lookups. It never sends anything: game
actions come back as a result for desktop.py to put through game_actions.Gate (rate limits, self-destruct
confirmation), and a hangar write comes back as ('fleet', ship) only after the player said yes.
Results: None | ('reply', text) | ('redo', text) | ('actions', [Action]) | ('undo', Action) | ('recap', text) | ('fleet', ship)
| ('finished', (title, payout))
| ('money', (kind, what, amount, place)): a trade or reward the player said yes to logging (money_log.Keeper.reply)
| ('power', plan): a power_plans plan the player named, or said yes to after a power tip (desktop.run_power_plan).
"""
import re
from .game_actions import normalized
from .session_memory import UNDO,FORGET,WHAT_DID,RECALL,LEAD
from .persona_lines import GOODNIGHT

MAX_PARTS=3
YES=frozenset(('yes','yeah','yep','yup','correct','that\'s right','thats right','affirmative','do it','go ahead','sure','yes please','right','exactly'))
NO=frozenset(('no','nope','nah','negative','never mind','nevermind','forget it','scrap that','wrong'))
SPLIT=re.compile(r'\s*,?\s+(?:and then|and also|then|and|also)\s+|\s*[,;]\s*')
STACK=re.compile(r'\b(?:stack|haul|hauling|cargo|scu|crates?|boxes)\b')
PLAN=re.compile(r'\b(?:how many|how much|fastest|best|most|plan|should i|can i)\b')


def phrase_of(text):
    return LEAD.sub('',normalized(text).replace('’',"'"),count=1) if normalized(text) else ''


def parts(text):
    """Up to MAX_PARTS instructions joined by 'and', 'then' or commas, else None (one instruction or none)."""
    from .action_intent import POLITE,instruction
    phrase=normalized(text)
    if not phrase or len(phrase)>200:return None
    phrase=POLITE.sub('',phrase,count=1)
    pieces=[p.strip() for p in SPLIT.split(phrase) if p.strip()]
    if len(pieces)<2:return None
    if len(pieces)>MAX_PARTS:return 'too_many'
    return pieces if all(instruction(p) is not None for p in pieces) else None


def tip_request(text):
    """'stop' ("stop suggesting that"), 'resume' ("resume tips"), 'forget' ("forget my reputation") or None.
    Handled by desktop.tip_command (anticipation.py mutes, reputation.py forgets)."""
    from .anticipation import STOP,RESUME
    from .reputation import FORGET as FORGET_RANKS
    for phrase in (normalized(text),phrase_of(text)):
        phrase=phrase.rstrip('.!')
        if STOP.match(phrase):return 'stop'
        if RESUME.match(phrase):return 'resume'
        if FORGET_RANKS.match(phrase):return 'forget'
    return None


def kind(memory,text,catalog=()):
    """Which handler would take text, without side effects. Used to let wake-word phrases through the filter."""
    from .clarify import spelled
    phrase=phrase_of(text)
    if not phrase or phrase.startswith('/'):return None
    plain=normalized(text).replace('’',"'")
    if memory.expects() and (plain in YES or plain in NO or phrase in YES or phrase in NO or spelled(text) or memory.pending[0]=='slot'):return 'reply'
    if catalog and parts(text) is not None:return 'multi'
    if UNDO.match(phrase):return 'undo'
    from .combat_coach import switch as coach_switch
    from .reactions import switch as reactions_switch
    from .chatter import switch as chatter_switch
    from .long_memory import kind as memory_kind
    lasting=memory_kind(memory,text) if not FORGET.match(phrase) else None
    if lasting is not None and not tip_request(text):return lasting
    if tip_request(text) or coach_switch(text) is not None or reactions_switch(text) is not None or chatter_switch(text) is not None:return 'tips'
    from .power_plans import request as power_request
    if power_request(text):return 'power'
    if GOODNIGHT.match(phrase):return 'recap'
    if FORGET.match(phrase):return 'forget'   # deletes, so not for uncertain speech
    if WHAT_DID.match(phrase.rstrip('?')) or RECALL.match(phrase.rstrip('?')):return 'recall'
    if spelled(text):return 'spelling'
    from .session_memory import SessionMemory
    probe=SessionMemory()
    if probe.note(text,private=True) is not None:return 'note'
    from .fact_check import CARGO
    if CARGO.match(normalized(text)):return 'cargo'
    return None


def handle(memory,text,*,kb=None,catalog=(),words=None,voice=None,private=False,profile_ship=None,spoken=False):
    from .clarify import spelled,closest,replace_word
    from . import long_memory
    def say(reply,tone='note'):return 'reply',(voice.wrap(reply,tone) if voice is not None else reply)
    phrase=phrase_of(text);plain=normalized(text).replace('’',"'")
    if not phrase and (asked:=long_memory.parse(text)) is not None and asked[0]=='add':return say(long_memory.TOO_LONG)   # longer than a spoken or typed command may be
    if not phrase or plain.startswith('/'):return None
    yes=plain in YES or phrase in YES;no=plain in NO or phrase in NO
    # 1. Answers to Nexus's own last question.
    if memory.expects():
        pending=memory.take()
        what,value=pending[0],pending[1]
        if no:return say('Okay, scrapped. Say it again when you\'re ready.')
        letters=spelled(text)
        if what=='clarify':
            corrected,heard,original=value
            if yes and corrected:return 'redo',corrected
            if letters and heard:
                found=closest(letters,words or {},1)
                return 'redo',replace_word(original,heard,found[0] if found else letters.title())
        elif what in ('remember','forget_all'):
            if yes:return say(long_memory.answer_pending(memory,what,value))
            if long_memory.FORGET_LAST.match(phrase):return say('Okay, I won\'t keep it.')
        elif what=='fleet' and yes:return 'fleet',value
        elif what=='money' and yes:return 'money',value
        elif what=='power' and yes:return 'power',value
        elif what=='slot':
            ship=one_ship(kb,text)
            if ship:memory.ship=None if private else ship;return 'redo',value+f' (I\'m flying the {ship})'
        # Anything else: the question lapses and the text is handled normally below.
    # Power plans by name ("combat power", "power plan travel").
    from .power_plans import request as power_request,describe_plans
    plan=power_request(text)
    if plan=='list':return say(describe_plans(),'status')
    if plan:return 'power',plan
    # 2. Several actions in one sentence.
    if catalog:
        pieces=parts(text)
        if pieces=='too_many':return say(f'That\'s more than {MAX_PARTS} actions at once. Nothing sent; give me up to {MAX_PARTS}.','clarify')
        if pieces:
            from .action_intent import match
            found=[];missing=[]
            for piece in pieces:
                result=match(piece,catalog)
                if result and result[0]=='propose':found.append(result[1])
                else:missing.append(piece)
            if missing:
                got=('I got '+', '.join(a.name.replace('_',' ') for a in found)+' but not ' if found else 'I couldn\'t match ')
                return say(got+' or '.join(f'"{m}"' for m in missing)+'. Nothing sent; say them one at a time.','clarify')
            return 'actions',found
    # 3. Undo and what-did-you-do.
    if UNDO.match(phrase):
        action,why=memory.undo_target(catalog)
        return ('undo',action) if action is not None else say(why,'clarify')
    if GOODNIGHT.match(phrase):return 'recap',memory.recap()
    if FORGET.match(phrase):
        store=memory.lasting;kept=0
        if store is not None:
            try:store.delete(store.recent)   # said this session, so it goes too
            except OSError:return say('I couldn\'t delete that: my memory file is in use. Try again in a moment.')
            kept=len(store.items)
        memory.forget()
        if kept and 'everything' in phrase:
            memory.ask('forget_all',None)
            return say(f'Done for this session. I also remember {kept} thing'+('s' if kept!=1 else '')+' from earlier. Delete '+('those' if kept!=1 else 'that')+' for good too? Say yes or no.','clarify')
        return say('Done. I\'ve forgotten what you told me this session.')
    asked=long_memory.parse(text)
    if asked is not None and asked[0]=='remind':return 'redo',asked[1]
    remembered=long_memory.handle(memory,text,spoken=spoken)
    if remembered is not None:return say(*remembered)
    recalled=long_memory.recall_kind(memory,text) or memory.recall(text)
    if recalled:return say(recalled,'status')
    letters=spelled(text)
    if letters:
        found=closest(letters,words or {})
        return say(f'You spelled {letters}.'+(' Closest names I know: '+', '.join(found)+'.' if found else ' That isn\'t a name in my records.'),'status')
    # 4. Things the player tells Nexus.
    from .player_market import parse as market
    if (market(text) or ('',))[0]=='deal':return None   # "I bought a P4-AR from a player for 12k" is saved as a deal (copilot_route)
    before=long_memory.snapshot(memory)
    # "Remember that I'm junior with Covalex" is a rank, kept by reputation.py like "I'm junior with Covalex".
    noted=memory.note(asked[1] if asked is not None and asked[0]=='add' else text,private=private)
    if noted:
        if not private and noted[0]=='note' and not long_memory.keep_session(memory,before,text,kb=kb,spoken=spoken):
            return say(noted[1]+' I couldn\'t save it for next time, though: my memory file is in use.')
        if noted[0]=='fleet':
            memory.ask('fleet',noted[1])
            return say(f'You know your own hangar better than my records. Add the {noted[1]} to your saved hangar? Say yes or no.')
        if noted[0]=='finished':return noted
        return say(noted[1])
    # 5. Grounded facts and a follow-up question when a plan needs the ship.
    if kb is not None:
        from .fact_check import cargo_answer
        reply=cargo_answer(kb,text,memory.ship or profile_ship)
        if reply:return say(reply,'status')
        if STACK.search(phrase) and PLAN.search(phrase) and not (memory.ship or profile_ship) and not one_ship(kb,text):
            memory.ask('slot',' '.join(str(text).split())[:300])
            return say('Cargo space is the limit there. What ship are you hauling in?','status')
    return None


def one_ship(kb,text):
    if kb is None:return None
    from .intelligence import ship_names
    try:names=ship_names(kb,str(text)[:200],{})
    except Exception:return None
    return names[0] if len(names)==1 else None


def clarify_question(memory,text,words,uncertain=False):
    """Spoken question for words Nexus did not act on; remembers what a "yes" would run."""
    from .clarify import ask,suggestion
    memory.misheard+=1
    question,corrected=ask(text,words,uncertain)
    found=suggestion(text,words)
    heard=found[0] if found else None
    memory.ask('clarify',(corrected,heard,' '.join(str(text).split())[:200]))
    return question
