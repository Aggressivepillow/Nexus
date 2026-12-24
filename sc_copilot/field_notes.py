"""Short how-to notes for the questions a new pilot asks: "how do I mine", "what is NAV mode", "how do I clear a CrimeStat".

The Wiki snapshot has ships, items, missions and lore but nothing that explains how things work, so these questions got
random mission texts as evidence (answer check 2026-12-21). Each note is a summary in our own words of the page named as its
source, read on CHECKED; the newest patch those pages cover is Alpha 4.10, so the note says so and the model is told to
pass that on. Review the notes when a patch changes a system. Combat technique lives with the combat coach, not here.
"""
import re

CHECKED='2026-12-21'
VERSION='guides up to Alpha 4.10, read '+CHECKED
RSI='https://robertsspaceindustries.com/comm-link/SCW/'
MODES=RSI+'20053-API';INDUSTRY=RSI+'20050-API';MEDICAL='https://api.star-citizen.wiki/comm-links/20750'
CRAFT='https://api.star-citizen.wiki/comm-links/19652';CARGO='https://api.star-citizen.wiki/comm-links/20040'
CRIME='https://theimpound.com/blogs/guides/how-to-clear-crimestat-in-star-citizen-fines-surrender-and-kareah'
BEDS='https://theimpound.com/blogs/guides/star-citizen-medical-beds-regeneration-medgel-and-rescue'
LAND='https://theimpound.com/blogs/guides/how-to-request-landing-permission-in-star-citizen'
JUMP='https://www.pcgamesn.com/star-citizen/4-0-jump-points'
FIRST='https://theimpound.com/blogs/guides/your-first-star-citizen-session-from-the-hangar-to-your-first-contract'
LTI='https://starcitizen.tools/Ship_insurance'
WIKI='https://starcitizen.tools/'
START=WIKI+'Guide:New_Player_Guide';KEYS=WIKI+'Guide:Controls'
HOW=r"(?:will there|when is|(?:what|which) (?:star )?systems|how (?:do|does|can|to|would|should)|what(?:'s| is| are| does| do)|explain|tell me (?:about|how)|why (?:can't|won't|doesn't|does|do|is)|where (?:do|can)|help|learn|start\w*|begin\w*|mean\w*|works?|get rid|get out|clear|difference)"
NOTES=(
 ('Flight modes: SCM and NAV',r'\bscm\b|\bnav(?:igation)? mode|\bmaster modes?\b|\bflight modes?\b|\boperator modes?\b',
  'SCM (Space Combat Maneuvering) is the default mode: shields, weapons and countermeasures work and the ship turns best, but top speed is capped. NAV mode is for travel: much faster and it runs the quantum drive, but the ship itself switches shields, weapons and countermeasures off. Hold B (default key) to switch; it takes a moment. The current mode shows at the top left of the flight display.',MODES),
 ('Quantum travel',r'\b(?:quantum (?:travel|jump|drive)|spool\w*|quantum)\b(?!.*\b(?:best|fastest|cost|fuel|interdict\w*|snares?|dampen\w*)\b)(?<!out of quantum)',
  'To quantum travel: hold B (default key) to enter NAV mode, and the quantum drive spools by itself. Point the nose at the marker of the destination, then hold the left mouse button to jump. The ship switches shields and weapons off by itself in NAV mode, so there is nothing to turn off. If it will not start, check that you are in NAV mode, lined up with the marker, that nothing blocks the way, and that there is quantum fuel.',MODES),
 ('Hydrogen and quantum fuel',r'\b(?:hydrogen|quantum|types? of|two) (?:and (?:hydrogen|quantum) )?fuels?\b|\bfuel types?\b',
  'Ships carry two fuels. Hydrogen feeds the normal engines and thrusters. Quantum fuel feeds the quantum drive and is only spent on quantum travel. A station that refuels ships fills both.',MODES),
 ('Taking off and landing',r'\bland(?:ing)?\b(?! (?:zones?|gear))|\btake ?off\b|\bleave (?:the |my )?hangar\b',
  'To land at a station or city: get within about 5 to 7 km, call Landing Services from the communications screen or the mobiGlas, and wait for a hangar or pad. Follow the marker to the one you were given, slow down, lower the landing gear and set down gently, then wait for the landing confirmation before you power off. To take off, ask for departure the same way, wait until the hangar doors are open, lift gently and raise the gear once you are clear.',LAND),
 ('Jump points and other systems',r'\bjump (?:point|gate|tunnel|drive)s?\b|\b(?:get|go|travel|fly) (?:from [\w ]{3,20} )?to (?:the )?(?:pyro|stanton|nyx)\b|\b(?:what|which) (?:star )?systems\b',
  'Stanton, Pyro and Nyx are joined by jump points. Each gateway station is named after the system it leads to: from Stanton, quantum travel to Pyro Gateway to get to Pyro, or to Nyx Gateway to get to Nyx. Ask traffic control there for clearance, then fly into the jump point in NAV mode and steer through the tunnel. The ship needs a jump drive and enough quantum fuel. Clearance is refused at CrimeStat 3 or higher.',JUMP),
 ('Getting and claiming your ship',r'\b(?:claim|retrieve|spawn|call|get|expedite)\b(?: \w+){0,2} (?:ships?|vehicles?|claims?)\b(?!.*\b(?:long|salvage)\b)|\bship insurance\b|\binsurance work',
  'Get your ship at an ASOP vehicle terminal in a city, station or your hangar: pick it there and retrieve it, and it waits for you in the hangar the terminal names. If it was destroyed or lost, first file an insurance claim at the same terminal and wait for the replacement, then retrieve that one. The wait depends on the ship. Since Alpha 4.8 you cannot pay to shorten it.',FIRST),
 ('Lifetime insurance (LTI)',r'\blti\b|\blife ?time insurance\b|\binsurance (?:expire|run out)',
  'LTI means lifetime insurance: hull insurance that never runs out, attached to some ships bought with real money. It covers the ship and its stock parts, not cargo or upgrades. For now it makes no practical difference, because every ship is treated as insured and is replaced when you claim it.',LTI),
 ('Mining',r'\bmin(?:e|ing|er)\b',
  'To mine: in SCM mode, the normal flight mode, tap Tab to scan for deposits, switch the mining laser on (M in a vehicle, default), aim at the rock and raise laser power slowly with the mouse wheel. Hold the charge in the green zone until the rock breaks; too much power makes it explode. Break it down until the pieces glow purple, then switch the laser to gather mode and pull them in. Start small: a multi-tool with the OreBit attachment for hand gems, a ROC ground vehicle next, then the one-seat Prospector. Refine the ore at a refinery deck for more money.',INDUSTRY),
 ('Refining ore',r'\brefin(?:e|ing|ery|eries)\b',
  'To refine ore: land at a station with a refinery deck, such as the L1 stations, go to the refinery deck, pick a method and start a work order. Methods trade speed, cost and yield. When the order is done, collect the refined material and sell it at a trade kiosk; refined ore sells for more than raw ore. Several orders can run at once.',INDUSTRY),
 ('Salvage',r'\bsalvag(?:e|ing|er)\b|\brmc\b|\bhull scrap\w*',
  'Salvage means scraping wrecks for Recycled Material Composite (RMC) and breaking them down for construction material, then selling both. Start by hand: a multi-tool with the Cambio-Lite SRT attachment, sold at Dumper\'s Depot, scrapes hulls into RMC canisters and can also patch hull damage. One-person salvage ships are the MISC Fortune and the Drake Vulture; the Aegis Reclaimer needs a crew.',INDUSTRY),
 ('Repairing hull damage by hand',r'\b(?:fix|repair)\b.*\b(?:ship|hull)\b|\b(?:ship|hull)\b.*\brepairs?\b',
  'Away from a station, hull damage can be patched with a multi-tool, the Cambio-Lite SRT attachment and RMC canisters. The easy way is to land at a station or city that repairs ships and use the ship services in your mobiGlas or on the pad.',INDUSTRY),
 ('Healing and injuries',r'\bheal\w*\b|\binjur\w*\b|\bmed ?pens?\b|\bhemozal\b|\boverdos\w*\b|\bbleeding\b',
  'A medpen (Hemozal) stops bleeding, restores health and can bring a downed person back. It does not cure injuries. Injuries need a medical bed: tier 3 is minor, tier 2 moderate, tier 1 severe. Every drug raises your blood drug level; at half of the maximum you overdose and start taking damage. Buy medpens at hospitals, clinics and pharmacies.',MEDICAL),
 ('Medical beds and respawning',r'\b(?:med(?:ical)?|t[123]|tier [123]) ?beds?\b|\brespawn\w*\b|\bregenerat\w*\b|\bimprint\w*\b|\bspawn ?(?:points?|locations?)\b',
  'Medical beds come in tiers: tier 3 heals minor injuries, tier 2 also moderate ones, tier 1 all injuries. When you die you wake up at your regeneration point. It starts as your home hospital, and a visit does not move it: you set it yourself at the medical screen of a hospital, clinic or ship medical bed. A ship bed you set this way has a limited reach: it only brings you back if you die within that distance of the bed (tier 3 about 50 km, tier 2 about 8,000 km, tier 1 about 750 million km) and it still exists with MedGel left.',BEDS),
 ('CrimeStat and fines',r'\bcrime ?stat\b|\bfines?\b|\bwanted level\b|\bcriminal\b',
  'CrimeStat is your criminal rating for breaking the law, from 1 to 5. Small offences are fines: pay them at a fines kiosk in a station or city. At a high rating, from about 3, security shoots on sight and refuses landing. To clear that, surrender at a fines kiosk or to security and serve the time in Klescher prison, or hack the terminal at Security Post Kareah with a cryptokey, which is itself illegal and guarded.',CRIME),
 ('Prison',r'\bprison\b|\bjail\b|\bklescher\b',
  'Prison is the Klescher Rehabilitation Facility on Aberdeen. You leave when the sentence runs out; mining and other prison work earns merits that shorten it. Escaping is possible but leaves your criminal record in place.',CRIME),
 ('Crafting and blueprints',r'\bcraft(?:ing|ed)?\b|\bblueprints?\b|\bfabricat\w*\b',
  'Crafting needs a blueprint, the materials and an Item Fabricator. Everyone starts with a few blueprints; most others are rewards from mission contracts. The fabricator is sold at some shops in landing zones and stations, and is placed with a tractor beam from a freight elevator. Pick the blueprint on its screen, add the materials and start. Better quality materials (0 to 1,000) give better stats. It began with personal weapons and armor in Alpha 4.7.',CRAFT),
 ('Trading and hauling cargo',r'\b(?:trad(?:e|ing)|haul(?:ing)?|commodit(?:y|ies)|cargo)\b(?!.*\b(?:players?|wikelo)\b)',
  'Trading: buy goods at one trade terminal with your own aUEC, load them, and sell them for more somewhere else. If the ship is lost, so is the cargo money. Hauling contracts from the mobiGlas pay you to move someone else\'s cargo, so they risk less of your own money and suit a beginner. Cargo is measured in SCU. A multi-tool with a tractor-beam attachment moves the boxes.',CARGO),
 ('Distortion weapons and EMP',r'\bdistortion\b|\bemps?\b|\belectromagnetic pulse\b',
  'Distortion damage does not destroy a ship, it knocks out its parts. When a part has taken more than it can hold it shuts down until it recovers. Working shields keep almost all of it out, so it only bites once the target\'s shields are down. An EMP is one big burst of it around the ship that sets it off, and knocks out parts of the other ships nearby; the longer it charges, the wider and stronger it gets.',WIKI+'Distortion_damage'),
 ('Quantum interdiction',r'\binterdict\w*\b|\bquantum (?:snares?|dampen\w*|enforcement)\b|\bsnares?\b|\bpulled out of quantum\b',
  'Interdiction means someone stops your quantum travel. A snare pulls passing ships out of quantum travel; a dampener keeps ships close to it from starting quantum travel. Neither stops normal flight. To get away: fly straight away from it in normal flight, and start quantum travel again once you are clear. The RSI Mantis is the best known ship that does this, and doing it without cause is a crime with a fine.',WIKI+'Quantum_enforcement'),
 ('Executive hangars',r'\bexec(?:utive)? hangars?\b|\bcontested zones?\b|\bcomp ?-?boards?\b',
  'An executive hangar is a locked hangar with a prize inside: a special ship, and whoever opens the hangar gets to keep that ship. To open one you need seven different compboards, found in the contested zones of Pyro: at Checkmate, Ruin Station and Orbituary. Those zones have doors that open with fuses or keycards found inside, and other players fight there, so go with friends and bring nothing you would miss.',WIKI+'Guide:Executive_Hangars'),
 ('Cryptokeys and hacking',r'\bcrypto ?keys?\b|\bhack(?:ing)?\b',
  'A cryptokey is a small chip that hacks a terminal, for example at a comm array or the one at Security Post Kareah that clears a criminal record. It is used up when you use it, and hacking is a crime. It has been sold at Technotic on Grim HEX, the Grand Barter Bazaar in Levski, Cubby Blast in Area18, and Omega Pro and The Factory Line in New Babbage.',WIKI+'Cryptokey'),
 ('Reviving someone and calling for rescue',r'\breviv\w*\b|\brescue (?:beacon|me|someone|a)\b|\bcall for (?:a )?(?:rescue|help|medic)\b|\b(?:downed|incapacitated)\b|\bmedical beacon\b',
  'To revive someone who is down but not dead, use a medpen (Hemozal) on them, or the Curelife medical tool in its basic mode. They get up with little health, so treat them again. If you are down yourself, hold M to send out a rescue beacon (default key); another player can accept it and come for you. If nobody comes in time you wake up at your regeneration point.',BEDS),
 ('Logging out in a ship bed',r'\bbed ?log\w*\b|\blog(?:ging)? ?(?:out|off)\b|\bsleep\b.*\bbed\b',
  'If you lie down in a ship bed and log out there, you come back in that bed aboard your ship. Otherwise you come back at the last city or station you stayed at. Best do it where no other player can find the ship. A known fault in Alpha 4.10: smaller ships docked inside an Idris, Polaris or Tyilui can vanish after a bed logout, so put those away first.',START),
 ('Wikelo and his collection contracts',r'\bwikelo\b',
  'Wikelo is a Banu trader. You never meet him in person, but he has three emporiums in Stanton: Dasi Station near Hurston, Selo Station near Crusader and Kinga Station near microTech. Take a contract inside one, gather the things it asks for, and hand them in with the freight elevator there. The reward, such as armor, weapons or a ship, lands in your storage at that emporium. Finished trades raise your standing, which opens more contracts.',WIKI+'Wikelo'),
 ('Wipes',r'\bwip(?:e|es|ed)\b(?!.*\b(?:out|server|farm)\b)',
  'A wipe is a reset during development: aUEC and what was earned in play start over. Alpha 5.0, released on 18 December 2026, came without a wipe. Nobody outside the developers knows when the next one is.','https://www.starshipdealers.com/blog/star-citizen-alpha-5-0-is-live/'),
 ('Basic keys',r'\bkey ?binds?\b|\b(?:default |basic )?(?:keys|controls)\b|\b(?:open|use) (?:my |the )?(?:mobi ?glas|star ?map)\b|\b(?:which|what) (?:key|button)\b|\b(?:turn on|power up|start) (?:my |the |a )?(?:ship|engines?)\b|\bcruise control\b|\bvtol\b|\bgimbals?\b|\beva\b',
  'Default keys: F1 opens the mobiGlas and F2 the starmap. Hold F to point at buttons and doors, then click. In the pilot seat: R makes the ship ready to fly, N is landing mode, B held switches between SCM and NAV, C is cruise control, which keeps your speed without holding a key, and G changes how your gimballed guns aim. Gimbals are mounts that let a gun turn a little toward the target. VTOL means that some ships turn thrusters down to lift off and land straight up. Floating in space (EVA): W, A, S and D move you, Q and E roll. T is your suit light. Changed keys show in the options menu.',KEYS),
 ('Sending money',r'\b(?:send|give|transfer|share) (?:\w+ ){0,3}(?:money|a?uec|credits)\b',
  'To send aUEC to another player: open the mobiGlas (F1) and its Wallet app, pick the player from your friends or party or search for their name, enter the amount and send. You do not have to add them as a friend first. A small fee is charged on top.',WIKI+'MobiGlas'),
 ('Friends and parties',r'\b(?:join|make|start|create|leave|invite \w+(?: \w+)? to) (?:a |my |the |our )?party\b|\badd (?:a |my )?friends?\b',
  'Friends and parties are in the mobiGlas CommLink app: there you add contacts, invite someone to a party and accept an invitation. In a party you see where the others are and can share a mission.',START),
 ('Refuel, repair and rearm',r'\b(?:how|can i)\b.*\b(?:refuel|rearm|restock)\b',
  'Land on a pad or in a hangar at a station or city that offers it and open the maintenance app in your mobiGlas: it lists repair, refuel and rearm with their price. Ask me where you can refuel near a planet to find a place.',START),
 ('aUEC',r'\ba?uec\b(?!.*\b(?:cost|price|worth|much|have|balance)\b)|\bcurrency\b',
  'aUEC (Alpha United Earth Credits) is the money you earn from contracts, trading, mining and salvage, and spend on ships, gear, fuel and repairs. "Alpha" means it can be reset while development goes on.',CARGO),
 ('Making money as a beginner',r'\b(?:make|earn|making|earning) (?:some |more |fast |quick |good |easy )*(?:money|auec|uec|credits|cash)\b|\bmoney fast\b',
  'Good first money: hauling and delivery contracts from the mobiGlas, since they need little gear and none of your own cash. Hand mining with a multi-tool and an OreBit attachment, or scraping wrecks with a Cambio-Lite attachment, also start cheap. Trading pays by how much cargo money you can put at risk, so it comes later.',CARGO),
)
COMPILED=tuple((title,re.compile(pattern,re.I),text,source) for title,pattern,text,source in NOTES)
ASKING=re.compile(r'\b'+HOW+r'\b',re.I)
# Prices, places, rankings and the player's own numbers belong to other advisors.
OTHER=re.compile(r"\b(?:best|nearest|closest|cheapest|worth|sell|which ship|what ship|missions? (?:give|for|are|pay)|how (?:much|many|long|far|fast|big))\b",re.I)


def picks(question,limit=2):
    """Evidence rows shaped like Knowledge.search for a how-to or what-is question, else []. Pure."""
    if not isinstance(question,str) or len(question)>400:return []
    q=question.replace('\u2019',"'")
    money=COMPILED[-1]
    if money[1].search(q) or not ASKING.search(q) or OTHER.search(q):
        return [('field_notes',money[0],money[2],money[3],VERSION)] if money[1].search(q) else []
    return [('field_notes',title,text,source,VERSION) for title,pattern,text,source in COMPILED if pattern.search(q)][:limit]


RULE='Evidence selection: Nexus field notes, summarised from published guides that cover Alpha 4.10 and earlier. Answer from the note in plain words for a beginner, in at most a few steps.'
