"""Select one spoken notice per batch; visual notices remain intact."""

def select_voice(*,combat=(),travel=(),survival=(),engineering=(),fuel=(),assessment='',events=()):
    candidates=[]
    def add(priority,message):
        if isinstance(message,str) and message.strip():
            candidates.append((priority,message))
    for message in survival:
        add(0,message)
    for severity,message in combat:
        # Missile, shield-face and engagement-end callouts outrank engineering lights for the same warning.
        if severity==2:
            add(1,message)
    for severity,message in engineering:
        if severity==2:
            add(1,message)
        elif severity==1:
            add(5,message)
    for severity,message in travel:
        # Quantum fuel shortfall and CrimeStat rises are worth hearing; arrivals and law changes only when nothing else is.
        if severity==2:
            add(2,message)
        elif severity==1:
            add(6,message)
    for message in fuel:
        if not isinstance(message,str):
            continue
        add(2 if '(critical).' in message else 4,message)
    add(3,assessment)
    for event in events:
        if event.kind in ('decrease','low crossing'):
            add(4,event.describe())
    if not candidates:
        return None
    return min(candidates,key=lambda item:item[0])[1]
