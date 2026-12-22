"""Narrow deterministic conversational intents, not a general language classifier."""
import re

INTRO=("I'm Nexus, your ship's co-pilot. I can compare ships and gear, find shops and prices, plan missions, trade runs and refuel stops, "
       "and keep track of your fleet and inventory. When I'm linked to your ship I can read its live state and carry out the actions you ask for. "
       "Ask me out loud or type it.")

def introduction(question):
    if not isinstance(question,str) or len(question)>240:return None
    text=' '.join(question.casefold().strip().rstrip('!?.').split())
    text=re.sub(r'^(?:hey|hi|hello)(?: nexus| krypt(?:_stalker)?| copilot)?(?:[,.!]\s*|\s+)', '',text)
    text=text.replace('’',"'")
    if text in ('thanks','thank you','thanks nexus','thank you nexus','thanks krypt','thank you krypt','thanks krypt_stalker','thank you krypt_stalker'):
        return 'You’re welcome.'
    if text in ('hello','hi','hey','hello nexus','hey nexus','hi nexus','hello krypt','hey krypt','hi krypt','hello krypt_stalker','hey krypt_stalker','good morning','good afternoon','good evening'):
        return "Hello, I'm Nexus, your co-pilot. How can I help?"
    if re.fullmatch(r"(?:please )?(?:introduce yourself(?: and (?:explain|tell me|describe|list) (?:what you can help me with|what you can do|your capabilities|your features))?|(?:who|what) are you(?: and what can you do)?|what (?:can you (?:do|help me with)|are your (?:capabilities|features))|how can you help me|tell me about yourself|(?:tell me|describe|list|explain) (?:your capabilities|your features|what you can do))(?: please)?",text):
        return INTRO
    return None
