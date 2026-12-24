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
# Added 2026-12-24 from pages that were checked against Alpha 4.10 to 5.0; default keys can change with a patch.
LATER='guides up to Alpha 5.0, read 2026-12-24'
FREEFLY='https://starcitizenfreefly.com/beginners-guide/';DEFAULTS='https://starcitizenhelp.com/game-guides/keybinds'
HOW=r"(?:will there|when is|(?:what|which) (?:star )?systems|how (?:do|does|can|to|would|should)|what(?:'s| is| are| does| do)|explain|tell me (?:about|how)|why (?:can't|won't|doesn't|does|do|is|am)|what (?:should|happens)|i(?:'m| am) new|i just started|i (?:can't|cannot|keep)|where (?:do|can)|help|learn|start\w*|begin\w*|mean\w*|works?|get rid|get out|clear|difference)"
NOTES=(
 ('Flight modes: SCM and NAV',r'\bscm\b|\bnav(?:igation)? mode|\bmaster modes?\b|\bflight modes?\b|\boperator modes?\b',
  'SCM (Space Combat Maneuvering) is the default mode: shields, weapons and countermeasures work and the ship turns best, but top speed is capped. NAV mode is for travel: much faster and it runs the quantum drive, but the ship itself switches shields, weapons and countermeasures off. Hold B (default key) to switch; it takes a moment. The current mode shows at the top left of the flight display.',MODES),
 ('Quantum travel',r'\b(?:quantum (?:travel|jump|drive)|spool\w*|quantum)\b(?!.*\b(?:best|fastest|cost|fuel|interdict\w*|snares?|dampen\w*)\b)(?<!out of quantum)',
  'To quantum travel: hold B (default key) to enter NAV mode, and the quantum drive spools by itself. Point the nose at the marker of the destination, then hold the left mouse button to jump. The ship switches shields and weapons off by itself in NAV mode, so there is nothing to turn off. If it will not start, check that you are in NAV mode, lined up with the marker, that nothing blocks the way, and that there is quantum fuel.',MODES),
 ('Hydrogen and quantum fuel',r'\b(?:hydrogen|quantum|types? of|two) (?:and (?:hydrogen|quantum) )?fuels?\b|\bfuel types?\b',
  'Ships carry two fuels. Hydrogen feeds the normal engines and thrusters. Quantum fuel feeds the quantum drive and is only spent on quantum travel. A station that refuels ships fills both.',MODES),
 ('Taking off and landing',r'\bland(?:ing)?\b(?! (?:zones?|gear))|\btake ?off\b|\bleave (?:the |my )?hangar\b',
  'To land at a station or city: get within about 5 to 7 km, call Landing Services from the communications screen or the mobiGlas, and wait for a hangar or pad. Follow the marker to the one you were given and slow down. Lower the landing gear before you touch down, set down gently, then wait for the landing confirmation before you power off. To take off, ask for departure the same way, wait until the hangar doors are open, lift gently and raise the gear once you are clear.',LAND),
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
 ('CrimeStat and fines',r'\bcrime ?stat\b|\bfines?\b|\bwanted level\b|\bcriminal\b|\bsecurity (?:is )?(?:attack|shoot)\w*|\b(?:attacked|shot at) by security\b',
  'CrimeStat is your criminal rating for breaking the law, from 1 to 5. Small offences are fines: pay them at a fines kiosk in a station or city. At a high rating, from about 3, security shoots on sight and refuses landing. To clear that, surrender at a fines kiosk or to security and serve the time in Klescher prison, or hack the terminal at Security Post Kareah with a cryptokey, which is itself illegal and guarded.',CRIME),
 ('Prison',r'\bprison\b|\bjail\b|\bklescher\b',
  'Prison is the Klescher Rehabilitation Facility on Aberdeen. You leave when the sentence runs out; mining and other prison work earns merits that shorten it. Escaping is possible but leaves your criminal record in place.',CRIME),
 ('Crafting and blueprints',r'\bcraft(?:ing|ed)?\b|\bblueprints?\b|\bfabricat\w*\b',
  'Crafting needs a blueprint, the materials and an Item Fabricator. Everyone starts with a few blueprints; most others are rewards from mission contracts. The fabricator is sold at some shops in landing zones and stations, and is placed with a tractor beam from a freight elevator. Pick the blueprint on its screen, add the materials and start. Better quality materials (0 to 1,000) give better stats. It began with personal weapons and armor in Alpha 4.7.',CRAFT),
 ('Trading and hauling cargo',r'\b(?:trad(?:e|ing)|haul(?:ing)?|commodit(?:y|ies)|cargo)\b(?!.*\b(?:players?|wikelo|ramps?|doors?|elevator)\b)',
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
 ('Your first session',r"\b(?:what should i do (?:first|now that i(?:'m| am) (?:new|here))|i just started|i(?:'m| am) (?:a )?new(?: (?:player|pilot|here|to (?:this|the game|star citizen)))?|(?:how (?:do|should) i|where (?:do|should) i) (?:get )?(?:start(?:ed)?|begin)(?: playing)?)(?=\W*$| what\b| in the game\b)",
  'A good first session: from your room, ride to the spaceport, use an ASOP ship terminal to deliver and then retrieve your ship, take a hangar elevator to the hangar it names, and take off. Then accept one small delivery contract in the mobiGlas (F1). Skip bounty and combat contracts until you are comfortable fighting. Ask me about any step as you go.',FREEFLY,LATER),
 ('Accepting contracts',r'\b(?:accept|take|find|get|pick up|start|do)\b(?: \w+){0,2} (?:contracts?|missions?|jobs?)\b|\b(?:first|beginner|starter|easy) (?:contract|mission|job)\b',
  'Contracts (missions) are in the Contract Manager app of the mobiGlas (F1). Read the destination, pay and warnings, then accept. The Accepted tab lists your objectives; track the contract to put it on your map, or cancel it there. A good first one is a small delivery. Leave mercenary and bounty contracts until you can fight.',WIKI+'Contract',LATER),
 ('Getting out of a seat or bed',r'\b(?:get (?:out of|up from)|leave|exit|stand up from|out of) (?:my |the |a )?(?:pilot(?:\'s)? )?(?:seat|chair|bed|cockpit)\b|\bhow (?:do|can) i stand up\b',
  'Hold Y to get out of a seat. Press Y to get out of bed. After landing, power the ship down with U first, then hold Y to stand. Left Shift and U is the emergency exit.',FREEFLY,LATER),
 ('Storing your ship',r'\b(?:store|stow|put away|despawn|park)\b(?: \w+){0,2} (?:ship|vehicle)\b',
  'Land in a hangar or on a pad, leave the ship normally, then use an ASOP ship terminal and choose to store the vehicle. Do not leave it standing on an open pad.',FREEFLY,LATER),
 ('Inventory and looting',r'\binventor(?:y|ies)\b|\bloot(?:ing)?\b(?! (?:sell|worth))|\b(?:transfer|move) (?:my )?(?:items|gear|stuff)\b',
  'Press I to open your inventory: what you wear and carry, and the storage you are next to. Hold I for the loot screen when you are at a body or a box. Things you store stay at that one place, so a storage terminal elsewhere will not show them.',FREEFLY,LATER),
 ('Losing gear when you die',r'\b(?:die|dies|died|dying|death)\b(?=.*\b(?:gear|stuff|items?|armou?r|inventory|things|cargo)\b)|\b(?:gear|stuff|items?|armou?r|inventory|things)\b(?=.*\b(?:die|died|dying|death)\b)|\bwhat happens (?:when|if) i die\b',
  'When you die you wake at your regeneration point, the hospital or medical bed you last set. Your body stays where you died with what you carried, so you can go back and loot it. A destroyed ship is claimed again at an ASOP terminal, but its cargo is gone.',FREEFLY,LATER),
 ('Food and drink',r'\b(?:eat|eating|drink|drinking|hungry|thirsty|hunger|thirst|food|water|nutrition|hydration)\b|\b(?:losing|taking) (?:health|damage)\b',
  'Food and water run down over time, shown at the bottom left of your screen and in the mobiGlas. If either gets too low you take damage and can pass out. Buy food or drink at a vending machine, bar or shop, take your helmet off (Right Alt and H), then use the item from your hand or inventory. If you lose health for another reason, you may be bleeding: use a medpen.',WIKI+'Hunger_and_thirst',LATER),
 ('Armistice zones',r'\barmistice\b|\b(?:can\'t|cannot|why won\'t|why can\'t i) (?:\w+ )?(?:shoot|fire|draw|pull out|use)\b(?: \w+){0,2} ?(?:gun|weapons?)?\b(?=.*\b(?:here|city|station|town|hangar)\b)',
  'Cities, spaceports and many stations are armistice zones. Weapons are locked there and you cannot ready one. The screen shows a notice when you enter or leave. Not every station is covered.',FREEFLY,LATER),
 ('Weapons in your hands',r'\b(?:reload\w*|holster\w*|put (?:my |the )?(?:gun|weapon) away|(?:switch|change|swap|draw|equip|pull out) (?:my |the |a )?(?:guns?|weapons?|rifle|pistol))\b|\b(?:what(?:\'s| is) a mag|magazines?)\b',
  'On foot, 1 draws your primary weapon, 2 your secondary and 3 your sidearm. R reloads, and holding R holsters. A mag, or magazine, holds the ammunition: carry spares that fit the gun, bought at weapon shops. 4 opens the consumables wheel, for medpens, and G the grenade wheel.',DEFAULTS,LATER),
 ('Targeting and missiles',r'\b(?:target(?:ing)?|lock(?: on)?(?: to| onto)?)\b(?: \w+){0,2} (?:enemy|enemies|ships?|someone|target)\b|\bhow (?:do|can) i (?:target|lock on)\b|\b(?:fire|launch|shoot|use|lock|arm) (?:a |my |the )?missiles?\b',
  'In your ship, T locks the target you are looking at; 5 cycles hostile ships and 4 the ones attacking you. For missiles, click the middle mouse button to change to missile mode, wait for the lock on your target, then click the left mouse button to launch. G arms more missiles.',DEFAULTS,LATER),
 ('Freight elevator and loading cargo',r'\bfreight elevators?\b|\bload(?:ing)?\b(?: \w+){0,2} (?:cargo|boxes|crates)\b|\btractor beams?\b|\bunload(?:ing)?\b',
  'Cargo goes through freight elevators, found in hangars and on station cargo decks, worked from the console beside them. Move boxes between the elevator and your ship with a tractor beam, or by hand for small ones, and snap them onto the cargo grid. Check that the boxes fit your hold before taking a hauling contract.',WIKI+'Freight_elevator',LATER),
 ('Doors and ramps',r'\b(?:open|close|lower|raise)\b(?: \w+){0,2} (?:cargo )?(?:ramp|doors?)\b',
  'Aboard a ship, hold F, point at the button by a door or ramp and click it. Right Alt and K opens or closes all of the ship\'s doors and ports at once.',DEFAULTS,LATER),
 ('Buying and renting ships',r'\b(?:buy|rent|purchase|hire)(?:ing)? (?:a |an |my first |a new )?(?:ship|vehicle)\b|\bship rentals?\b',
  'Ships can be bought or rented with aUEC at ship shops and rental desks in the big cities and some stations. A rental comes with insurance and its standard parts, which you cannot change, and its time keeps running while you are logged out. Ask me what a named ship costs and I will say where it is sold or rented.',WIKI+'Ship_renting',LATER),
 ('Blackouts and G-force',r'\bblack(?:s|ed|ing)? ?out\b|\bred ?out\b|\bpass(?:ing|ed)? out\b(?=.*\b(?:fly\w*|turn\w*|ship|g)\b)|\bg[- ]?(?:force|loc|safe)\b',
  'Hard turns and sudden speed changes pull G-force, which can dim your sight and knock you out. Ease off the turn or the boost when the screen starts to fade. G-safe limits how hard the ship turns to stop this, and boosting switches that protection off.',WIKI+'Guide:Controls',LATER),
 ('Floating in space (EVA)',r'\beva\b|\bspace ?walk\b|\b(?:exit|leave|get out of) (?:my |the )?ship\b(?=.*\bspace\b)|\bfloat(?:ing)? in space\b',
  'Wear a space suit and helmet before you open the door. Hold Y to leave the seat, open the door and float out. W, A, S and D move you, Space goes up, Left Ctrl goes down, Q and E roll, X brakes and Left Shift boosts.',DEFAULTS,LATER),
 ('Setting a route',r'\b(?:set|plot)\b(?: \w+){0,2} (?:route|course|destination)\b|\bhow (?:do|can) i (?:get|fly|travel|go) to (?!(?:pyro|nyx|stanton)\b)[a-z]',
  'Open the starmap (F2), pick the place and set it as your destination. In the pilot seat, hold B for NAV mode, turn until you face the marker, then hold the left mouse button to quantum jump.',START,LATER),
 ('Selling what you mine',r'\bsell(?:ing)?\b(?: \w+){0,2} (?:ores?|gems?|minerals?)\b',
  'Hand-mined gems sell at a trade terminal, for example at an admin office or outpost. Unrefined ore from ship mining goes to a refinery first. Land normally so the terminal offers your ship\'s cargo.','https://theimpound.com/blogs/guides/star-citizen-hand-mining-equipment-small-deposits-and-selling-gems',LATER),
 ('Basic keys',r'\bkey ?binds?\b|\b(?:default |basic )?(?:keys|controls)\b|\b(?:open|use) (?:my |the )?(?:mobi ?glas|star ?map)\b|\b(?:which|what) (?:key|button)\b|\b(?:turn on|power up|start) (?:my |the |a )?(?:ship|engines?)\b|\bcruise control\b|\bvtol\b|\bgimbals?\b|\bdecoupled?\b',
  'Default keys: F1 opens the mobiGlas and F2 the starmap. Hold F to point at buttons and doors, then click. In the pilot seat: Right Alt and R makes the ship ready to fly, N is landing mode, B held switches between SCM and NAV, Left Alt and C is cruise control, which keeps your speed without holding a key, C on its own switches coupled and decoupled flight, and G changes how your gimballed guns aim. Gimbals are mounts that let a gun turn a little toward the target. VTOL means that some ships turn thrusters down to lift off and land straight up. Floating in space (EVA): W, A, S and D move you, Q and E roll. T is your suit light. Changed keys show in the options menu.',KEYS),
 ('Sending money',r'\b(?:send|give|transfer|share) (?:\w+ ){0,3}(?:money|a?uec|credits)\b',
  'To send aUEC to another player: open the mobiGlas (F1) and its Wallet app, pick the player from your friends or party or search for their name, enter the amount and send. You do not have to add them as a friend first. A small fee is charged on top.',WIKI+'MobiGlas'),
 ('Friends and parties',r'\b(?:join|make|start|create|leave|invite \w+(?: \w+)? to) (?:a |my |the |our )?party\b|\badd (?:a |my )?friends?\b',
  'Friends and parties are in the mobiGlas CommLink app: there you add contacts, invite someone to a party and accept an invitation. In a party you see where the others are and can share a mission.',START),
 ('Refuel, repair and rearm',r'\b(?:how|can i)\b.*\b(?:refuel|rearm|restock)\b',
  'Land on a pad or in a hangar at a station or city that offers it and open the maintenance app in your mobiGlas: it lists repair, refuel and rearm with their price. Ask me where you can refuel near a planet to find a place.',START),
 ('aUEC',r'\ba?uec\b(?!.*\b(?:cost|price|worth|much|have|balance)\b)|\bcurrency\b',
  'aUEC (Alpha United Earth Credits) is the money you earn from contracts, trading, mining and salvage, and spend on ships, gear, fuel and repairs. "Alpha" means it can be reset while development goes on.',CARGO),
 ('Making money as a beginner',r'\b(?:make|earn|making|earning) (?:some |more |fast |quick |good |easy )*(?:money|auec|uec|credits|cash)\b|\bmoney fast\b',
  'Good first money: hauling and delivery contracts from the mobiGlas, since they need little gear and none of your own cash. Hand mining with a multi-tool and an OreBit attachment, or scraping wrecks with a Cambio-Lite attachment, also start cheap. Trading needs your own money to buy the cargo first, and you can lose it, so leave that until you have money to spare.',CARGO),
)
COMPILED=tuple((title,re.compile(pattern,re.I),text,source,(seen or [VERSION])[0]) for title,pattern,text,source,*seen in NOTES)
ASKING=re.compile(r'\b'+HOW+r'\b',re.I)
# Prices, places, rankings and the player's own numbers belong to other advisors.
OTHER=re.compile(r"\b(?:best|nearest|closest|cheapest|worth|sell|which ship|what ship|missions? (?:give|for|are|pay)|how (?:much|many|long|far|fast|big))\b",re.I)


SELLING=re.compile(r'\b(?:how|where) (?:do|can|would|should) (?:i|we) sell\b(?=(?: \w+){0,2} (?:ores?|gems?|minerals?)\b)',re.I)


def picks(question,limit=2):
    """Evidence rows shaped like Knowledge.search for a how-to or what-is question, else []. Pure."""
    if not isinstance(question,str) or len(question)>400:return []
    q=question.replace('\u2019',"'")
    money=COMPILED[-1]
    asked=SELLING.sub('',q)   # "how do i sell my ore" is a how-to; other selling questions belong to the price advisor
    if money[1].search(q) or not ASKING.search(q) or OTHER.search(asked):
        return [('field_notes',money[0],money[2],money[3],money[4])] if money[1].search(q) else []
    return [('field_notes',title,text,source,version) for title,pattern,text,source,version in COMPILED if pattern.search(q)][:limit]


# The model twice said that healing or logging out in a bed moves the respawn point, so these plain questions are answered as written.
TIERS={'1':('all injuries, severe ones included','750 million km'),'2':('minor and moderate injuries','8,000 km'),'3':('minor injuries','50 km')}
BEDS_ASKED=re.compile(r"(?:what(?: is|'s| does)|what do) (?:(?:a|an|the) )?(?:(?:tier ?|t)(?P<tier>[123]) )?med(?:ical)? ?beds?(?: do)?"
                      r"|how (?:do|can) i (?:set|change) my (?:respawn|regeneration|regen|spawn) (?:point|location)",re.I)
LOGOUT_ASKED=re.compile(r"how (?:do|can) i (?:log ?(?:out|off)(?: safely| in (?:a |my )?(?:ship )?bed)?|bed ?log)|what (?:does|is) bed ?log(?:ging)?(?: do)?",re.I)


def said(question):
    """The whole answer to a plain question about med beds or logging out, else None. Pure."""
    if not isinstance(question,str) or len(question)>120:return None
    q=question.replace('\u2019',"'").strip().rstrip('?.! ')
    notes={title:text for title,_,text,_,_ in COMPILED}
    if LOGOUT_ASKED.fullmatch(q):return notes['Logging out in a ship bed']
    asked=BEDS_ASKED.fullmatch(q)
    if not asked:return None
    if not asked['tier']:return notes['Medical beds and respawning']
    heals,reach=TIERS[asked['tier']]
    return (f"A tier {asked['tier']} med bed heals {heals}. Being healed there does not move your regeneration point: you set that yourself at the bed's medical screen. "
            f"If you set it on a ship's tier {asked['tier']} bed, it brings you back when you die within about {reach} of that bed, as long as the bed still exists and has MedGel left.")


RULE='Evidence selection: Nexus field notes, summarised from published guides that cover Alpha 5.0 and earlier. Answer from the note in plain words for a beginner, in at most a few steps.'
