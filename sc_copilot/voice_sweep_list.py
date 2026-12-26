"""The sentences of the long voice check (voice_sweep.py), grouped by what Nexus should do with each.

A head line is "expected | group name". "answer" means answered from saved data without the AI model, "model" means the
AI model writes it, "action ID" means that one game action is picked (never sent here), the rest name the part of Nexus
that takes the sentence. Add a line when something said in play was not understood.
"""
LIST='''
answer|Ship prices
what does a Cutter cost
how much is an Arrow going to run me
where can I purchase a Nomad
who sells the Aurora
how much for a MOLE
what would a Hull C set me back
where do I get a Cutlass Red
what is the price of a Carrack
how much does a Raft cost
which ships can I get for 2 million aUEC
what can I afford with 800 thousand
what is the priciest ship
which ship costs the least
answer|Choosing a ship
what is a good first ship
which ship should a new player get
what is a good beginner ship for mining
what is the strongest fighter
which light fighter is best
what is the best ship for solo salvage
what is the best cargo ship
which ship carries the most
what does RSI make
what ships are made by Origin
which medical ship is best
what is the quickest ship
which ship is best for bounties
answer|One ship
how much can a Hull A carry
what is the top speed of the Sabre
who builds the Vulture
how many crew does the Hammerhead need
how long is the Cutlass Black
what guns does the Arrow have
does the Apollo Medivac have a med bed
what shields are on the Gladius
which quantum drive is on the Freelancer
what is the Prospector good for
what is the pitch of the Arrow
tell me the stats on the Vulture
how much hull does the Carrack have
how many SCU does the C1 Spirit hold
answer|Parts and gear
which size 1 shield is best
which size 3 quantum drive is best
what is the best shotgun
what is the best light armor
where can I buy a helmet
who sells mining lasers
where do I get a tractor beam
where can I purchase flight suits
how much is a size 2 shield
answer|Selling
who buys Quantainium
how much does Titanium sell for
where do I sell Gold
what is the price of Agricium
where can I unload Laranite
answer|Trading and money
what is a good trade route with 32 SCU
what cargo should I run with 96 SCU
best trade from Lorville with 46 SCU
are there any bounty missions
is it better to trade or run missions
answer|Places
which planets are in Pyro
what moons orbit ArcCorp
how many moons does Hurston have
where do I mine Bexalite
where does Hadanite spawn
what ores are on Aberdeen
what can you mine on Wala
where is Dumper's Depot
what is the distance from Crusader to ArcCorp
answer|Services
where is the closest refuel to ArcCorp
I need fuel near microTech
where can I get repairs near Hurston
closest clinic to Crusader
where can I get fuel
is there a hospital near Area18
what is the claim time on a Vulture
how long does it take to claim a Carrack
answer|Time of day
is it day or night at Area18
is it dark at Lorville
what time is it at Orison
when is sunrise at New Babbage
answer|Organizations
how does someone join an org
what does it cost to make an org
how many orgs can one player be in
which gangs run Pyro
where are the guild halls
answer|Fighting and staying hidden
how do I shake a missile
any dogfighting tips
how do I beat an Arrow
how do I sneak past people
what does EM signature mean
what does IR signature mean
answer|About Nexus
what is your name
what are you able to do
answer|Med beds and logging out
what does a tier 1 med bed do
what can a tier 3 bed treat
what are med beds for
how do I change my respawn point
what is the safe way to log out
what happens when I bed log
model|How things work
how does quantum travel work
how do I park my ship
how do I leave the hangar
how do I file an insurance claim
how does mining work
how does refining work
how does salvaging work
how do I clear my crimestat
what do I do about a fine
how do I travel to Pyro
how do I pick someone up who is down
how do I get away from a quantum trap
what does a distortion weapon do
how do I transfer aUEC
how do Wikelo trades work
where do missions come from
how does ship storage work
how do I open a looted crate
how does armor protect me
how does hunger work
what is a good money loop
how does the mobiGlas work
how do elevators work at a station
how do I retrieve a ship
how does renting work
how do groups and parties work
how does cargo loading work
model|Lore
what is the history of Stanton
tell me about the Vanduul
what does the UEE do
tell me about Nyx
who founded ArcCorp
what is the story of Messer
who are the Banu
what happened to Terra
state|Questions about the ship right now
is the landing gear down
is the gear up
are the doors unlocked
are the doors shut
are the lights off
are the shields on
are the engines running
how much fuel is left
what is my quantum fuel at
how fast am I going
has the quantum drive spooled
status|Questions about me right now
do I have a crimestat
how much money do I have
where are we
body|My body
am I injured
am I losing blood
how healthy am I
am I hungry
do I need water
how much air do I have
blackbox|What just happened
what damaged us
action v_lights|Lights
toggle the lights
switch the lights on
action v_deploy_landing_system|Landing gear down
extend the landing gear
action v_retract_landing_system|Landing gear up
retract the landing gear
stow the gear
pull the gear up
action v_open_all_doors|Doors open
open up the doors
action v_close_all_doors|Doors close
close all doors
shut the doors
action v_lock_all_doors|Lock
lock every door
action v_unlock_all_doors|Unlock
unlock all doors
action v_flightready|Flight ready
make us flight ready
start her up
action v_weapon_countermeasure_decoy_launch|Flares
deploy flares
action v_weapon_countermeasure_noise_launch|Chaff
deploy chaff
launch noise
action v_set_scan_mode|Scan mode
go to scan mode
action v_invoke_ping|Ping
scanner ping
activate a scanner ping
action v_toggle_qdrive_engagement|Quantum drive
spool the quantum drive
start the quantum jump
action v_power_set_on|Power on
turn the power on
power up the ship
action v_power_set_off|Power off
cut all power
power everything down
action v_power_set_shields_on|Shields on
raise shields
bring the shields up
action v_power_set_shields_off|Shields off
lower shields
drop the shields
action v_power_set_weapons_off|Weapons off
turn off the weapons
action v_power_set_thrusters_off|Engines off
shut off the engines
action v_engineering_assignment_shields_increase|Power to shields
boost the shields
put power into shields
action v_engineering_assignment_weapons_increase|Power to weapons
divert power to weapons
action v_engineering_assignment_engine_increase|Power to engines
divert power to engines
action v_engineering_assignment_reset|Reset power
reset my pips
even out the power
action v_ifcs_toggle_cruise_control|Cruise control
turn on cruise control
action v_self_destruct|Never sent without your yes
start self destruct
action v_eject|Never sent without your yes
eject now
stop|Stop talking
stop
quiet please
that's enough
handy|Say again and your list
repeat that
talk faster
add a new cooler to my list
read my list
tick off new cooler
answer|Can my laser break it
can my laser crack a 8000 kg rock with 20 percent resistance
can an Arbor break a 5000 kg rock with 10 percent resistance
will my laser break this one
hauling|Hauling stops
what hauling stops do I have
where is my next hauling stop
forget my hauling stops
music|Music
skip this song
pause my music
go back a song
timer|Reminders
remind me in 20 minutes to sell my ore
set a 3 minute timer
list my reminders
web|Web search
search the web for Star Citizen server status
'''
