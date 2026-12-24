"""What changed in each version, in the player's words. Shown once in the chat after an update; no network.

Every release adds its own entry here (tests/test_everyday.py checks that the current version has one).
"""
from .release import VERSION,version_tuple

NOTES={
    '0.9.42':('Voice recognition no longer stops working right after an update.',),
    '0.9.41':('The performance record is now on by default. After you play, a file is saved to your Desktop; switch it off in Diagnostics if you don\'t want it.',
              'Diagnostics has a Long voice check: it reads a few hundred questions and commands to itself and lists the ones I get wrong. "Put the gear down" now works.'),
    '0.9.40':('Questions about med beds and logging out in a bed are answered straight from my notes, so I no longer say that a bed moves your respawn point.',),
    '0.9.39':('Ask me what just happened and I\'ll check the black box: what you lost, and whether it looks like a missile, gunfire or a collision. When I can\'t tell, I\'ll say so.',
              'Ask how many can crew a ship, how big it is, what guns or parts it comes with or whether it has a med bed, and I read it from my records.',
              'Each tab now fills the window. Press Text panel to see the chat and results at the side; with it off, the question box stays at the bottom.'),
    '0.9.38':('The folders are now called Nexus. Your settings, records and voices were kept.',
              'The screen no longer jumps while I wait for the game, and your CrimeStat is at the top of every page.',
              'Injuries are now named by body part, such as "your right arm has a moderate injury", and shown on the figure in the live displays with the medical bed you need. A medical bed treatment clears them.',
              'The 3D view now works like a character panel. Pick a socket on the right or on the model, choose or drag in what goes there, right-click to empty it, see its figures and your build\'s totals, save builds by name and try the hologram look.',
              'Ask me how to do the everyday things, like taking a contract, getting out of a seat or what happens when you die, and I have notes to answer from. I also give the right flight ready and cruise control keys now.'),
    '0.9.37':('There\'s a new 3D view page. It shows the ships and outfits your add-on has converted, and you can turn them, switch parts off and pick what goes on each spot.',
              'Medical beds: a tier 1 bed sets your regeneration point to that one bed or hospital, not a whole system.'),
    '0.9.36':('Board a ship and I\'ll tell you a little about it, from my records. Switch it off under Settings > Star Citizen.',
              "Pages use a wide screen better: cards stand in two columns, and the readout tiles stay on the Command deck.",
              'Your saved records are safer when a virus scanner or backup program has a file open, and your own game text files are always kept.',
              'With 5.0 stats loaded, hull figures show again and are marked as the older ones.',
              'I use less of your processor while nothing is happening, and my AI answers have a little less to read before they start.',
              "There's a new Outfit page: try armor and clothes together by picture, see the price and where to buy it, and save outfits.",
              'Pull up and the altitude warning have a new, clearer voice. After a warning I finish what I was telling you. The end of a warning no longer arrives late, I no longer ask you to spell names, and radio chatter is off unless you turn it on.',
              'The Knowledge tab shows how much is downloaded. I update myself from the Wiki once a week, Update all knowledge gets it now, and you can keep talking while it runs.',
              'Diagnostics has a new switch that records how your PC copes while you play and saves a file to your Desktop.',
              'The screen no longer shifts about while I start up, and I dropped the note about the wake word.',
              '"Deploy flare", "deploy chaff" and "switch to scan mode" now work. For a plain "countermeasure" I ask flare or chaff, because the game does not tell me which is selected.',
              '"I can\'t tell if my lights are on", "current status" and "what happened to my ship" now get an answer. For power I say which systems are on; the game does not tell me pips.',
              'On foot, ask "am I hurt", "what\'s my health", "am I hungry" or "can I take my helmet off". I warn you when your health drops below half. An injury warning now says a medpen will not fix it.',
              'Your AI now knows what I just warned you about, such as low shields, so you can ask about it.',
              'Say "shields off", "engines on", "weapons off" or "all systems off", and "let\'s fire it up" or "all systems on" for flight ready. "More power to shields" or "add a pip to shields" moves pips. Coolers, life support, radar and gravity cannot be switched.'),
    '0.9.20':('Answers that were wrong in your first answer check are corrected.','A kill is now called out even when the kill sound starts late.'),
    '0.9.21':('Settings, the main menu and the chat have a new look, with a search box for settings.','Make your own crew: name, voice, job and story, under Settings > Character.','Trades and rewards are written down in a money log.'),
    '0.9.22':('Pick your own talk key, and a key that stops me talking, under Settings > Listening.','Microphone and speaker have their own page with a test for each, and are remembered.',
              'A Star Citizen page shows the game folder and what I read from it.','Teach me names and your own stop phrases, and set how sensitive the microphone is.',
              'Pick a colour theme, and a dark or light look, under Settings > Display.','Copy or clear the chat, hide your callsign and folders while streaming, and see how big and fast each AI answer was.',
              'Use a flight stick, throttle or mouse button to talk to me, or to stop me talking.','Ask in your own words, or follow up with "and what about the Taurus?".',
              'Choose what each crew member can do, under Settings > Character > Your crew.','Ask whether it is day or night somewhere in Stanton. Tell me when you see a sunrise or sunset there first.',
              'Radio chatter between other ships and your crew, and your own sounds for events. Both are under Settings > Character.',
              'Ask "look at my screenshot" and I read the newest one you took, once a picture model is set up under Settings > Local AI.',
              'If you want, sign in with your ChatGPT plan under Settings > Local AI, and it answers open questions. Off until you sign in.'),
    '0.9.23':('I can speak with a voice made from your own recording, under Settings > Voice > Your own voices.',),
    '0.9.24':('Teach me phrases of your own: say "when I say going dark, turn off the lights", or add them under Settings > Commands.',
              'Say "pause the music", "next song" or "what song is this?" and I handle your music player.',
              'Everyone on your crew has a face in the chat. Pick their picture in the crew editor.',
              'I answer sooner after you stop talking, and the first command after launch no longer waits for speech recognition to load.',
              'ChatGPT can work out what you mean when you say something in a new way. Turn it on under Settings > Local AI > ChatGPT plan; it is off until you do.',
              'Asking about the damage to your wallet gives your balance, not your hull.',
              'Refresh microphones and Refresh speakers now find a headset you plugged in after I started.',
              'Recording your own voice pauses my listening by itself, so I no longer answer what you read out.',
              'More microphones and speakers work, also the ones Windows lists as WASAPI.'),
    '0.9.25':('I can search the web when you ask: "search the web for mining guides". It uses your ChatGPT plan, and it is off until you turn it on under Settings > Local AI > ChatGPT plan.',
              'I tell you when a new version of me is out, and install it when you press Update now. Turn it off under Settings > Updates.'),
    '0.9.26':('I understand more of the ways you ask things, and follow-ups like "how much is it?" and "and gold?".',
              'When speech recognition breaks up a ship or place name, I put it right and show you what I took it for.',
              'With always-on listening I ignore more of the talk that is meant for somebody else. Say "Nexus" first if I miss a question.',
              'If your headset or speaker drops out for a moment, my voice and my hearing come back by themselves.',
              'When you restart Star Citizen, I follow the new session straight away.',
              'The combat coach speaks up sooner when it matters, repeats itself less, and gives one lesson after you die in a fight.',
              'After a tip, ask "what does that mean?". You can also ask "how do I aim?" or "someone\'s on my tail, what do I do?".',
              'Ask where to mine something, where a shop is, what a maker builds, or what ship you can buy with your money.',
              'Ask how to revive someone, get out of an interdiction or open an executive hangar, or for your profit this week.',
              'Your crew has its own page: Settings > Crew. What you write is kept when you leave the page.',
              'Long buttons and choices are no longer cut off in a narrow window, and sliders are easier to see in the light look.'),
    '0.9.27':('After I recommend a gun or ship part, ask "where do I buy one" or "how much is it".',
              'With always-on listening I hear questions about renting a ship again, and a few others I had started to ignore.',
              'With web search on, ChatGPT no longer treats every follow-up question as a request to search the web.',
              'Pressing Stop at the very end of an update download now stops it. Before, I could still close and install.',
              'If your headset was off when I started, I use its speaker as soon as you connect it.',
              'When you ask for a web search by voice while I am busy, I say so.'),
    '0.9.28':('Creatures, characters, commodities and comm links update again.',
              'Contract names stay clean when you use the StarStrings text pack.',
              'While you play I keep my knowledge in memory, so answers from my records come sooner. The switch is in Settings > Hardware.',
              'Ask for the best ship for salvage and I answer again. I also say when two ships are equal, and name the best one to fly alone.',
              'Answers about ships, lore and how things work stop at the facts. Set humour to lots to get the jokes back.',
              'Clearer help on getting to Pyro, mining, med beds, EMPs, executive hangars, claiming a ship and sending money.'),
    '0.9.29':('Install StarStrings gives you one combined pack: StarStrings plus damage, shield and speed figures, crafting recipes and what materials are used for. The switch is in Diagnostics.',
              'The patch-day helper refreshes my knowledge first, so the text pack gets the newest figures.',
              'While you play I keep the local AI loaded, so a question after a long quiet flight no longer waits for it.'),
    '0.9.30':('Load ship and part stats for a new game version from a file, on the Knowledge page. Where the file has no hull health, I give the older figure and say so.',),
    '0.9.31':('After you load a stats file, more ships have pilot and turret damage totals. If you loaded one before this update, load it once more.',),
    '0.9.32':('On a wide screen the chat now sits beside the live displays, and there is less small print.',),
    '0.9.35':('New Loadout page: pick a ship, swap the part on each hardpoint and watch damage, shields and quantum travel change. Your choices are saved.',
              'I have my own icon now, on the taskbar, by the clock and on my shortcuts.'),
    '0.9.34':('The "Update all knowledge" button now fetches only what is new, so it no longer downloads the whole Wiki every time.',
              'Your game files now also update FPS weapons, attachments, armor and clothing, not only ships and ship parts.',
              'Ask for any figure of a ship or item, like the Gladius pitch rate, and I read it straight from my records. Say "all stats for" to hear the lot.',
              'After loading new ship and part stats, /ship and /loadout find those ships and parts again and use the new figures.',
              'Lore is read again once a month in case it was rewritten. New entries are still looked for every week.',
              'Checking for a new version has its own page: Settings > Updates.'),
    '0.9.33':('Knowledge has one new button that updates everything: the Wiki records, the figures from your own game files (with the Nexus-RDR add-on) and StarStrings.',
              'I no longer download knowledge I already have. Game data is fetched again only when the game version changes.',
              '"Best fighter", "good starter ship for cargo" and similar short questions are answered straight from the records, at once.',
              'Sending money: use the Wallet app. You set a med bed as your regeneration point yourself. Interdiction stops quantum travel, not leaving a system.'),
}
MAX_VERSIONS=3
BEFORE='0.9.19'      # the last version without notes


def news(seen,version=VERSION,notes=NOTES):
    """[(version, lines)] newer than the version seen last, newest first. Nothing for a version that is not known here."""
    try:now=version_tuple(version);last=version_tuple(seen) if seen else None
    except (ValueError,TypeError):return []
    found=[(v,notes[v]) for v in sorted(notes,key=version_tuple,reverse=True) if version_tuple(v)<=now and (last is None or version_tuple(v)>last)]
    return found[:1] if last is None else found[:MAX_VERSIONS]


def text(found):
    return '\n\n'.join(f'New in {version}\n'+'\n'.join('• '+line for line in lines) for version,lines in found)
