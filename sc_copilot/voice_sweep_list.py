"""The sentences of the long voice check (voice_sweep.py), grouped by what Nexus should do with each.

A head line is "expected | group name". "answer" means answered from saved data without the AI model, "model" means the
AI model writes it, "action ID" means that one game action is picked (never sent here), the rest name the part of Nexus
that takes the sentence. Add a line when something said in play was not understood.
"""
LIST='''
answer|Ship prices
how much is an Avenger Titan
how much does a Gladius cost
where can I buy a Cutlass Black
where do I buy a Prospector
how much is a C2 Hercules
what does a Vulture cost
where can I buy an Arrow
how much is a Freelancer
where do they sell the Carrack
what is the price of a Pisces
what ship can I buy with 1 million aUEC
what can I get for 500 thousand
what is the most expensive ship
what is the cheapest ship
answer|Choosing a ship
what is a good starter ship
what ship should I buy first
what is a good starter ship for cargo
what is the best fighter
what is the best light fighter
what is the best solo mining ship
what is the best salvage ship
what ship has the most cargo
what ships does Drake make
what does Anvil make
what is the best medical ship
what is the fastest ship
what is the best ship for bounty hunting
answer|One ship
how much cargo does a C2 Hercules hold
how fast is the Gladius
what is the top speed of the Arrow
who makes the Cutlass Black
what is the crew size of the Carrack
how big is the Carrack
how many guns does the Gladius have
does the Cutlass Red have a med bed
what shield does the Gladius come with
what is the quantum drive on the Cutlass Black
what is the role of the Vulture
pitch rate of the Gladius
all stats for the Arrow
how much health does the Hammerhead have
how much cargo can a Freelancer MAX carry
answer|Parts and gear
what is the best size 1 shield
what is the best size 2 quantum drive
what is the best rifle
what is the best pistol
what is the best sniper rifle
what is the best armor
what is the best heavy armor
what is the damage of the P4-AR
how much is a size 1 shield
where can I buy armor
where can I buy ship weapons
who sells tractor beams
where can I buy a medpen
where can I buy a multi tool
how much is a P4-AR
answer|Selling
can I sell a ship
where can I sell Quantainium
what is Gold worth
where can I sell Titanium
what is the price of Laranite
where can I sell Agricium
answer|Trading and money
best trade run with 96 SCU
what should I haul with 46 SCU
best run from Area18 with 32 SCU
what bounty missions are there
should I run missions or trade
answer|Places
what planets are in Stanton
what moons does Hurston have
what moons does Crusader have
what moons does microTech have
where can I mine Quantainium
where can I find Hadanite
what can I mine on Daymar
what can I mine on Aberdeen
where is Cubby Blast
how far is microTech from Hurston
answer|Services
where can I refuel near Hurston
where can I refuel near Crusader
where can I repair my ship near microTech
where is the nearest clinic to Hurston
where can I refuel
is there a hospital at Lorville
how long is the claim on a Carrack
how long is the claim on a Cutlass Black
answer|Time of day
is it night at Lorville
what time is it at New Babbage
is it day on Daymar
when is sunset at Area18
answer|Organizations
how do I join an org
how do I make an org
how many orgs can I be in
what gangs are in Pyro
what is a guild hall
answer|Fighting and staying hidden
how do I dodge missiles
how do I dogfight
how do I fight a Gladius
how do I stay hidden
what is EM signature
what is IR signature
answer|About Nexus
who are you
what can you do
answer|Med beds and logging out
what is a tier 1 med bed
what is a tier 2 med bed
what does a tier 3 med bed do
what is a med bed
how do I set my respawn point
how do I log out safely
what does bed logging do
model|How things work
how do I quantum travel
how do I land
how do I take off
how do I claim my ship
how do I mine
how do I refine ore
how do I salvage
how do I get rid of a crimestat
how do I pay a fine
how do I get to Pyro
how do I revive someone
how do I escape an interdiction
what is an EMP
how do I open an executive hangar
how do I send money to a friend
what is a Wikelo mission
how do I accept a mission
how do I store my ship
how do I get out of my seat
how do I loot a body
what happens to my gear when I die
how do I eat food
how do I make money fast
what does SCM mean
what is NAV mode
how do I use my mobiGlas
how do I call an elevator
how do I spawn my ship
how do I set a route on the starmap
how do I rent a ship
how do I join a party
how do I use a tractor beam
where do I sell my ore
model|Lore
what is the lore on Stanton
who are the Vanduul
what is the UEE
what is Pyro
tell me about Hurston Dynamics
who was Messer
what is the Banu
tell me about the Xi'an
where is Lorville
state|Questions about the ship right now
is my landing gear up
is my landing gear down
are my doors locked
are my doors open
are my lights on
are my shields up
is my engine on
how is my fuel
how much quantum fuel do I have
what is my speed
is quantum drive ready
gear down
gear up
status|Questions about me right now
what is my crimestat
what is my balance
where am I
body|My body
am I hurt
am I bleeding
how is my health
do I need food
am I thirsty
how is my oxygen
blackbox|What just happened
what just happened
what hit me
action v_lights|Lights
turn on the lights
turn off the lights
lights
turn the headlights on
action v_deploy_landing_system|Landing gear down
lower the landing gear
deploy landing gear
put the gear down
action v_retract_landing_system|Landing gear up
raise the landing gear
retract gear
put the gear up
action v_open_all_doors|Doors open
open the doors
open all doors
action v_close_all_doors|Doors close
close the doors
shut all the doors
action v_lock_all_doors|Lock
lock the doors
lock all doors
action v_unlock_all_doors|Unlock
unlock the doors
action v_flightready|Flight ready
flight ready
get us ready to fly
fire her up
start the ship
action v_weapon_countermeasure_decoy_launch|Flares
launch flares
drop a decoy
pop flares
action v_weapon_countermeasure_noise_launch|Chaff
launch chaff
drop noise
action v_set_scan_mode|Scan mode
scan mode
switch to scanning mode
action v_invoke_ping|Ping
ping
activate scanner ping
action v_toggle_qdrive_engagement|Quantum drive
engage quantum drive
action v_power_set_on|Power on
power on the ship
turn on all power
action v_power_set_off|Power off
turn off all power
shut down the ship
action v_power_set_shields_on|Shields on
turn on the shields
shields up
action v_power_set_shields_off|Shields off
turn off the shields
action v_power_set_weapons_off|Weapons off
power down weapons
action v_power_set_thrusters_off|Engines off
turn off the engines
action v_engineering_assignment_shields_increase|Power to shields
more power to shields
divert power to shields
action v_engineering_assignment_weapons_increase|Power to weapons
more power to weapons
action v_engineering_assignment_engine_increase|Power to engines
more power to engines
action v_engineering_assignment_reset|Reset power
reset power
balance my pips
action v_ifcs_toggle_cruise_control|Cruise control
toggle cruise control
action v_self_destruct|Never sent without your yes
self destruct
action v_eject|Never sent without your yes
eject
stop|Stop talking
stop talking
be quiet
shut up
handy|Say again and your list
say that again
speak slower
add quantum fuel to my list
what's on my list
tick off quantum fuel
answer|Can my laser break it
can my laser break a 12000 kg rock with 30 percent resistance
can a Helix 1 break a 9000 kg rock with 20 percent resistance
can my laser break this rock
hauling|Hauling stops
what are my hauling stops
what's my next hauling stop
clear my hauling list
music|Music
next song
pause the music
previous song
timer|Reminders
remind me in 10 minutes to check the refinery
set a timer for 5 minutes
what reminders do I have
screenshot|Screenshot
look at my screenshot
web|Web search
search the web for the latest Star Citizen patch notes
'''
