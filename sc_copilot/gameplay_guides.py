"""Original, version-neutral gameplay orientation; no copied article content or scraped sources."""
BASE='https://support.robertsspaceindustries.com/hc/en-us/articles/'
BEGINNER_HUB='https://support.robertsspaceindustries.com/hc/en-us/sections/360001757273-Beginner-Guides'
VERIFIED_ARTICLES={'360025028633-Getting-Started-in-the-Verse','16444523494423-Daily-Life-in-the-Verse'}
GUIDES={
    'getting started':('360025028633-Getting-Started-in-the-Verse',(
        'Learn the current tutorial, retrieve a ship using the available vehicle terminal, and practice takeoff and landing before accepting demanding contracts.',
        'Confirm your current game mode and patch, and consult the in-game keybinding settings rather than assuming default keys.')),
    'flight':('360002696273-Ships-and-Vehicles',(
        'Choose a vehicle suited to the task and verify its current configuration, fuel and repair status. Plan landing, docking and return access before departure.',
        'Practice navigation and flight controls in a suitable low-risk setting. Do not infer the active flight mode from an unverified observation.')),
    'mining':('360007611573-Mining-Basics',(
        'Match mining equipment to the material and inspect the scan information before applying power. Monitor the charge indicators and reduce input when approaching unsafe levels.',
        'Plan extraction capacity, processing or sale, and travel cost before starting. Check current equipment compatibility and material behavior for the installed patch.')),
    'cargo':('360034785754-Commodities',(
        'Separate owned commodity trading from contracted hauling. Verify cargo capacity, loading requirements, origin, destination, stock and demand before committing.',
        'Estimate profit after fees and risk; keep a reserve rather than committing all available credits. Market reports are not guaranteed prices or inventory.')),
    'salvage':('16444523494423-Daily-Life-in-the-Verse',(
        'Select appropriate salvage equipment, establish whether the target and task are permitted, and check the material collection and storage process.',
        'Confirm the current salvage method, processing options and sale destination in game; avoid assuming that every wreck yields the same output.')),
    'medical':('4409996816535-Healing-and-Medical-Treatment',(
        'Check character injury indicators, available treatment tools and medical access. For rescue missions, confirm pickup location, return route and security conditions.',
        'Use current in-game treatment instructions and avoid assuming an old patch’s medicine, regeneration or bed mechanics still apply.')),
    'missions':('360008918933-Missions-and-Contracts',(
        'Read contract objectives, eligibility, destination, expected equipment and payment conditions before accepting. Distinguish completion from merely reaching a marker.',
        'Recheck contract state after a disconnect or failed objective; do not assume a retry restores progress.')),
    'exploration':('16444523494423-Daily-Life-in-the-Verse',(
        'Plan a return route, verify fuel, equipment and local hazards, and record your findings with the source and time.',
        'Treat unverified locations and discoveries as leads rather than guaranteed destinations.')),
    'engineering':('360002696273-Ships-and-Vehicles',(
        'Identify the actual ship and installed equipment before using stock specifications. Review power, cooling, damage indicators and component access.',
        'Treat repair and resource recommendations as checks to perform in game; exact engineering controls and failure effects depend on the patch.')),
    'crafting':('16444523494423-Daily-Life-in-the-Verse',(
        'Verify crafting availability, recipe unlock, equipment and output in your current game build. Review blueprint ingredients and their explicit units before acquiring materials.',
        'Compare batch requirements against declared inventory with /craft-plan; use /material-discovery to find recorded relationships. Do not assume quality, tier or unit compatibility.',
        'After crafting, verify actual output and consumed materials. Record failures and costs rather than assuming completion.')),
    'ptu':('115013195927-Public-Test-Universe-PTU-FAQ',(
        'Distinguish testing builds from the production environment and verify your selected channel in the launcher.',
        'Use the exact patch and build number in comparisons. A test announcement does not establish that a feature is available in LIVE.')),
}
ALIASES={'hauling':'cargo','trading':'cargo','rescue':'medical','navigation':'flight','starter':'getting started','combat':'flight','blueprints':'crafting'}
def report(topic=''):
    topic=' '.join(topic.casefold().split())
    topic=ALIASES.get(topic,topic)
    if not topic:return 'Gameplay guide topics: '+', '.join(sorted(GUIDES))+'. Use /guide <topic>. Original orientation; patch-specific instructions require verification.'
    if topic not in GUIDES:return 'No curated guide for that topic. '+report()
    source,steps=GUIDES[topic]
    reference=BASE+source if source in VERIFIED_ARTICLES else BEGINNER_HUB
    reference_label='Official reference hub: ' if source not in VERIFIED_ARTICLES else 'Official reference: '
    return 'Gameplay guide: '+topic+' (version-neutral orientation; not validated for your current build).\n'+'\n'.join(f'{i}. {step}' for i,step in enumerate(steps,1))+'\n'+reference_label+reference+'\nVerify current game instructions and patch before relying on exact mechanics.'
