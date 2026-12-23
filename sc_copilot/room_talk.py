"""Talk that always-on listening picks up but that is meant for somebody else: "what do you want for dinner", "are you in the Gladius?".

Nexus is asked without its name, so any question in the room used to count as one for her. This recognises the plain cases: home
life, and things only another person can answer or do. Saying "Nexus" (or a crew member's name) first skips it, and so does typing.
When unsure it says no, because a question that goes unanswered is worse than an answer nobody asked for. Pure text rules.
"""
import re
from .voice_request import folded

HOME=re.compile(r"\b(?:dinner|lunch|breakfast|pizza|tacos?|groceries|kids?|homework|school|mom|mum|dad(?! jokes?)|wife|husband|girlfriend|boyfriend|grandma|grandpa|babysitter|dog|cat food|laundry|dishes|kitchen|bathroom|garage|"
                r"mower|lawn|grill|driveway|mortgage|refinance|my taxes|tax return|(?:pay|paid|owe|my|the|on) rent|rent(?:'s| is) due|landlord|cars?|(?<!cyclone )trucks?|van(?! guard)|insurance card|we do with (?:all )?this|dentist|my shift|my boss|at work|the office|coworkers?|tv|netflix|movies?|football|the game tonight|"
                r"christmas (?:dinner|tree|shopping|presents?)|ren fair|lottery|charger|birthday|weekend|the house|the roof|the wall|(?:to|from|at) the store|the couch|next door|(?:to )?park(?:ing)? around|(?:doctor|hospital)\b.*\b(?:tomorrow|yesterday|called|appointment|[a-z]+day))\b")
# A question put to another player or to someone in the room. "You" as Nexus stays: "can you tell me", "are you there", "what do you think".
PERSON=(re.compile(r"^(?:hey |yo |bro |dude |man |guys |okay |ok )*(?:are|were) you (?:guys |still |all |already )*(?:in |at |on (?:the|your|a) |flying|coming|going|ready|landing|landed|getting|selling|bringing|done|stuck|playing|buying|near|by the|behind)"),
        re.compile(r"^(?:hey |yo |bro |dude |man |guys |okay |ok )*(?:did|have|had) you (?!seen (?:my|the|our) (?:hull|shields?|fuel|cargo|quantum|balance)\b)(?:guys |ever |already )*(?:give|gave|see|saw|seen|get|got|order|feed|fed|claim|park|sell|sold|take|took|leave|left|call|eat|ate|buy|bought|pay|paid|bring|brought|die|died|land|landed|finish|finished|lose|lost)\b"),
        re.compile(r"^(?:hey |yo |bro |dude |man |guys |okay |ok )*(?:can|could|will|would|wanna|do) (?:you|somebody|someone|anybody|one of you) (?:guys |please |just |wanna |want to )*(?:pick (?:up|me)|grab|bring|trade me|give me (?:a (?:ride|lift|hand|sec|minute)|your|some)|cover|drop (?:me|your|it)|come|follow|drive|call|pass|wait|help me (?:move|carry|with the (?!cargo|ship|hull|shields?|fuel|contract|mission|loadout|trade|quantum))|hold|meet|revive|res me|heal me|turn (?:that|it) down|stop(?! talking))\b"),
        re.compile(r"^(?:do you )?(?:want|you want|wanna) (?:me|us) to\b|^what (?:do you want|would you do|are you (?:guys )?(?:doing|eating|up to|flying))\b|^how (?:do|did) you (?:guys )?(?:like|enjoy|sleep|get here)\b|^how much did you\b|^where (?:are|were|did) you(?: guys)?\b(?! from)|^what's your (?:cargo|ship|status|handle|loadout|name in)\b|^which (?:one )?of (?:you|us)\b"),
        re.compile(r"^who(?:'s| is| was| wants| took| ate| left| has| had| brought) (?:to |my |the )*(?:bring\w*|cover\w*|com\w+(?! to the (?:op|operation|raid|event)\b)|flying|driving|playing|play|join|eat\w*|ready|took|my|took|cutlass|in (?:the|my)(?! crew))\b|^who (?:took|ate|left|wants|brought)\b"),
        re.compile(r"\bdid you (?:give|gave|put|leave|tell)\b|\bon your (?:end|side|screen)\b|\b(?:behind|with|for|near) you\b(?! (?:to )?(?:recommend|think))|\b(?:guys|dude|bro|babe|honey)[?.! ]*$|^(?:guys|babe|honey)\b"),
        re.compile(r"^(?:i (?:told|gave|went)|(?:we|you|he|she|they) (?:should|could|might|told|said|wants?|gave|went|had|have to|gotta))\b(?!.*\b(?:which|what|where|how|who)\b)"))
ASKS=re.compile(r"\?|\b(?:how|what|what's|whats|where|where's|when|which|who|who's|why|am|do|does|did|can|could|will|should|check|tell|give|show|read|report)\b|^(?:is|are|have|has|status|my|our|run)\b")


def aimed_elsewhere(text):
    """True when a sentence heard in the room is clearly not for Nexus."""
    phrase,named=folded(text)
    if not phrase or named:return False
    if HOME.search(phrase) or any(p.search(phrase) for p in PERSON):return True
    from .copilot_voice import topic
    # "That contract is killing me" mentions a gauge, but asks nothing.
    return len(phrase.split())>=6 and '?' not in text and not ASKS.search(phrase) and topic(text) is not None
