"""The sentences of the long voice check (voice_sweep.py), grouped by what Nexus should do with each.

A head line is "expected | group name". "answer" means answered from saved data without the AI model, "model" means the
AI model writes it, "action ID" means that one game action is picked (never sent here), the rest name the part of Nexus
that takes the sentence. Add a line when something said in play was not understood.
"""
LIST='''
answer|Ship prices
how much is a Titan
what does an Avenger Titan go for
where can I buy a Vulture
who has the Prospector for sale
what would a Freelancer set me back
how expensive is the Constellation Andromeda
what is the cost of a Cutter
where do they sell the Pisces
how much money is a Zeus CL
what ships can I afford with 1 million aUEC
what can I buy with 500 thousand
which ship is the priciest one
what is the lowest priced ship
answer|Choosing a ship
what is the best starter ship
what should I buy as my first ship
what is a good starter for hauling
what is the toughest fighter
what is the best heavy fighter
which ship is good for salvaging
which ship has the most cargo
what is the biggest cargo ship
which ships does Drake make
what does Anvil build
which ship is best for medical work
which ship flies the fastest
what is a good ship for bounty hunting
answer|One ship
what is the cargo of the Cutlass Black
how quick is the Gladius
what company makes the Mantis
how many people crew the Reclaimer
what are the dimensions of the Corsair
what weapons are on the Hornet
does the Cutlass Red have a medical bed
which shield does the Prospector use
what quantum drive does the Avenger Titan come with
what is the Vulture used for
what is the hull health of the Gladius
what is the claim time on a Cutlass
give me all the stats for the Arrow
how much can the MOLE carry
answer|Parts and gear
what is the best size 2 shield
what is the best size 1 quantum drive
which sniper rifle is best
which heavy armor is best
where can I get a sniper rifle
where do they sell mining gadgets
who sells a tractor attachment
where can I find an undersuit
what does a size 1 cooler cost
answer|Selling
where do I sell Beryl
who buys Titanium
what is Gold selling for
how much do they pay for Agricium
best place to sell Laranite
answer|Trading and money
what is the best trade run with 66 SCU
what can I haul with 120 SCU
what is a good route from Area18 with 16 SCU
are there any hauling missions
answer|Places
which planets are in Nyx
how many moons does Crusader have
how many moons does ArcCorp have
where can I mine Agricium
where can I find Aphorite
what can I mine on Lyria
what is on Daymar to mine
where is Tammany and Sons
how far is Hurston from microTech
answer|Services
where is the closest refuel to Area18
closest fuel to Crusader
where can I repair near ArcCorp
where is the nearest hospital to Lorville
where can I repair my ship
is there a clinic near New Babbage
how long to claim a Gladius
what is the expedite fee for a Cutlass Black
answer|Time of day
is it night at New Babbage
is it light out at Area18
what time is it at Lorville
when is sunset at Lorville
answer|Organizations
how can I start an org
how much is it to create an org
how many orgs can I join
what gangs are in Stanton
where is the nearest guild hall
answer|Fighting and staying hidden
how do I avoid a missile
how do I get better at dogfighting
how do I beat a Hornet
how do I stay hidden on foot
what is an EM signature
what is a cross section signature
answer|About Nexus
what should I call you
what can you help with
answer|Med beds and logging out
what can a tier 2 med bed treat
what does a tier 1 bed do
what is a med bed for
how do I set my spawn point
what is the safest way to log out
what does logging out in bed do
model|How things work
how does quantum fuel work
how do I put my ship away
how do I take off from a hangar
how do insurance claims work
how do I start mining
how does a refinery work
how do I salvage a wreck
how do I get rid of a crime stat
how do I pay off a fine
how do I jump to Nyx
how do I revive a friend
what is a quantum interdiction
what are energy weapons good at
how do I give a friend some money
how do Wikelo contracts work
how do I find missions
where do stored ships go
how do I loot a box
how does thirst work
what is a quick way to earn money
how do I open my mobiGlas
how do I call an elevator in a hangar
how do I get my ship out
where do rented ships show up
how do I invite someone to my party
how do I load cargo boxes
model|Lore
what is the history of Pyro
who are the Xi'an
what is the Vanduul war
tell me about Terra
what was the Messer era
what is microTech the company
what happened in the Nyx system
who runs Crusader
state|Questions about the ship right now
is my gear down
are my doors closed
are the doors locked
are the lights on
are my shields on
are my engines off
how much fuel do I have
how is my quantum fuel
how fast is my ship going
is the quantum drive ready
status|Questions about me right now
am I wanted
how many credits do I have
what is my location
body|My body
am I badly hurt
am I still bleeding
what is my health
how thirsty am I
how hungry am I
how much oxygen is left
blackbox|What just happened
what damaged my ship
what just hit us
action v_lights_on|Lights
turn on the lights
turn the lights on
lights on
action v_lights_off|Lights off
lights off
action v_light_amplification_on|Night vision
turn LAMP on
enable night vision
night vision on
action v_light_amplification_off|Night vision off
night vision off
action v_deploy_landing_system|Landing gear down
lower the landing gear
deploy the gear
action v_retract_landing_system|Landing gear up
raise the landing gear
retract gear
pull the gear up
action v_open_all_doors|Doors open
open all the doors
action v_close_all_doors|Doors close
close the doors
close exterior doors
close rear ramp
close ramp
action v_lock_all_doors|Lock
lock all the doors
action v_unlock_all_doors|Unlock
unlock the doors
action v_flightready|Flight ready
flight ready
get us flight ready
flight systems ready
action v_weapon_countermeasure_decoy_launch|Flares
launch flares
drop a flare
action v_weapon_countermeasure_noise_launch|Chaff
drop chaff
release chaff
action v_set_scan_mode|Scan mode
switch to scan mode
action v_invoke_ping|Ping
ping
activate a ping
action v_toggle_qdrive_engagement|Quantum drive
engage the quantum drive
action v_power_set_on|Power on
power on
turn on all power
action v_power_set_off|Power off
power off
shut everything down
action v_power_set_shields_on|Shields on
shields on
turn the shields on
action v_power_set_shields_off|Shields off
shields off
turn off shields
action v_power_set_weapons_off|Weapons off
power down the weapons
action v_power_set_thrusters_off|Engines off
engines off
action v_engineering_assignment_shields_increase|Power to shields
more power to shields
add power to shields
max shields
action v_engineering_assignment_weapons_increase|Power to weapons
more power to weapons
action v_engineering_assignment_engine_increase|Power to engines
more power to engines
action v_engineering_assignment_reset|Reset power
reset the power
balance my power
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
talk slower
add fuel to my list
what is on my list
cross fuel off my list
answer|Can my laser break it
can my laser break a 3000 kg rock with 10 percent resistance
can a MOLE break a 9000 kg rock with 30 percent resistance
can my laser crack this rock
hauling|Hauling stops
where are my hauling stops
what is my next drop off
clear my hauling stops
music|Music
next song
pause the music
previous song
timer|Reminders
remind me in 10 minutes to check the refinery
set a 5 minute timer
what reminders do I have
web|Web search
look up the latest Star Citizen patch notes on the web
'''
