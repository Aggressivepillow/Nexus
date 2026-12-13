#!/usr/bin/env python3
"""
Star Citizen AI — Interactive Advisory Co-Pilot (Updated)
Now includes expanded PvP drills, ship-specific recommended loadouts,
and the full combat guide wired in.
Uses the absolute complete knowledge base.
"""

from legacy_paths import legacy_path

import json
import os
from typing import Dict, Any

KB_PATH = legacy_path('sc_absolute_complete_kb.json')

def load_kb() -> Dict[str, Any]:
    if not os.path.exists(KB_PATH):
        print("Knowledge base not found.")
        return {}
    with open(KB_PATH) as f:
        return json.load(f)

def make_natural(text: str) -> str:
    """Apply personality system + conversational flavor."""
    try:
        from sc_ai_personality import apply_personality
        text = apply_personality(text)
    except Exception:
        pass
    text = text.replace("**", "").replace("→", "")
    # existing flavor logic can stay or be reduced
    return text.strip()
    """Conversational responses with subtle mobiGlas / HUD / ship presence flavor."""
    text = text.replace("**", "").replace("→", "")
    text = text.replace("Recommended loadout:", "For a loadout, I'd go with")
    text = text.replace("Combat advice:", "In a fight,")
    text = text.replace("Hauling advice:", "If you're hauling,")
    # Hypothetical presence flavor
    flavors = [
        "Pulling this up on your mobiGlas, ",
        "Sending this to your HUD, ",
        "From the ship systems, ",
        "Checking the local feed, ",
    ]
    if len(text) > 50 and not any(text.lower().startswith(f.lower()[:12]) for f in flavors):
        import random
        text = random.choice(flavors) + text[0].lower() + text[1:]
    return text.strip()

# Usage example in responses:
# print(make_natural(response))
    matches = [s for s in kb.get("ships", []) if name.lower() in s.get("name", "").lower()]
    if not matches:
        return f"No ship matching '{name}'."
    s = matches[0]
    cargo = s.get("cargo_capacity") or 0
    shield = s.get("shield", {}).get("hp") or 0
    power = s.get("power", {}).get("generation_segments") or 0
    scm = s.get("speed", {}).get("scm") or 0
    role = s.get("role") or "unknown"
    lines = [
        f"**{s.get('name')}** — {role}",
        f"Cargo: {cargo} SCU | Shield HP: {shield:,} | Power segments: {power} | SCM: {scm} m/s",
    ]
    # Ship-specific recommended loadout
    if "Fighter" in role or "Interceptor" in role:
        lines.append("Recommended loadout: Balanced or military shields + high-alpha or sustained weapons matching hardpoint sizes. Prioritize power to weapons/shields in combat.")
    elif "Freight" in role or cargo > 50:
        lines.append("Recommended loadout: Largest available shields + thruster-focused power. Minimal weapons for defense only.")
    elif "Racing" in role:
        lines.append("Recommended loadout: Lightest components possible. Speed over durability.")
    else:
        lines.append("Recommended loadout: Match component sizes to hardpoints. Balance power draw so shields and key systems stay online.")
    if shield > 100000:
        lines.append("Capital/tank tip: Absorb damage and manage shield faces carefully.")
    return "\n".join(lines)

def advise_weapon(name: str, kb: Dict) -> str:
    matches = [w for w in kb.get("items_WeaponGun", []) if name.lower() in w.get("name", "").lower()]
    if not matches:
        matches = [w for w in kb.get("items_WeaponPersonal", []) if name.lower() in w.get("name", "").lower()]
    if not matches:
        return f"No weapon matching '{name}'."
    w = matches[0]
    typ = "Ship" if w.get("type") == "WeaponGun" else "FPS"
    lines = [f"**{w.get('name')}** — {typ} weapon, Size {w.get('size')}"]
    if vw := w.get("vehicle_weapon"):
        dmg = vw.get("damage", {})
        alpha = dmg.get("alpha_total") or 0
        sustained = dmg.get("sustained_60s") or 0
        rng = vw.get("range") or 0
        lines.append(f"Alpha {alpha:.0f} | Sustained 60s {sustained:.0f} | Range ~{rng} m")
        if rng > 2500:
            lines.append("→ Long-range. Good for kiting or sniping.")
        elif rng > 1200:
            lines.append("→ Medium-range workhorse.")
        else:
            lines.append("→ Close-range. High alpha favors peeks.")
    return "\n".join(lines)

def advise_find(query: str, kb: Dict) -> str:
    ql = query.lower()
    if any(k in ql for k in ["highest damage", "alpha", "per shot", "highest alpha"]):
        from sc_ai_item_finder import find_highest_alpha_weapon
        return find_highest_alpha_weapon(kb)
    if any(k in ql for k in ["stealth armor", "light armor", "stealth combat"]):
        from sc_ai_item_finder import find_stealth_armor
        return find_stealth_armor(kb)
    if any(k in ql for k in ["best regen", "highest regen", "regen shield"]):
        from sc_ai_item_finder import find_best_regen_shield
        return find_best_regen_shield(kb)
    if any(k in ql for k in ["cooler", "best cooler", "cooling"]):
        coolers = kb.get("items_Cooler", [])[:5]
        return "**Sample coolers**\n" + "\n".join(f"- {c.get('name')} (S{c.get('size')})" for c in coolers)
    if any(k in ql for k in ["power plant", "powerplant"]):
        plants = kb.get("items_PowerPlant", [])[:5]
        return "**Sample power plants**\n" + "\n".join(f"- {p.get('name')} (S{p.get('size')})" for p in plants)
    if any(k in ql for k in ["clothing", "clothes", "undersuit"]):
        clothes = kb.get("items_Char_Clothing_Torso_1", [])[:5]
        return "**Sample clothing**\n" + "\n".join(f"- {c.get('name')}" for c in clothes)
    if any(k in ql for k in ["price", "deal", "cheapest", "best deal", "buy"]):
        from sc_ai_price_finder import best_deal_commodity, best_deal_ship
        if any(k in ql for k in ["ship", "gladius", "sabre", "freelancer"]):
            return best_deal_ship(query)
        return best_deal_commodity(query)
    return "Try: 'highest damage weapon', 'stealth armor', 'best deal on gold', 'price of gladius'"

def advise_pvp(query: str = "") -> str:
    return """**PvP Combat Guide / Training**

**Expanded Drills**
1. Power Triangle Speed Drill — Switch full-weapons → full-shields → full-thrusters in <1.5s. Repeat 20 times.
2. Shield Face Callout Drill — In a fight, verbally call the damaged face and rebalance within 2 seconds.
3. Missile Break Sequence — On lock tone: flares + hard vector change + consider going cold. Practice until automatic.
4. Range Band Discipline — Only fire when inside your weapon’s effective range. Reset if you drift out.
5. Disengage Drill — Practice dumping all power to thrusters and boosting away while managing remaining shields.

**Ship-Specific Loadout Themes**
- Light/Medium Fighters: High-SCM + balanced shields + alpha or sustained weapons.
- Heavy Fighters / Capitals: Max shield HP + sustained pressure weapons + careful power management.
- Haulers: Largest shields + thruster priority. Weapons only for deterrence.
- Stealth: Low-signature components + power discipline to stay cold.

**Core Rules**
- Power management wins more fights than raw DPS.
- Know your missile lock ranges and countermeasures.
- Match weapon range to engagement distance.
- Rebalance shield faces constantly.

Ask me about a specific ship for tailored loadout advice."""

def interactive(kb: Dict):
    print("=== Star Citizen AI Co-Pilot (Interactive) ===")
    print("Ask about ships, weapons, or type 'pvp' / 'guide' / 'drills' for combat training.")
    print("Type 'quit' to exit.\n")
    while True:
        try:
            q = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q or q.lower() in ("quit", "exit", "q"):
            print("Co-pilot: Fly safe.")
            break
        ql = q.lower()
        if any(k in ql for k in ["grpc", "telemetry api", "live telemetry"]):
            from sc_ai_grpc_telemetry import telemetry_status
            response = telemetry_status()
        elif any(k in ql for k in ["start background", "stop background", "key press", "wake word"]):
            from sc_ai_final_polish import start_background_service, stop_background_service, execute_keybind_local, WAKE_WORD_STUB
            if "start background" in ql:
                response = start_background_service()
            elif "stop background" in ql:
                response = stop_background_service()
            elif "key press" in ql or "press" in ql:
                response = execute_keybind_local(q)
            else:
                response = WAKE_WORD_STUB
        elif any(k in ql for k in ["fps combat", "quantum nav", "economy loop", "systems interaction", "org tools", "patch update", "audio cues", "player market"]):
            from sc_ai_less_explored import (fps_combat_depth, quantum_navigation, economy_loops, ship_systems_interaction,
                                             org_social_tools, patch_automation, audio_visual_cues, player_markets)
            if "fps" in ql:
                response = fps_combat_depth()
            elif "quantum" in ql or "nav" in ql:
                response = quantum_navigation()
            elif "economy" in ql:
                response = economy_loops()
            elif "systems" in ql:
                response = ship_systems_interaction()
            elif "org" in ql:
                response = org_social_tools()
            elif "patch" in ql:
                response = patch_automation()
            elif "audio" in ql or "visual" in ql:
                response = audio_visual_cues()
            else:
                response = player_markets()
        elif any(k in ql for k in ["briefing", "daily", "wake", "background", "smarter explore"]):
            from sc_ai_final_qol import daily_briefing, smarter_explore, BACKGROUND_SERVICE, WAKE_WORD
            if "briefing" in ql or "daily" in ql:
                response = daily_briefing()
            elif "smarter" in ql or "explore" in ql:
                response = smarter_explore(q)
            elif "background" in ql:
                response = BACKGROUND_SERVICE
            else:
                response = WAKE_WORD
        elif any(k in ql for k in ["racing", "medical depth", "data running", "fuel management", "boarding", "base building", "mission giver", "insurance", "group", "event", "invictus", "iae"]):
            from sc_ai_additional_systems import (racing_advice, medical_depth, data_running, fuel_management,
                                                  boarding_advice, base_building, mission_giver_rep, insurance_economy,
                                                  group_gameplay, event_content)
            if "racing" in ql:
                response = racing_advice()
            elif "medical" in ql:
                response = medical_depth()
            elif "data" in ql or "hack" in ql:
                response = data_running()
            elif "fuel" in ql:
                response = fuel_management()
            elif "boarding" in ql:
                response = boarding_advice()
            elif "base" in ql or "outpost" in ql:
                response = base_building()
            elif "giver" in ql:
                response = mission_giver_rep()
            elif "insurance" in ql:
                response = insurance_economy()
            elif "group" in ql or "org play" in ql:
                response = group_gameplay()
            else:
                response = event_content()
        elif any(k in ql for k in ["maintenance", "repair system", "engineering", "wear", "rmc"]):
            from sc_ai_maintenance import maintenance_overview, maintenance_for_ship
            response = maintenance_for_ship(q) if any(s in ql for s in ["sabre", "gladius", "ship"]) else maintenance_overview()
        elif any(k in ql for k in ["combo", "availability", "threat", "repair", "claim", "reputation mission"]):
            from sc_ai_next_tier import (combo_planner, ship_availability, threat_level, repair_reminder, show_claims, reputation_missions)
            if "combo" in ql:
                response = combo_planner()
            elif "availability" in ql or "ships i" in ql:
                response = ship_availability()
            elif "threat" in ql:
                response = threat_level(q)
            elif "repair" in ql:
                response = repair_reminder()
            elif "claim" in ql:
                response = show_claims()
            else:
                response = reputation_missions()
        elif any(k in ql for k in ["mission efficiency", "best missions", "chain missions", "efficient missions"]):
            from sc_ai_mission_efficiency import mission_efficiency_advice
            role = "bounty" if "bounty" in ql else "haul" if "haul" in ql else "general"
            response = mission_efficiency_advice(role)
        elif any(k in ql for k in ["what now", "what should", "reputation", "org", "buyback", "ccu", "execute"]):
            from sc_ai_final_features import what_now, show_reputation, set_reputation, buyback_ccu_summary, execute_keybind
            if "what now" in ql or "what should" in ql:
                response = what_now()
            elif "reputation" in ql or "org" in ql:
                response = show_reputation()
            elif "buyback" in ql or "ccu" in ql:
                response = buyback_ccu_summary()
            elif "execute" in ql:
                response = execute_keybind(q)
            else:
                response = what_now()
        elif any(k in ql for k in ["rsi", "import hangar", "rsi status"]):
            from sc_ai_rsi_import import rsi_status, import_rsi_json
            if "import" in ql:
                response = "Place your RSI hangar export JSON in the project folder and tell me the filename to import."
            else:
                response = rsi_status()
        elif any(k in ql for k in ["hangar", "inventory", "my ships", "add ship", "add item"]):
            from sc_ai_hangar import show_hangar, search_inventory, add_ship, add_item
            if "add ship" in ql:
                response = add_ship(q.replace("add ship", "").strip() or "Unknown")
            elif "add item" in ql:
                response = add_item(q.replace("add item", "").strip() or "Item")
            elif "search" in ql or any(w in ql for w in ["shield", "weapon", "ship"]):
                response = search_inventory(q)
            else:
                response = show_hangar()
        elif any(k in ql for k in ["loadout sim", "simulate loadout", "mission board", "session", "execute", "community"]):
            from sc_ai_expansion_suite import (loadout_simulator, mission_board, load_session, execute_keybind, community_hooks)
            if "loadout" in ql:
                response = loadout_simulator(q, "pvp", kb)
            elif "mission" in ql:
                response = mission_board("fighter", kb)
            elif "session" in ql:
                response = str(load_session())
            elif "execute" in ql:
                response = execute_keybind(q)
            else:
                response = community_hooks()
        elif any(k in ql for k in ["explore on", "explore off"]):
            from sc_ai_hint_mode import set_explore_mode
            response = set_explore_mode("off" not in ql)
        elif os.path.exists(legacy_path('explore_mode.flag')) and any(k in ql for k in ["best", "good", "recommend", "sniper", "weapon", "armor"]):
            from sc_ai_hint_mode import explore_response
            response = explore_response(q, kb)
        elif any(k in ql for k in ["telemetry", "overlay", "multi-crew", "multicrew", "keybind", "binds", "hardpoint tree"]):
            from sc_ai_polish import (telemetry_advice, enhanced_telemetry, overlay_status,
                                      multi_crew_status, show_binds, hardpoint_tree_note)
            if "telemetry" in ql:
                response = telemetry_advice(enhanced_telemetry(q))
            elif "overlay" in ql:
                response = overlay_status()
            elif "multi" in ql:
                response = multi_crew_status()
            elif "bind" in ql:
                response = show_binds()
            else:
                response = hardpoint_tree_note(q)
        elif any(k in ql for k in ["mining", "salvage", "bounty", "hacking", "medical", "ems", "towing", "hauling", "exploration", "job"]):
            from sc_ai_jobs import job_advisor, list_jobs
            if "job" in ql and len(ql) < 10:
                response = list_jobs()
            else:
                response = job_advisor(q, kb)
        elif any(k in ql for k in ["warning", "proactive", "exact loadout", "signature", "debrief", "keybind", "fuel", "range", "overlay"]):
            from sc_ai_remaining_features import (proactive_warning, exact_loadout, signature_calculator,
                                                  voice_debrief, get_binds, fuel_range_estimator)
            if "warning" in ql or "missile" in ql:
                response = proactive_warning("missile_lock")
            elif "loadout" in ql:
                response = exact_loadout(q, "pvp", kb)
            elif "signature" in ql:
                response = signature_calculator(["cooler", "shield"])
            elif "debrief" in ql:
                response = voice_debrief(["Fight complete"])
            elif "keybind" in ql or "bind" in ql:
                response = get_binds()
            elif "fuel" in ql or "range" in ql:
                response = fuel_range_estimator(80, q)
            else:
                response = "Overlay mode notes available in remaining features."
        elif any(k in ql for k in ["mining", "salvage", "mission", "loadout", "rank", "route", "shopping", "macro", "after action", "combat mode"]):
            from sc_ai_full_feature_suite import (mining_advisor, mission_recommender, loadout_optimizer,
                                                  rank_tracker, route_planner, shopping_list, run_macro, after_action)
            if "mining" in ql or "salvage" in ql:
                response = mining_advisor(q, kb)
            elif "mission" in ql:
                response = mission_recommender("fighter", kb=kb)
            elif "loadout" in ql:
                response = loadout_optimizer(q, "pvp", kb)
            elif "rank" in ql:
                response = rank_tracker()
            elif "route" in ql:
                response = route_planner("here", q)
            elif "shopping" in ql or "buy" in ql:
                response = shopping_list(q)
            elif any(k in ql for k in ["stealth", "go dark", "going dark", "lights out"]):
                from sc_ai_full_feature_suite import full_stealth_mode
                response = full_stealth_mode(q, kb)
            elif "confirm self destruct" in ql or "confirm self-destruct" in ql:
                from sc_ai_full_feature_suite import self_destruct_mode
                response = self_destruct_mode(confirmed=True)
            elif "self destruct" in ql or "self-destruct" in ql:
                from sc_ai_full_feature_suite import self_destruct_mode
                response = self_destruct_mode(confirmed=False)
            elif "macro" in ql or "combat mode" in ql:
                response = run_macro("combat mode")
            elif "after" in ql or "post combat" in ql or "systems check" in ql:
                from sc_ai_full_feature_suite import post_combat_systems_check
                response = post_combat_systems_check(q)
            else:
                response = after_action(["Session reviewed"])
        elif any(k in ql for k in ["fps", "railgun", "rocket", "anti vehicle", "against tank", "fps weapon"]):
            from sc_ai_fps_vs_vehicle import fps_anti_vehicle_advice
            response = fps_anti_vehicle_advice(q, kb)
        elif any(k in ql for k in ["training", "train", "tips against", "how to fight", "combat tips"]):
            from sc_ai_combat_training import combat_training
            response = combat_training(q, kb)
        elif any(k in ql for k in ["damage", "guns big enough", "too small", "can i damage", "attacking"]):
            from sc_ai_damage_assess import assess_damage
            # Simple parse: assume last word is target if not specified
            response = assess_damage(["Repeater"], q, kb)  # placeholder; can be expanded
        elif any(k in ql for k in ["landing", "missile", "power", "quantum", "flares", "gear", "lights", "flashlight", "helmet", "medpen", "crouch", "reload", "mobiglas", "vtol", "scan", "target", "inventory", "map", "action", "press"]):
            from sc_ai_final_polish import execute_action
            response = execute_action(q)
            from sc_ai_actions import execute_action
            response = execute_action(q)
        elif any(k in ql for k in ["highest", "best", "stealth", "regen", "cooler", "clothing", "find", "power plant", "price", "deal"]):
            response = advise_find(q, kb)
        elif any(k in ql for k in ["pvp", "guide", "drill", "training", "combat guide"]):
            response = advise_pvp()
        elif any(k in ql for k in ["weapon", "repeater", "cannon", "gun"]):
            response = advise_weapon(q, kb)
        else:
            response = advise_ship(q, kb)
        print(f"Co-pilot: {make_natural(response)}\n")

def main():
    kb = load_kb()
    if not kb:
        return
    print(f"Loaded absolute KB ({len(kb.get('ships',[]))} ships)")
    interactive(kb)

if __name__ == "__main__":
    main()
