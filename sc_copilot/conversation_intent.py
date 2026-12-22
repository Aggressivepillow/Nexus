"""Narrow deterministic conversational intents, not a general language classifier."""
import re

INTRO=('I’m Nexus, your personal Star Citizen co-pilot. I can help you compare ships and equipment, '
       'plan missions and professions, review loadouts, and organize your fleet and inventory using local records '
       'and public game-knowledge updates. I can also answer questions through your local AI model and speak '
       'when voice is configured, including opt-in background voice. I can track manually reported ship conditions, '
       'provide local reminders, and review recorded or declared scenarios. With telemetry connected I can read your ship\'s live state and carry out the ship actions you ask for. '
       'What would you like to explore?')

def introduction(question):
    if not isinstance(question,str) or len(question)>240:return None
    text=' '.join(question.casefold().strip().rstrip('!?.').split())
    text=re.sub(r'^(?:hey|hi|hello)(?: nexus| krypt(?:_stalker)?| copilot)?(?:[,.!]\s*|\s+)', '',text)
    text=text.replace('’',"'")
    if text in ('thanks','thank you','thanks nexus','thank you nexus','thanks krypt','thank you krypt','thanks krypt_stalker','thank you krypt_stalker'):
        return 'You’re welcome.'
    if text in ('hello','hi','hey','hello nexus','hey nexus','hi nexus','hello krypt','hey krypt','hi krypt','hello krypt_stalker','hey krypt_stalker','good morning','good afternoon','good evening'):
        return 'Hello, I’m Nexus, your personal Star Citizen co-pilot. How can I help?'
    if re.fullmatch(r"(?:please )?(?:introduce yourself(?: and (?:explain|tell me|describe|list) (?:what you can help me with|what you can do|your capabilities|your features))?|(?:who|what) are you(?: and what can you do)?|what (?:can you (?:do|help me with)|are your (?:capabilities|features))|how can you help me|tell me about yourself|(?:tell me|describe|list|explain) (?:your capabilities|your features|what you can do))(?: please)?",text):
        return INTRO
    return None
