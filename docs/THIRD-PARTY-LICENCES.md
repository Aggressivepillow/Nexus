# Third-party licences and public-release blockers

Audit of everything the Windows build bundles, done 2026-12-20 against `requirements-voice.txt` (Python 3.12,
win_amd64 wheels checked where they differ from Linux). Re-run it any time with `python scripts/licence_audit.py`;
the Windows build runs it before packaging and ships the result as `licenses/THIRD-PARTY-NOTICES.txt`.

## Nexus's own licence

Nexus's own code is under the **MIT licence** (`LICENSE`, owner decision 2026-12-20). MIT does not cover
`third_party/` or the compiled `sc_copilot/official_schema.py`: those keep their own licences, and the Star Citizen SDK
parts stay under CIG's terms (below), which still bind anyone who uses or redistributes them. The installer ships
`LICENSE` in `{app}\licenses`.

## Star Citizen SDK (CIG) terms

`third_party/starcitizen-sdk-5.0.4` and the compiled `sc_copilot/official_schema.py` are under the *Star Citizen
Developer Terms and Licence*. Relevant to a public release:

- Free only: no fees, ads, sponsorship or paid tiers. Donations only under section 2's conditions.
- Use only for Star Citizen. Include the licence and notices with every copy (the installer now does).
- No conflicting restrictions and no sublicensing. **This makes the SDK parts incompatible with GPL-3.0**, so
  "license all of Nexus as GPL" is not a way out of the espeak-ng problem below.
- Section 3: say plainly that Nexus is unofficial and not endorsed by RSI/CIG (README and installer do).
- Section 4: before installation, explain what the tool does, its limits and data use, and give a support and privacy
  contact (installer `INSTALL-NOTICE.txt`, shown as the first wizard page). Section 4 also says tools that connect to
  the game must not "change game files": the optional StarStrings installer (`starstrings.py`) writes `global.ini`
  and `user.cfg` in the LIVE folder. **Owner decision 2026-12-20: StarStrings stays.** It only runs when the player
  asks (or turns on its start-up check), backs up first, can be restored, and the installer notice says so. This is a
  known deviation from the wording of section 4, accepted by the owner.
  Flight sticks (`sticks.py`, 2026-12-21) only reads game files; its optional corrected layout copy is a new file the
  player names in a Save dialog (default: their own Controls\Mappings export folder), never an overwrite and never
  `actionmaps.xml`.
- The developer must be 18+ and accept the terms (owner's responsibility).

## Bundled components

| Component | Licence | Status |
|---|---|---|
| PySide6 / Qt 6, shiboken6 (Qt Multimedia includes Qt's own LGPL FFmpeg DLLs) | LGPL-3.0 (chosen from LGPL/GPL options) | OK: separate DLLs (replaceable), LGPL and GPL texts shipped, Qt source link in notices |
| grpcio, protobuf, numpy, onnxruntime, ctranslate2, faster-whisper, sounddevice (PortAudio), tokenizers, huggingface_hub and the rest | MIT / BSD / Apache-2.0 / PSF | OK: texts in notices |
| tqdm | MPL-2.0 AND MIT | OK unmodified: text in notices |
| Python runtime | PSF-2.0 | OK: its LICENSE.txt in notices |
| PyInstaller bootloader | GPL-2.0+ with bootloader exception | OK: the exception allows any licence |
| Intel OpenMP (`libiomp5md.dll`, in ctranslate2) | Intel Simplified Software License | OK: redistributable |
| NVIDIA cuDNN loader (`cudnn64_9.dll`, in ctranslate2) | NVIDIA proprietary | **Removed from the build**: Whisper runs on the CPU only |
| PyAV (`av`) with FFmpeg + x264/x265 | FFmpeg LGPL-3.0+, x264/x265 GPL-2.0+ | **Removed from the build**: faster-whisper uses it only to decode files; Nexus passes raw samples (`voice.whisper_model_class`) |
| misaki (Kokoro's text-to-phoneme dictionary), addict, regex | Apache-2.0 / MIT | OK |
| num2words (reads numbers aloud) | LGPL-2.1 | OK: shipped as plain replaceable `.py` files outside the compiled archive, licence in notices |
| ~~kokoro-onnx, phonemizer, espeakng-loader~~ | MIT / GPL-3.0+ / GPL-3.0+ | **Removed 2026-12-20** (owner chose option 1 below) |

Downloaded at run time, not bundled: Whisper `base.en` (MIT), Kokoro-82M model and voices (Apache-2.0), the g2p_en
pronunciation model for unknown words (Apache-2.0, https://github.com/Kyubyong/g2p), the local
Ollama model (the user's own choice), Star Citizen Wiki and UEX data (their own terms).

## The Kokoro GPL problem and the options (resolved: option 1, 2026-12-20)

Kokoro turns text into phonemes with phonemizer + espeak-ng, both GPL-3.0, loaded in the same process as the rest of
Nexus. Distributing that combination publicly would require the whole of Nexus to be GPL-3.0, which the CIG terms do
not allow. Options:

1. **Misaki** (Apache-2.0, Kokoro's own G2P that the model was trained with) + a Nexus lexicon for Star Citizen names +
   the permissive g2p_en neural fallback (Apache-2.0, numpy only) for unknown words, and a small in-house Kokoro ONNX
   runner instead of kokoro-onnx (whose import pulls phonemizer). Fully permissive. Adds spaCy and its small English
   model (MIT, roughly 50 to 130 MB). Prototype 2026-12-20: without a fallback, 48 of 111 Star Citizen names came out
   silent; with the lexicon and fallback all of them are spoken.
2. **espeak-ng in a separate helper program**, published under GPL-3.0 with its source, talking to Nexus over a pipe.
   Voice unchanged; more moving parts and a GPL source obligation for the helper.
3. **Leave Kokoro out of public builds** (Windows voice or Piper only). Simplest; clearly worse voice.

Done as option 1 without spaCy (its English model is not on PyPI, so `pip-audit --strict` cannot check it): a small
rule tagger in `sc_copilot/kokoro_g2p.py` replaces spaCy's part-of-speech tags. On 400 sentences from the docs it
matched spaCy-tagged Misaki on all but 20 of 6,259 words (homographs such as "use" or "read"), and it speaks words
spaCy-Misaki left silent. The Windows build now runs `scripts/licence_audit.py --strict`, which fails if a GPL or
unknown-licence package comes back.
