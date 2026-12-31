# First Windows preview — readiness

## New features
- Planner → Open graphical loadout editor: select a uniquely named ship, create a stock-based draft, select a documented editable leaf hardpoint, select a component type and search eligible snapshot candidates. Saved substitutions are revalidated. Ambiguous names, unknown compatibility, stale versions and nested mount replacements are rejected. The draft report estimates generation only, not complete network feasibility. No game writes.
- Knowledge → Replace knowledge from a web address (internet): explicitly enter a trusted .json or .zip source and an independently authenticated SHA-256. No redirects, no credentials in URL, 512 MiB cap, temporary copy and transactional verified import. This is user-directed acquisition, not automatic API crawling or discovery of trustworthy data. No snapshot is bundled.
- Diagnostics → Check selected local model: query only the local Ollama service, without a proxy or redirects. Reports installation readiness, not successful inference. Settings provides a reviewed `ollama pull` command. No paid service or background downloads.
- Frozen-app smoke test now checks five tabs rather than the obsolete four and constructs the loadout editor in a temporary data directory.

## First build
1. In the repository Actions tab, select Windows preview test and package, then Run workflow on main. The workflow is intentionally manual. It runs pip check, the regression suite, a strict dependency audit, PyInstaller, the frozen-app smoke test and Inno Setup. A failed gate prevents artifact publication.
2. If green, download the SC-CoPilot-Windows-preview artifact. Verify the installer against SHA256SUMS.txt. This is an unsigned development build, not a signed release.
3. Test installation on Windows, first launch, import the supplied knowledge snapshot, offline commands, Ollama inference, microphone/voice, shortcut, log monitoring, overlay, uninstall and data preservation. Follow RELEASE-GATES.md. Do not bypass security controls or assert anti-cheat approval.

## Remaining
No actual Windows build or live game integration tested in this environment. Qt runtime tests require Qt. Live market access, permitted structured telemetry, independently sourced knowledge refresh, complete resource network simulation, continuous wake rearm, signed updates and licensing review remain outstanding.
