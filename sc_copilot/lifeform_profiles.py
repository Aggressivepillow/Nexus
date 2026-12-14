"""Small curated archive supplement. Never a live encounter or spawn guarantee."""

MISSION_SOURCE='https://starcitizen.tools/Mission_giver'
PROFILES={
    'creatures':{
        'Kopion':{'habitats':['Grasslands','Caves'],'origin':'Ashana','diet':'Carnivore','behavior':'Fast, hostile pack predator; adaptable to different environments.',
                  'reference_urls':['https://starcitizen.tools/Kopion']},
        'Cave Kopion':{'habitats':['Hurston','Bloom'],'behavior':'Cave-dwelling Kopion variant; verify local conditions.',
                       'reference_urls':['https://starcitizen.tools/Cave_Kopion']},
        'Valakkar':{'habitats':['Leir III','Daymar','Monox','Pyro I'],'diet':'Omnivore','behavior':'Burrowing desert worm; documented juvenile, adult and apex stages.',
                    'aliases':['Sandworm'],'origin':'Leir III','reference_urls':['https://starcitizen.tools/Valakkar']},
    },
    'npcs':{
        'Wikelo':{'species':'Banu','locations':['Stanton'],'role':'Trader and contract contact','activities':['Exchange materials for goods'],'reference_urls':['https://starcitizen.tools/Wikelo']},
        'Miles Eckhart':{'species':'Human','locations':['Lorville','Hurston'],'faction':'Eckhart Security','role':'Bounty contracting',
                         'missions':['Eckhart Security Job Op'],'reference_urls':['https://starcitizen.tools/Meet_Miles_(legal)',MISSION_SOURCE]},
        'Constantine Hurston':{'locations':['Lorville','Central Business District','Hurston'],'faction':'Hurston Dynamics','role':'Outsourcing representative','reference_urls':['https://starcitizen.tools/Constantine_Hurston']},
        'Clovus Darneely':{'locations':['Lorville','L19'],'role':'Salvage contracting','reference_urls':[MISSION_SOURCE]},
        'Tecia Pacheco':{'aliases':['Twitch'],'locations':['Area18','ArcCorp'],'role':'Illicit contracting','missions':['Dearly Departed'],'reference_urls':['https://starcitizen.tools/Dearly_Departed',MISSION_SOURCE]},
        'Ruto':{'locations':['GrimHEX','Yela'],'role':'Underworld contact','faction':'Nine Tails','reference_urls':['https://starcitizen.tools/Ruto',MISSION_SOURCE]},
        'Wallace Klim':{'locations':['GrimHEX','Yela'],'role':'Chemist and mission contact','reference_urls':['https://starcitizen.tools/Wallace_Klim',MISSION_SOURCE]},
    }
}


def enrich(category,row):
    """Fill curated archive metadata only; never overwrite an existing field."""
    profile=PROFILES.get(category,{}).get(row.get('name'))
    if profile is None:return row
    return {**profile,'profile_scope':'Community-reported lore and historical gameplay; current patch availability, location and mechanics unverified.',**row}
