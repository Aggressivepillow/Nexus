"""What each crew member may do: eight switches on their page (owner request 2026-12-22, like the skills in Wingman AI; ideas only,
none of its code).

Everything is on until the player switches it off, and only what is off is saved. A limit narrows what one member answers or does when
they are called. It never allows anything: the action gate, its limits and its confirmations stay the same for everyone. The ship
computer has no limits here, and small talk, reminders and changing what is on screen are always fine. Pure: nothing here reads the
database, speaks or sends.

A limited member's character sheet carries 'skills', the ones that are left. Without that entry everything is allowed.
"""
# key -> title, what the switch says, the refusal, how the model is told about it, the jobs it fits best.
SKILLS={
 'actions':('Ship controls','lights, doors, landing gear, power, weapons','I don\'t work the ship\'s controls. Nothing was sent.','working the ship\'s controls',('first officer','engineer')),
 'ship':('Live ship readings','shields, hull, fuel and where you are','I don\'t watch the ship\'s readings.','the live state of the ship',('engineer','first officer')),
 'gear':('Ships and gear','ship facts, loadouts, parts, your hangar and stock','Ships and gear aren\'t my department.','ships, loadouts, parts and gear',('engineer','quartermaster')),
 'trade':('Trading and prices','trade runs, prices, shops, mining and refining','Trading isn\'t my department.','trading, prices and shops',('quartermaster',)),
 'travel':('Missions and travel','missions, routes, refuelling, events and what to do next','Missions and travel aren\'t my department.','missions, routes and places to go',('navigator','first officer')),
 'combat':('Fighting advice','how to fight, enemy ships, missiles','Fighting isn\'t my department.','fighting',('gunner',)),
 'lore':('Lore and people','history, aliens, creatures, companies, rumors','Lore isn\'t my department.','history, aliens, creatures and companies',('science officer',)),
 'memory':('Your history','what you asked Nexus to remember, earlier talks, session and money logs','I don\'t keep your history.','what the player said, did or asked to remember before',('first officer',)),
}
UNKNOWN='That isn\'t something I handle.'
# Slash command -> skill. The rest follow their Planner category; one that is in neither counts as off for a limited member.
VERBS={**{v:'ship' for v in ('/status','/resource-watch')},
 **{v:'gear' for v in ('/ship','/compare','/loadout','/resources','/fit','/maintenance','/condition-set','/ship-readiness','/redundancy','/ship-signatures','/configuration-report','/hangar','/hangar-add',
   '/hangar-remove','/hangar-recommend','/hangar-availability','/hangar-availability-set','/hangar-available-compare','/inventory','/inventory-find','/inventory-move','/inventory-set','/rank','/pledge-set',
   '/pledges','/ccu-estimate','/ccu-value','/ccu-hangar','/ccu-chain','/keybind-sheet','/keybind-set','/keybinds','/sticks','/item-categories','/item-fields','/item-find','/item-compare')},
 **{v:'trade' for v in ('/trade','/route','/prices','/refinery-yields','/item-value','/item-sell','/mining','/salvage')},
 **{v:'travel' for v in ('/missions','/missions-standing','/progress','/mission-board','/practice-plan','/navigate','/recommend','/activity-compare','/expedition-show','/briefing','/daily-briefing',
   '/location-info','/find-facility','/local-time','/events','/event-set','/event-remove','/crew-board','/crew-operation-briefing','/operation-review','/operation-decision','/operation-context','/operation-preflight',
   '/reputation','/standing-set','/efficiency')},
 **{v:'combat' for v in ('/combat','/training','/threat-report','/threats','/threat-report-source')},
 **{v:'lore' for v in ('/explore-mode','/orgs','/org-set','/patch-notes','/patch-priorities','/guide')},
}
CATEGORIES={'Crew & player records':'memory','Trading & procurement':'trade','Engineering & outfitting':'gear','Knowledge & exploration':'lore','Navigation & fuel':'travel','Missions & professions':'travel',
            'Combat & weapons':'combat'}
FREE=frozenset(('/help','/planner-help','/remind','/reminders','/remind-cancel','/remind-clear'))
ROUTES={'crime':'trade','market':'trade','deal':'trade','trade':'trade','trade_more':'trade','work':'travel','events':'travel','base':'travel','refuel':'travel','service':'travel','contracts':'travel','sun':'travel','sighting':'travel','claim':'gear','gun':'gear',
        'signature':'gear','org':'lore','fight':'combat','recap':'memory','night':'memory'}      # copilot_voice.route
TALK={'multi':'actions','undo':'actions','power':'actions','cargo':'gear',**{k:'memory' for k in ('recall','remember','forget','note','recap')}}      # conversation.kind
# understand.USES (what the local model may pick for the player's own words) -> skill.
USES={'my_ship':'ship','refuel':'travel','service':'travel','trade_run':'trade','earn':'travel','plan':'travel','contracts':'travel','fight':'combat','escape':'combat','hide':'gear','ship_part':'gear',
      'gun':'gear','price':'trade','buy':'trade','sell':'trade','claim':'gear','compare':'gear','earned':'memory','events':'travel'}
RECORDS=(('ships','gear'),('vehicles','gear'),('items','gear'),('blueprints','gear'),('commodities','trade'),('shops','trade'),('locations','travel'),('missions','travel'),
         ('galactapedia','lore'),('lore','lore'),('comm_links','lore'),('lifeforms','lore'),('creatures','lore'),('npcs','lore'),('manufacturers','lore'))


def clean(off):
    """The switched-off skills in a fixed order. off: a list of keys, or the comma-separated text from the database. Unknown ones are dropped."""
    keys=off.split(',') if isinstance(off,str) else [k for k in off if isinstance(k,str)] if isinstance(off,(tuple,list,set,frozenset)) else []
    return tuple(k for k in SKILLS if k in keys)


def left(off):return tuple(k for k in SKILLS if k not in off)


def allowed(sheet,skill):
    """May whoever has this character sheet use skill? None (the ship computer) and a sheet without 'skills' may do everything."""
    return not sheet or 'skills' not in sheet or skill in sheet['skills']


def verb_skill(verb):
    """The skill a slash command belongs to, '' for one everybody may use, None for an unknown one."""
    if verb in FREE:return ''
    if verb in VERBS:return VERBS[verb]
    from .planner_catalog import ENTRIES
    return next((CATEGORIES.get(e.category) for e in ENTRIES if e.verb==verb),None)


def tool_allowed(sheet,command):
    """May they run this slash command? For lists of tools a model picks from, too: leave out what is not allowed."""
    if not sheet or 'skills' not in sheet:return True
    words=command.split(None,1);skill=verb_skill(words[0].lower()) if words else None
    return skill=='' or skill in sheet['skills']


def uses(sheet):
    """The USES the model may pick from for them, or None for all."""
    return None if not sheet or 'skills' not in sheet else {name for name,skill in USES.items() if skill in sheet['skills']}


def record_allowed(sheet,category):
    skill=next((s for start,s in RECORDS if category.startswith(start)),None)
    return skill is None or allowed(sheet,skill)


def refusal(skill,helper=''):
    """What they say instead. helper: the name of somebody on duty who may do it."""
    return (SKILLS[skill][2] if skill in SKILLS else UNKNOWN)+f' Ask {helper+" or " if helper else ""}your ship computer.'


def helper(skill,who,crew):
    """The name of the best other member for skill, or ''. Never the traffic controller: everybody else goes first there."""
    if skill not in SKILLS:return ''
    able=[m for m in crew if m.enabled and not m.control and m.id!=who.id and skill not in m.off]
    return min(able,key=lambda m:m.job not in SKILLS[skill][4]).name if able else ''


def denied(sheet,skill):
    """The refusal when skill is off on this sheet, else None."""
    return None if allowed(sheet,skill) else refusal(skill,sheet.get('helpers',{}).get(skill,''))


def denied_command(sheet,command):
    """The refusal when a slash command is off on this sheet, else None."""
    if tool_allowed(sheet,command):return None
    skill=verb_skill(command.split(None,1)[0].lower())
    return refusal(skill,sheet.get('helpers',{}).get(skill,''))


def prompt(sheet):
    """One line for the model about what is off, or ''."""
    off=[SKILLS[k][3] for k in SKILLS if not allowed(sheet,k)]
    if not off:return ''
    return ' You do not handle: '+'; '.join(off)+'. When the question is about one of these, say in one sentence that it is not your job and to ask the ship computer. Do not answer it from general knowledge.'
