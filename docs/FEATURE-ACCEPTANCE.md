# Feature acceptance matrix — desktop-first

Baseline: uploaded 95-line feature checklist; supported runtime only. Browser-specific duplicates are retired in favor of native desktop equivalents. An implemented status means code exists, not that real Windows/game/hardware acceptance has passed. The previous Windows installer does not contain this remediation batch.

## Coverage counts

- Implemented: 26
- Partial: 50
- Missing: 2
- Desktop equivalent: 9
- Gated / deferred: 8

## Individual requirements

| ID | Original requirement | Status | Evidence / remaining gap |
|---|---|---|---|
| F001 | Interactive CLI co-pilot (sc_ai_interactive.py) | Implemented | Optional python -m sc_copilot.cli; desktop remains primary. |
| F002 | Conversational responses via make_natural() | Implemented | core.answer with Ollama and offline fallback; legacy make_natural not needed. |
| F003 | Subtle AI self-awareness flavor ("From the data I have...") | Partial | Persona prompts exist; explicit self-awareness flavor not separately tuned. |
| F004 | mobiGlas / visor HUD / ship systems presence flavor | Partial | Native companion overlay and immersive persona; no in-game HUD injection. |
| F005 | Explore Mode (immersive rumor-style / partial-knowledge answers) | Implemented | Explore preference and sourced rumor prompt; actual LLM behavior unverified. |
| F006 | Toggle for Explore Mode (explore on / explore off) | Implemented | explore on/off stored in player preferences. |
| F007 | "What should I do right now?" mode | Implemented | Exact natural-language briefing alias. |
| F008 | Daily briefing | Implemented | On-demand daily briefing alias; no scheduled delivery. |
| F009 | Absolute complete knowledge base builder (Wiki API) | Partial | Legacy builder archived; supported app imports verified snapshots and generates deltas, no complete current API harvest. |
| F010 | Full ships coverage (311 ships) | Partial | 311 supplied ship records, not proof of current complete coverage; duplicates exist. |
| F011 | Full starmap (2,034 locations) | Partial | 2034 supplied location records, not a validated route graph. |
| F012 | Full missions (1,832 missions) | Partial | 1832 supplied mission records; release/legality filters; freshness unverified. |
| F013 | Full Galactapedia + Comm-Links lore | Partial | Supplied lore records indexed; completeness/current rights not validated. |
| F014 | Item finder (highest damage, best regen shields, stealth armor, etc.) | Partial | Weapon/shield/regen ranking; generalized item field search and stealth armor missing. |
| F015 | Price & best deal finder (live UEX commodity prices) | Partial | UEX prices ranked per terminal; live endpoint unverified. |
| F016 | Ship analysis + live update function for new patches | Partial | Version-pinned paginated Wiki vehicle-only delta export; full automatic patch refresh pending. |
| F017 | Deep parameters (missiles, shields, power, cooling, etc.) | Partial | Power/cooling, ship/hardpoint and some weapon data; missing reliable parameters. |
| F018 | Deeply customizable personality system (formality, humor, verbosity, confidence, role flavor) | Implemented | Persistent five trait settings via explicit profile commands; prompt tuning, not model calibration. |
| F019 | Presets: Abathur, military, cyberpunk, casual, engineer, veteran, netrunner | Implemented | All requested named presets available; original wording, no voice cloning. |
| F020 | Iconic lines system (flight combat lingo, Warhammer-style, naval/pilot signs) | Partial | Original persona phrase library and selectable spoken sample; context-triggered phrases not yet integrated. |
| F021 | Voice samples for multiple personalities | Partial | Selectable sample for all ten presets using configured local voice; playback not hardware-tested. |
| F022 | Voice playback speed control (web UI) | Desktop equivalent | Native speech rate control; browser slider retired. |
| F023 | Browser-based voice input (Web Speech API) | Desktop equivalent | Local desktop Whisper input replaces Web Speech API. |
| F024 | Multi-crew voice synthesis sample (pilot + gunner) | Partial | Separate pilot/gunner preview buttons and scripted dialogue; no automatic multivoice sequence or recorded samples. |
| F025 | Voice personality tuning system | Partial | All ten presets have optional Piper voice mappings, with global speed and volume; Windows audio validation pending. |
| F026 | Damage assessment (weapon alpha vs target shield HP) | Partial | Combat calculator supports idealized shield break; confirm actual snapshot inputs. |
| F027 | Combat training mode (tips for fighting specific ships) | Partial | Ship snapshot practice guide and PvP drill; tailored counter analysis and current patch validation pending. |
| F028 | FPS vs ship/vehicle advice (railguns, rocket launchers, etc.) | Partial | In-game-only FPS/vehicle practice guidance; no verified weapon-specific damage comparison. |
| F029 | PvP combat guide + training drills | Partial | Arena Commander practice drill; expanded curriculum and game testing pending. |
| F030 | Ship-specific recommended loadouts | Partial | Fit candidates, custom builds; complete in-game compatibility unverified. |
| F031 | Role-based configuration advice | Partial | Role guidance for several professions; full fit optimization pending. |
| F032 | Power management advice | Partial | Power management checklist and stock generation audit; no live allocation simulation. |
| F033 | Missile defense guidance | Partial | Missile warning and countermeasure checklist; patch-specific behavior unverified. |
| F034 | Stealth mode (power management, low-signature advice, behavior tips) | Partial | Stealth guidance and candidate optimization; no live signature or game changes. |
| F035 | "Go dark" / "lights out" stealth association | Implemented | Exact natural language stealth aliases route to read-only checklist. |
| F036 | Ship lights on/off | Gated / deferred | Manual lighting guidance now available; no automated game controls. |
| F037 | Self-destruct mode with confirmation protocol | Gated / deferred | Manual confirmation/cancel information; co-pilot never initiates self-destruct. |
| F038 | Automatic post-combat systems check | Partial | Manual systems-check command; no confirmed post-combat marker. |
| F039 | Live UEX public trade data integration | Partial | UEX explicit request implemented; live validation pending. |
| F040 | UEX route optimizer | Partial | Patch-filtered reported terminal price spreads with stock/demand, budget, fees and capacity; no confirmed navigation or live validation. |
| F041 | Route planner with long-distance refueling suggestions | Partial | Manual fuel-per-leg estimates and suggested stop points; actual refuel access and route graph unverified. |
| F042 | Mission efficiency advisor (chaining missions) | Partial | Manual prerequisites and greedy itinerary; no automatic discovery. |
| F043 | Reputation-aware mission recommendations | Partial | Player-declared numeric standing compared to snapshot faction bounds/tier lower thresholds; upper tier and full eligibility unverified. |
| F044 | Commodity + mission combo planner | Partial | Combined mission/trade net and hourly calculation using manual assumptions; no automated mission-route matching. |
| F045 | Jobs / professions advisor (mining, salvage, bounty, hacking, medical, towing, hauling, exploration) | Implemented | Ten local profession checklists, not patch-verified mission mechanics. |
| F046 | Game.log parsing (quantum, cargo, weapons, power, missile locks, shields, etc.) | Partial | Build/login/disconnect markers only, broader fields pending verified fixtures. |
| F047 | Advanced telemetry parser (shield %, power pips, IR signature, fuel %, hull damage location, missile type, overheat, quantum state) | Gated / deferred | Advanced fields require real supported data; never infer shield/fuel from unrelated logs. |
| F048 | Real-time web overlay | Desktop equivalent | Native always-on-top companion window replaces browser overlay. |
| F049 | WebSocket streaming for live telemetry pushes | Desktop equivalent | Native Qt signal updates replace browser WebSocket transport; live data limits unchanged. |
| F050 | gRPC telemetry client (Star Citizen 5.0+ local API) | Gated / deferred | No stable supported schema or permission verified for current game version. |
| F051 | Proactive voice warnings | Partial | Spoken recognized disconnect/build alerts; audio hardware verification pending. |
| F052 | Background Game.log watcher notes | Implemented | Background watcher and optional journal of recognized events. |
| F053 | Full action/command system (50+ ship, combat, power, FPS, and UI commands) | Gated / deferred | No automatic game-control actions in supported runtime; legacy code archived. |
| F054 | Real keypress execution via pyautogui | Gated / deferred | Real keypress injection disabled pending game terms/compatibility decision. |
| F055 | Custom keybind profile | Implemented | Persistent read-only manual action/key reference; no game controls sent. |
| F056 | Persistent custom keybinds | Implemented | Local SQLite keybind references can be saved, listed and removed. |
| F057 | Voice macros | Gated / deferred | Voice game-action macros disabled; voice advisor commands supported through review. |
| F058 | Local keybind execution stub | Gated / deferred | No execution stub in supported runtime; legacy archive is not a feature. |
| F059 | Persistent hangar & inventory system | Implemented | Local persistent hangar and inventory. |
| F060 | RSI hangar import (Open Hangar / Hangar Sync JSON) | Partial | Normalized JSON importer; actual Open Hangar/Hangar Sync sample schemas not validated. |
| F061 | Ship availability from hangar | Partial | Stored hangar names/locations; actual availability unknown. |
| F062 | Reputation / org tracker | Partial | Manual faction/rank tracker; org-specific fields and live sync absent. |
| F063 | Buyback / CCU awareness | Missing | Buyback/CCU pledge awareness missing; no RSI account integration. |
| F064 | Shopping list generator | Implemented | Persistent shopping list with explicit quantities. |
| F065 | Signature calculator | Partial | Manual IR/EM/cross-section display; no validated detection model. |
| F066 | Fuel / quantum range estimator | Partial | User-entered fuel/rate/reserve range estimate; no live quantum data. |
| F067 | Simple web UI | Desktop equivalent | Native Qt app replaces web UI. |
| F068 | Voice input in web UI | Desktop equivalent | Native local Whisper replaces browser input. |
| F069 | Voice speed slider in web UI | Desktop equivalent | Native speech speed settings replace browser slider. |
| F070 | localStorage persistence | Desktop equivalent | SQLite and local settings replace localStorage. |
| F071 | All-in-one launcher | Implemented | Native launcher and installer. |
| F072 | One-click background service starter | Partial | Manual background log watcher controls; no separate service needed. |
| F073 | Windows launcher (.bat) | Desktop equivalent | Installer Start menu shortcut replaces .bat; original archived. |
| F074 | EXE / installer support (PyInstaller + Inno Setup) | Implemented | Successful Windows build #2 for prior commit; rebuild required for new features. |
| F075 | Health check | Implemented | Diagnostics workspace and privacy-minimal report. |
| F076 | Demo / log replay mode | Implemented | Native file picker for bounded historical marker replay and synthetic demo; no changes to live state. |
| F077 | Session export | Implemented | Explicit session journal JSON export; excludes chat/raw game logs. |
| F078 | Overlay mode notes | Implemented | Native independent overlay; docs and runtime check pending. |
| F079 | Companion window notes | Implemented | Native companion window; no game injection. |
| F080 | Mining / salvage advisor | Implemented | Mining/salvage equipment ranking and manual profitability estimates. |
| F081 | Loadout optimizer | Partial | Generation candidate optimizer; no comprehensive constraint model. |
| F082 | Loadout simulator | Partial | Custom build audit and generation delta; no full simulation. |
| F083 | Mission board | Partial | Mission search, manual itinerary; dedicated full live board missing. |
| F084 | Rank tracker | Partial | Manual declared rank via reputation; no separate player progression sync. |
| F085 | Threat warnings / threat levels by location | Missing | No reliable location threat data; do not fabricate threat scores. |
| F086 | Repair reminders | Partial | Manual systems checklist; no live damage/reminder trigger. |
| F087 | Claim timers | Implemented | Manual claim countdown with user-entered duration; no server sync. |
| F088 | After-action summary / voice debrief | Partial | Journal debrief and normal voice output; no automatic event-triggered debrief. |
| F089 | Multi-crew framework + shared state | Partial | Local crew roster and role checklists; no cross-device shared state. |
| F090 | Maintenance systems knowledge (engineering terminals, RMC, component wear) | Partial | Engineering, component condition and repair/RMC checklist; patch-specific maintenance mechanics unverified. |
| F091 | Additional gameplay systems (racing, medical, data running, fuel, boarding, base building, insurance, group/org play, seasonal events) | Partial | Some profession guides and snapshot search; listed mechanics not exhaustively validated. |
| F092 | Less-explored areas (FPS combat depth, quantum precision, economy loops, ship systems interaction, org tools, patch automation, audio/visual cues, player-driven markets) | Partial | General knowledge retrieval; dedicated subsystem coverage incomplete. |
| F093 | Hint / rumor mode (later renamed Explore Mode) | Implemented | Persistent Explore preference and sourced rumor command. |
| F094 | Persistent session memory | Implemented | Conversation history and optional session journal stored locally. |
| F095 | Community data hooks | Partial | Version-pinned vehicle refresh export, verified snapshot imports and UEX hooks; live validation and other categories pending. |

## Acceptance gates

- Validate each supported feature on a new Windows build; do not reuse the old installer.
- Keep native interface; no Flask/WebSocket/browser implementation required.
- Do not enable automated game inputs or claim unverified telemetry; first establish permitted integration and real fixtures.
- Treat live APIs, source completeness, model outputs, audio hardware and patch-specific behavior as unverified until exercised.
- Revisit partial and missing items before declaring feature completion.

## Priority batch evidence

105 local passing tests, one Qt skip. Live UEX and Wiki endpoint execution, Windows desktop/audio tests, multi-user state sharing and full automatic knowledge acquisition remain outstanding. No new installer compiled. Wiki API vehicle pagination and UEX commodity-price field documentation reviewed; fixture-based integration tests only.
