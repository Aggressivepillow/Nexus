"""Bounded notification policy for declared in-game records."""
PRIORITY={'threat':0,'condition':1,'availability':2,'claim':3,'expedition':4,'mission':5,'survey':6}
MAX_VISIBLE=40

def prioritized(notices):
    return dict(sorted(notices.items(),key=lambda item:(PRIORITY.get(item[0].partition(':')[0],99),item[0])))

def fresh_notices(notices,seen):
    ordered=prioritized({k:v for k,v in notices.items() if isinstance(k,str) and isinstance(v,str)})
    fresh=[v[:400] for k,v in ordered.items() if k not in seen]
    return fresh[:MAX_VISIBLE],set(ordered),max(0,len(fresh)-MAX_VISIBLE)

SPEECH_COOLDOWN_SECONDS=30
URGENT_GAP_SECONDS=8   # Urgent safety callouts may cut ahead of the cooldown, but never back to back.

def may_speak(*,enabled,visible,busy,recording,transcribing,wake,conversation,speech,dialogue,draft=False,cooldown=False):
    return enabled and visible and not any((busy,recording,transcribing,wake,conversation,speech,dialogue,draft,cooldown))


class NoticeSpeechGate:
    """Shared monotonic admission budget for all unsolicited notification audio.

    Text delivery is independent. Suppressed audio is intentionally not queued,
    so stale notices cannot interrupt a later conversation.
    """
    def __init__(self):
        self.next_allowed=None;self.last=None

    def admit(self,now,urgent=False,**conditions):
        """urgent: a safety callout (missile, failing shields, critical fuel) that skips the cooldown after URGENT_GAP_SECONDS.
        Every other condition (speech, recording, conversation, ...) still applies."""
        import math
        if not math.isfinite(now):return False
        cooldown=self.next_allowed is not None and now<self.next_allowed
        if cooldown and urgent is True and self.last is not None and now-self.last>=URGENT_GAP_SECONDS:cooldown=False
        if not may_speak(**conditions,cooldown=cooldown):return False
        self.next_allowed=now+SPEECH_COOLDOWN_SECONDS;self.last=now
        return True

def spoken_summary(messages,omitted=0):
    if not messages:return ''
    extra=len(messages)-1+omitted
    return messages[0]+(f' {extra} additional local reminders; review the text output and your records.' if extra else '')
