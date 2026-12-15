# Local voice adaptation: architecture decision and validation plan

Status: bounded vocabulary hints, approved correction rules, training measurements, wake trials, recognition diagnostics and optional digital gain are implemented. Actual speech accuracy and hardware performance remain unverified. Acoustic fine-tuning is deferred, not implemented.

## Decision

Keep the shipping faster-whisper CPU/int8 inference pipeline and require complete offline model directories. Recognition hints and correction rules are personalization, not weight updates. Windows wake recognition is independent of Whisper. Do not treat either as speaker authentication. Optional gain is limited to 12 dB, targets peak headroom of -12 dBFS, requires a matching ambient baseline and adequate relative recording level, and never changes OS gain. It amplifies noise as well as speech.

A separate experimental training pipeline could fine-tune a compatible Whisper source model with consented, labeled audio, then convert a candidate to a compatible CTranslate2 inference bundle. The deployed inference package is not a trainer. Compatibility, training dependencies, conversion, licensing, compute backend and model quality must be verified before any implementation or download. No CUDA assumption for AMD GPUs. CPU inference remains the baseline; the 9070 XT is intended for the game and the 6700 XT is an unvalidated candidate for separate AI workloads. No automatic model replacement, recording retention, biometric enrollment or cloud uploads.

## Personal acceptance

1. Use the same microphone, gain, location, and game volume within each comparison. Recalibrate after changes.
2. Repeat separate quiet and typical gameplay trials. Record word error counts and denominators, latency including versus excluding model loading, clipping and relative ambient level. Compare baseline, hints, correction suggestions and optional gain separately.
3. Use held-out phrases not used to select vocabulary or corrections. Report misses and false detections separately for the Windows wake engine. Negative trials are trial fractions, not false activations per hour.
4. Confirm no automatic submission of assisted or flagged transcripts, and cancellation, hide-to-tray, profile deletion and Clear Memory behavior.
5. Measure game frame pacing, CPU load and RAM under active gameplay; do not promote additional AI workloads without validating the user's hardware.
6. If an acoustic training experiment is explicitly authorized later, require a separate local dataset, clear retention controls, held-out evaluation, provenance and model checksums, compatible conversion, rollback to stock model and no regression in general speech recognition or game performance. Synthetic CI does not substitute for this acceptance.

Release gate: do not label acoustic training or speaker identification as supported. Do not retain recordings merely to prepare for possible future training.
