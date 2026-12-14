# Star Citizen Co-Pilot AI — desktop preview user guide

This unofficial Windows preview is a local companion, not an in-game HUD or verified sensor interface. Use the newest successful artifact only after deciding to begin acceptance testing. The current development source may be newer than the compiled preview.

## Setup and first launch

1. Open the successful GitHub Actions run matching the intended commit, download the preview artifact, extract it, verify the installer SHA-256 using `Get-FileHash -Algorithm SHA256 .\SC-CoPilot-Setup-0.8.0.exe` in the installer folder, and compare with the trusted run's `SHA256SUMS.txt`. The preview is unsigned; a hash is not a publisher signature. Keep Windows security protections enabled.
2. Install as a standard Windows user. Open the Start menu shortcut. Go to Diagnostics > Guided setup / readiness checklist. The installer includes the application Python runtime but not Ollama, model weights or the original knowledge ZIP.
3. Import your original `Star_Citizen_AI_KnowledgeBase.zip` with Diagnostics > Import verified knowledge update and its trusted SHA-256. The original snapshot should yield 19,139 records. The snapshot version is not guaranteed current. Use a backup before full replacement; a full import invalidates category rollback history.
4. In Settings choose `offline` performance to use deterministic advisors without a model; Save settings. For conversational AI, install Ollama separately from its official source, review the model setup command and download a supported local model yourself (default `ollama pull qwen2.5:3b`). Start Ollama, choose Light, save and select Diagnostics > Check selected local model. Availability does not prove inference quality. Start without optional model tools or older-memory retrieval.
5. In Command deck try `/help`, `/ship Gladius`, `/compare Gladius | Arrow`, `/daily-briefing`, `/status`. Unknown or stale values should be identified as such.

## Workspaces

- Command deck: questions, slash commands, push-to-talk, optional wake and hands-free conversation, stop speech.
- Operations: log monitor, knowledge import, profile, inventory, hangar, session journal, replay, independent companion window and opt-in local reminders. Use Find game log or Select log to opt in. Stop monitoring ends the watcher.
- Settings: model, performance, personality, voice, optional model tools and older conversation retrieval. Light is a conservative starting point; it is not an FPS guarantee.
- Diagnostics: readiness, local model check, privacy-minimal health report, explicit network requests, verified knowledge updates, update history and coverage. Review patches rather than automatically trusting the newest provider version.
- Planner: search by operation title, slash command, category or operation type; choose a category to narrow results. Read the operation type (local advisor, changes local records, internet request, or internet + local cache) before running. Use the argument example as a format hint; no examples execute automatically. `/planner-help shield` searches the same catalog from Command deck. The graphical loadout editor checks snapshot compatibility separately from scenario optimization. Examples are not actual game prices or mechanics.
- Dashboards: mission board (add/change state), engineering, fleet, pledges, knowledge, backup/restore, crew networking and application CPU/disk report.

## Common tasks

- Declare context with `/profile-set ship | Gladius`, `/profile-set location | Area18`, `/profile-set goal | salvage`. `/profile` shows declared context, not automatic detection.
- `/resources Gladius` and `/loadout Gladius` inspect recorded data. Use `/item-fields Shield` to discover comparable fields and `/item-find` with the desired field, direction, size and patch. Check units and category identity.
- Add manual missions using Dashboards > Add manual mission. Select a row and Change selected mission state. `/progress` summarizes declared outcomes, not RSI balance.
- Use `/fuel-edge-set Aberdeen | Hurston | 5 | 30` only after measuring or choosing the inputs; `/refuel-set Hurston | 3` records a refueling stop; `/fuel-route Aberdeen | Hurston | 100 | 80 | 20` evaluates fuel ticks and time under those inputs. This is a manual graph, not verified navigation.
- `/industry-cycle mining | 20 | 70 | 1000 | 2000 | 30 | 20 | 60` models a hypothetical industrial cycle. For engineering profiles see ENGINEERING-SCENARIOS.md. Prices, compatibility and resource topology are not guaranteed.
- Use explicit UEX requests only when desired; the provider cache may be historical. Compare exact patch tags and timestamps. Use provider diagnostics before any claim of live compatibility.

## Voice and crew

Voice requires a complete local faster-whisper folder: `model.bin`, `config.json`, `tokenizer.json`, `preprocessor_config.json`. Select it in Settings, choose a microphone, save and use Hold to talk; review the transcript. Windows speech uses the default device, and optional trusted Piper voice bundles use the selected neural output. Test speed, volume and Stop speech. Enable a session-only hotkey or wake/conversation mode only if desired; use Disarm when done. No recorded audio is saved by the recorder; transcripts sent to chat can be retained as conversation history.

Crew identities and group keys are secret material. Exchange individual public keys separately through a trusted channel, keep private and group keys private, and use only explicit private LAN or loopback sessions. Both endpoints can independently send/listen, with one pinned sender per listener. Stop crew sync ends the session; ten-minute sessions expire. Sent status is not a delivery acknowledgment. Remote boards are separate, names are declared, and readiness observations expire. There is no RSI account verification or discovery service. Do not expose the listener to the internet.

## Troubleshooting and protection

- If local model unavailable, switch to offline and check local Ollama installation and selected model. Do not disable firewall/security protections.
- If voice fails, verify complete model files, Windows microphone permission, compatible 16 kHz mono input and selected voice. Stop and disarm before changing devices.
- If the game log is unavailable, reselect the actual channel's `Game.log`; the watcher does not infer ship state, location or telemetry.
- If knowledge is stale, check the observed build, review selected provider indexes and update deltas. Preserve original archive and backups. Never accept unexplained unit/identity conflicts as valid.
- Back up complete local database in Dashboards; retain the checksum separately. Restore only trusted Co-Pilot backups and restart after restore. Backup contains private conversations and player records and does not include settings or model weights. The database is not separately encrypted by the app. Use Windows account protections and appropriate drive encryption. Clear memory is not a full wipe of player or backup data.
- If an application operation hangs or reports an error, note the exact action and export privacy-minimal diagnostics. Do not include raw game logs, identity keys, chat history or account secrets in public bug reports.

See FEATURE-ACCEPTANCE.md for every original requirement, RELEASE-GATES.md for acceptance tests, and TECHNICAL-REVIEW.md for post-build changes. Actual hardware testing and integration validation remain required.

## Ship readiness and component planning

See [SHIP-ADVISORS.md](SHIP-ADVISORS.md) for role-readiness reports, stock-relative constrained shield/cooler/power plant candidate searches and eleven practice curricula. These are available in the Planner and are not live or patch-verified fit recommendations.

## Joint loadout comparison and procurement

Use the six joint-plan operations in Planner and the **Loadout comparisons** dashboard for saved, historical comparisons. See [JOINT-LOADOUT.md](JOINT-LOADOUT.md) for the objective, margin and change limits, and explicit shopping-list review workflow. No equipment is applied or purchased; review in-game availability and compatibility.

### Outage and shield recovery advisors

Use the Planner's five new redundancy/recovery operations to inspect stock or revalidated saved joint loadouts. See [Engineering outage and shield recovery advisors](REDUNDANCY.md) for exact commands, limits and assumptions. These are read-only scenarios, not live ship telemetry.

### Weapon and assembly advisors

Use the Planner's Assembly template, Parent and child compatibility, Weapon firing cycle and Stock missile rack candidates operations. The `stock` parent selector resolves an exact UUID; use a unique name or `uuid:<id>` for other proposed parents. See [Weapon advisors](WEAPON-ADVISORS.md) for command examples, assumptions and limitations. All operations are read-only, and weapon-cycle inputs are manual assumptions, not observed capacitor telemetry.

### Signature and procurement advisors

Use `/ship-signatures Gladius` for recorded stock-state signatures, `/joint-plan` with objective `stealth` to minimize the component EM-max proxy under explicit resource constraints, and `/saved-signatures Name` to compare a saved plan. Use `/equipment-prices Shield | FR-66 | 90` for patch- and age-filtered imported purchase reports and `/joint-procurement Name | 90` for a revalidated saved-plan cost comparison. These are not live prices or detection predictions. See [SIGNATURES-PROCUREMENT.md](SIGNATURES-PROCUREMENT.md).

## Recursive configurations and shared weapon scenarios

See [Custom configurations and shared capacitor scenarios](CUSTOM-CONFIGURATIONS.md). The Planner offers recursive check/save/show/export/list/remove and a shared-capacitor scenario. The Custom configurations dashboard displays saved historical metadata; show revalidates the configuration. These are explicit partial candidate trees and manual scenarios, not installed equipment or live game physics.

### Unified configuration assessment and procurement

Use `/configuration-report Name | combat` to review a saved recursive configuration alongside role-specific stock readiness. Use `/configuration-budget Name | 90 | 300000` to price all selected items using patch-bound historical quotes. `/configuration-route` additionally accepts a manually entered directed travel-cost graph. These are read-only operations; no equipment purchase or game interaction occurs. See [Configuration reports](CONFIGURATION-REPORTS.md) for limits and examples.

### Mission and economy planning

Use Planner → Patch and reputation mission shortlist, Mission chain with travel, Profession operational plan, Budget and capacity cargo basket, or Budget equipment candidate selection. The new recursive equipment editor opens from Planner and supports editable tree nodes, validated save-as-new and reopening existing local drafts. Read [Mission and economy planning](MISSION-ECONOMY.md) for complete JSON examples and constraints. Manual estimates and historical snapshot quotes are not live game data.

## Consolidation and privacy boundaries

Offline performance mode never invokes a model, even if optional model tools or older memory were previously enabled. In model-enabled modes the two most recent question/answer excerpts may be included automatically; the optional older-memory checkbox additionally retrieves relevant older stored conversations. Full conversation text remains stored locally until cleared. The command deck limits conversational questions to 8,000 characters, with a 33,000-character overall request ceiling for structured planner input; individual advisors may have stricter limits. JSON final arguments preserve literal pipe characters, although individual identifiers may still reject them. See [consolidation and release readiness](CONSOLIDATION.md).

## Feature-closure tools

- In Planner, `/knowledge-coverage 4.10.3-LIVE.13165946` reports per-category record counts and exact/other/unversioned rows. Enter your actual target version; the example is the supplied archive, not a current patch check.
- In the recursive configuration editor, enter an exact ship name, choose Find root candidates or select an existing parent and choose Find child candidates. Select the unassigned port, component type, then an exact snapshot-compatible UUID. The picker only fills the fields; use Add root or Add child to add it. Validate the entire draft before saving. Unknown or ambiguous identities are excluded. Limits: 250 candidates per selection, eight levels, 128 nodes.
- `/configuration-owned-budget Name | 30 | 300000 | [{"kind":"Shield","uuid":"exact-record-uuid","quantity":1}]` deducts explicitly declared owned components from the selected saved draft basket before evaluating historical quotes. UUID and type must match selected records; duplicates, fractional or boolean counts are rejected. Ownership is manual, no purchases or inventory updates. Gross budget and route commands are unchanged.
- Operations > Review structured observation replay (JSON) reads an explicit local JSON file of at most 1 MiB and 5,000 frames. Example: `{"format":"sc-copilot-replay-v1","source":"manual practice log","frames":[{"observed":1,"values":{"shield_pct":40}},{"observed":2,"values":{"shield_pct":90,"fuel_pct":50}}]}`. Timestamp order must be strictly increasing. Allowed values: shield_pct, fuel_pct, hull_pct (0–100); ir_signature, em_signature (0–1e15). Missing fields stay unknown. The report is historical only and does not update live state or trigger alerts.

### Integration and reliability additions

See [Integrated reliability](INTEGRATED-RELIABILITY.md) for delta preview and one-shot idle application, exact-version entity lookup, named gameplay context presets, signed one-shot crew receipts, overlay opacity, resource sampling and historical replay changes. The Planner has 125 operations. The idle queue is explicitly approved and session-only; no automatic upstream acquisition. Context presets share history and inventory; clear preferences removes them. Resource samples exclude separate model/game processes; performance mode remains manual.

### Advanced integration (Build #9 successor)

- `/knowledge-search ships | 4.10.3-LIVE.13165946 | Gladius` ranks exact/phrase names and FTS5 term relevance inside a required category and version. No fallback to another version. General conversational retrieval also limits evidence to a uniquely matched observed ship-build tag when one is available. This does not patch-pin every deterministic advisor or model-selected tool; check each tool's provenance. This is lexical ranking, not semantic embeddings or current availability.
- `/session-new` establishes a persistent new-session boundary. Earlier conversations remain in local storage and backups, but both recent and optional older-memory retrieval exclude them; gameplay context and privacy settings are unchanged. `/session-summary` reports the current session's count and up to four recent question excerpts (not an AI-generated factual summary). Clear memory still deletes history and resets the boundary. Restoring an earlier database also restores its previous boundary, if present.
- Diagnostics → Schedule one reviewed Wiki acquisition: choose a single supported category, exact provider version, delay (1–10080 minutes) and new proposal filename. After the delay it runs once while visible and idle; it does not run during game monitoring, crew sessions, pending speech or other jobs, nor while an approved delta is pending. The proposal is exported for review, not applied. Cancel before start; close discards the schedule; failed acquisition does not retry automatically. Review exact provider version, returned records and checksum before applying. Provider-origin checksum is not independent authentication. No automatic acceptance of changed patches or downloaded data.
- Recurring LAN sessions now offer signed receipts, as in the one-shot exchange. Both peers must opt in, sender pins receiver public key and receiver supplies its private key. A verified receipt means the pinned peer reported acceptance of that exact packet; missing/invalid receipt means unconfirmed, not necessarily failure. Sessions remain bounded to ten minutes and private IPv4, not an unattended service. No persistent private keys.
- `/database-check` explicitly checks SQLite quick_check and FTS5 index integrity; it may take several seconds and briefly acquire a write reservation. It does not repair or transmit the database. Preserve a trusted backup if it fails. Backups created before the session-boundary migration remain readable.
- Saved configuration reports now calculate exact-stock-relative resource rate differences for supported direct leaf power plants, coolers and shields only. Unresolved/nested/other equipment is excluded and counted. No ship-wide installed totals or feasibility are inferred. Recommendations include stock readiness when the declared goal unambiguously identifies one supported role.
- Recognized log disconnect notifications are presented before build notifications within a poll; the latest same-kind notice is selected with the existing 30-second cooldown. This is log-marker prioritization, not a live hazard or game alert feed. Resource performance modes remain user-selected.

### Follow-up questions

In model-enabled modes, a question such as “What is its range?” immediately after “Tell me about Gladius” can retrieve evidence for Gladius without repeating the ship name. The inferred referent is labeled as a possibility in the model context. Multiple prior ship names, a new session, or a ship explicitly named in the current question prevent this inference. The source version filter still applies. The abbreviations QT, EM, IR and SCU expand to fixed domain search vocabulary; this is not semantic embedding search. Recent excerpts remain subject to the existing current-session rules.

### Optional local semantic reranking

1. With Ollama installed, manually run `ollama pull nomic-embed-text` in a terminal if you want the extra model. No automatic downloads or paid APIs are involved.
2. Select Balanced or Quality performance, then enter `/profile-set semantic | on` in the command deck. Turn it off using `/profile-set semantic | off`. The preference is off by default and is not a dedicated Settings checkbox.
3. Normal conversation retrieves up to 12 lexical candidates within the existing patch filter, embeds the question and candidate excerpts in one bounded loopback request, and combines lexical and vector ranks to return up to four records. Exact-name results retain priority. Follow-up ship anchors continue using the previous strict lexical approach. This is candidate reranking, not a complete vector index or full-corpus semantic search.
4. Missing/invalid embedding responses fall back to lexical ranking; Light and Offline do not call the embedding endpoint. The extra model is requested with keep-alive zero, which may increase load latency. Actual inference speed, VRAM/RAM and gameplay impact remain unmeasured. The API contract is documented at https://docs.ollama.com/api/embed.

### Context budgeting and optional RAM guard

Local model requests reserve space for output and use a conservative UTF-8 byte budget rather than a model-specific tokenizer. The complete current question and system instructions are preserved; whole optional sections are admitted in priority order (ranked evidence, log context, advisor excerpts, recent and older conversation history). Light mode uses shorter evidence excerpts. If mandatory content exceeds the budget, the app falls back to offline evidence instead of silently cutting the question. Omitted optional sections are reported and the source list reflects records included in a successful model request.

Enable the optional RAM guard with `/profile-set adaptive | on`; disable it with `/profile-set adaptive | off`. On Windows, each conversational request samples system-wide available physical RAM. Below 2 GiB the effective mode is Offline; from 2 to below 4 GiB the maximum is Light; from 4 to below 8 GiB the maximum is Balanced; at 8 GiB or above the selected mode is unchanged. The guard never upgrades above the selected profile. A downgrade suppresses optional advisor planning and semantic reranking for that request and is disclosed in the result. Unknown RAM readings leave the mode unchanged. The configured preference is retained and later requests sample again. Diagnostics now reports available physical RAM. These provisional thresholds are not measured FPS or VRAM guarantees; GPU/CPU adaptation and hysteresis remain unimplemented.

### CPU, NVIDIA GPU and persistent vector index

With the optional `adaptive` preference enabled, Windows system CPU is sampled for about 200 ms. CPU utilization at 85–below 95% caps the current request at Balanced; at 95% or above it caps at Light. This is combined with the previous RAM cap, never upgrades the selected profile, and does not measure FPS. Optionally enter `/profile-set gpu_guard | on` as well to sample NVIDIA utilization and VRAM on each eligible request. Any sampled GPU at 95% utilization or with under 512 MiB free VRAM caps at Light; at 85% or with under 1 GiB free it caps at Balanced. The GPU guard is off by default, uses only a fixed installed NVIDIA utility with a 3-second subprocess timeout, and is disabled by `/profile-set gpu_guard | off`. Diagnostics reports system CPU and supported NVIDIA GPU samples. AMD/Intel GPU metrics, Ollama device attribution, sustained-load hysteresis and validated performance targets are not implemented. Unknown readings do not impose a cap.

For persistent semantic indexing, manually install the existing optional local model (`ollama pull nomic-embed-text`). In Dashboards choose **Show local vector index status**, then **Build or refresh next 120 vectors** repeatedly. Each batch commits every 12 completed records and reconciles changed indexed document representations and embedding-model digest. Run builds outside gameplay. Developers running from source can use `python -m sc_copilot.vector_index build --records 50000` to process the corpus in one explicitly initiated foreground operation (stop with Ctrl+C and repeat to resume). Maximum corpus size is 50,000 records; the original snapshot is 19,139 records. The index covers one bounded category/name/body excerpt per record (first 1,500 body characters), not every word or a complete external source. Indexing may take substantial time, RAM, disk and GPU resources. The derived table is included in local database backups; use the clear-index button to remove its contents without deleting knowledge or player data. SQLite may retain allocated file space for reuse.

Select Quality mode and enter `/profile-set vector | on` to permit exact cosine search across the currently indexed subset, merged with lexical candidates. A successful corpus search skips redundant shortlist embedding. Other modes, resource downgrades and anchored ship follow-ups retain the earlier behavior. If no usable index exists, lexical retrieval remains available (optional shortlist reranking if enabled separately). Model tags/digest and current indexed text are checked; version filters are retained. Matching category/name/source/version labels are deduplicated during merge and may represent distinct records; this is not identity resolution. Coverage status counts matching representations, not validated vector quality. No model or weight download is automated. Real inference, throughput and device compatibility remain unverified.

### Exploration and survey workflow

Use /exploration-leads exact version | parent location to list up to 50 recorded direct child locations in the selected snapshot. The parent must match exactly and unambiguously; resource flags are yes/no/unknown, not live resources. Use /survey-add exact version | location | objective to create a local survey and /survey-board to inspect the latest 100. Use /survey-state ID | visited | note after manually visiting, followed by reviewed or abandoned. Planned surveys can be abandoned; reviewed/abandoned are terminal. Only the latest state note is stored, not a complete change history. /next-steps combines declared goal, local mission state, manual reminders and open surveys; the daily briefing includes it. Existing session-only Local manual-record reminders can now surface visited surveys needing review, or planned surveys at the declared location, if the declared goal is exploration-related. No game-state or actual discovery detection is implied. The Planner now contains 134 operations. /training adds scanning survey, racing, data running, base building and towing guidance; these are original checklists, not patch-verified mechanics.

### Shared objectives and engineering timelines

Use /crew-objective-add title | role to record an objective, /crew-objectives to review local entries, and /crew-objective-state ID | active/done/cancelled to update progress. Planned → active → done, or planned/active → cancelled; terminal states cannot reopen. The open-objective limit is 50 and local history is limited to 1,000. One-shot and recurring signed crew transfers explicitly ask whether to share open objectives; leave this off when exchanging with older software. Objective snapshots are authenticated by the pinned sender key, encrypted with the existing group key, and displayed separately from local assignments. A later authenticated board without objectives removes the prior displayed snapshot; completed objectives are not shared. No remote editing, automatic merge, or game-account identity verification. Recurring outbound sessions retry with exponential backoff capped at 60 seconds and count recovered interruptions; a recovery means successful transmission or verified receipt, depending on the selected receipt mode. Sessions still expire after at most ten minutes; no automatic restart after shutdown.

Use /engineering-timeline JSON scenario to evaluate up to 24 stages (total duration at most 3600 seconds). Supply a baseline matching /engineering-save and stages with name, seconds, power, cooling and conditions. Null power/cooling retains the previous budget; conditions is a mapping from system name to 0–100. Stage overrides persist until changed again. Shield state carries forward and positive excess heat accumulates; priority allocation is recomputed each stage. This is a manual model, not verified game physics, a live fault detector, or a topology simulation. The Planner now has 138 operations.

### Patch reconciliation and database recovery

In Diagnostics use **Show exact-patch knowledge gaps** to identify missing exact-version records, missing UUIDs and repeated UUID groups for supported categories. This is a local coverage audit, not an upstream completeness check. **Export additive patch reconciliation (internet)** fetches selected Wiki categories and builds a reviewed delta that preserves other patches, unversioned rows and same-patch entities absent upstream. Only matched exact UUIDs are updated, missing top-level fields are retained, present fields are replaced as whole values, and exact duplicate matched rows are collapsed. Conflicting matched local UUIDs block the proposal. No changes are applied until the existing verified delta workflow is explicitly approved; checksum and baseline verification are repeated. Scheduled one-shot acquisition now uses this additive path too. The older explicit category-replacement exporter remains available; review its replacement scope carefully.

In Dashboards, **Verify backup without restoring** checks the trusted SHA-256, recognized schema, SQLite quick_check and FTS5 integrity on a separate staged copy. **Export verified separate recovery copy** writes a new verified database without replacing the live database, useful when normal restore cannot preserve a healthy pre-restore copy. Protect backup and recovery files because they contain private local records. Normal restore now also verifies FTS5 and reports the pre-restore backup checksum. If normal restore cannot back up the live database, it still refuses to replace it; separate recovery export is not automatic corruption repair or installation. The session-only optional **Check database integrity every 30 minutes when idle** uses the existing maintenance gate; results appear in Dashboard status, no automatic repair or external upload. Close or uncheck to stop future checks; an already running check is not interrupted.

### Integrated AI settings and patch safeguards

The Settings tab now includes semantic reranking, persistent vector retrieval, adaptive RAM/CPU protection and NVIDIA pressure protection checkboxes. Save Settings to persist the selection. Existing profile commands remain available; if changing preferences by command, reopen the app to reload the corresponding Settings controls before saving them. All four are opt-in. If a numeric observed build has no unique matching ship snapshot version, conversational retrieval withholds unscoped evidence; explicit historical advisors remain available. Model-selected optional advisors are disabled for numeric observed builds until all tools support reliable version scoping. Clear memory refuses active work, stops speech and disarms conversation, and resets advanced preferences. This does not erase backups or all other player records. Disable the periodic integrity schedule before restoring a database.

### Local AI privacy boundary

Select a locally installed model such as qwen2.5:3b. The app now refuses explicitly cloud-labelled model identifiers and malformed identifiers in chat, readiness and setup. This is a name-based safeguard, not proof of local execution: Ollama's local API can also route cloud models. To enforce local-only behavior in Ollama, set OLLAMA_NO_CLOUD=1 in the Ollama user's environment or set disable_ollama_cloud to true in ~/.ollama/server.json, restart Ollama, and verify its log reports cloud disabled. The co-pilot does not modify Ollama configuration or manage its firewall. Do not use untrusted model aliases or servers. See https://github.com/ollama/ollama/blob/main/docs/faq.mdx and https://github.com/ollama/ollama/blob/main/docs/cloud.mdx. No paid provider enabled.

### Private conversation mode

In Settings, enable Private conversation mode and Save Settings (or use /profile-set private | on). New chat exchanges are not saved to the local conversation history, and both recent and older saved conversations are excluded from model context. The opt-out survives profile reset and Clear memory. Previously saved exchanges remain until explicitly cleared; turning private mode off allows history use again. The command deck still displays conversation text in memory during the running session. Declared gameplay preferences, manually saved player records, journals and independent backups are not affected. Clear memory enables SQLite secure_delete for conversation rows; this does not guarantee forensic erasure from old backups, OS caches, filesystem copies or storage media. Private mode is not a replacement for disabling Ollama cloud features.

### Offline benchmarks

Dashboards includes Benchmark local knowledge retrieval (fixed nonpersonal search queries, median/p95/max latency, CPU time and sampled process RSS) and Run synthetic database stress test (100–50,000 generated rows; temporary database, no live records changed). Run outside active gameplay. The report measures connection-open and SQLite lexical retrieval, not cold GUI startup or actual model inference, FPS or GPU overhead. CI saves a synthetic 20,000-row benchmark report. For larger runs select 50,000 rows. Timings depend on hardware, storage, cache and load; not a service-level guarantee.
