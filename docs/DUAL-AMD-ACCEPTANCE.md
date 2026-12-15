# Dual AMD GPU acceptance plan

Target hardware: Ryzen 7 9800X3D, Radeon RX 9070 XT for Star Citizen, Radeon RX 6700 XT as the intended AI adapter, 64 GiB system RAM. This is a proposed workload split, not a verified Ollama backend or actual device assignment.

## Initial settings (draft, not applied automatically)

Use Diagnostics > adapter inventory and the existing GPU settings preparation action. Select the 6700 XT by its reported name and exact WDDM LUID; do not assume adapter index. Start with managed gameplay, Balanced as the maximum mode, 16 GiB available RAM reserve, 2 GiB dedicated VRAM reserve, four inference CPU threads, automatic GPU layers, hybrid off. Light is the fallback. Model candidates are existing installed qwen2.5:3b and qwen2.5:7b; no automatic model pull. Compare actual reported capacity and memory availability before admission. Do not confirm the GPU binding checkbox until server-side selection is verified independently.

## Acceptance steps

1. With game closed, verify local-only Ollama configuration, exact installed model, selected server GPU and no other resident models. Record adapter identities, capacity, dedicated usage and engine pressure.
2. Run existing allocation probe and bounded synthetic diagnostic with the game closed. Inspect server residency, observed adapter memory deltas, local inference latency and cleanup. Deltas are not proof of exclusive affinity.
3. Measure baseline gameplay FPS and frame time using a trusted game or driver measurement tool, with Co-Pilot idle. Keep scene, graphics settings and measurement window comparable.
4. Repeat with Light, then Balanced, using the same questions and gameplay conditions. Record frame-time distribution, CPU/RAM and both adapters' utilization and memory, answer latency, recognition latency and reported residency. Stop if gameplay degrades or either adapter experiences persistent pressure.
5. Confirm managed requests fall back offline for unavailable/invalid selected adapter readings or critical resource pressure; verify no automatic model download or change to GPU driver/server settings.
6. Recheck server device mapping after restart, driver changes or device changes. Never infer Vulkan numbering from WDDM LUID. Do not treat a stored confirmation as hardware attestation.

Record the measured results in the build-bound personal acceptance worksheet. No actual GPU affinity, FPS, latency, or hardware compatibility pass is claimed. Application-level headroom checks do not reserve resources at OS level.
