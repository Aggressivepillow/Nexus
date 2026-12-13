# Phase 5/6 — voice and desktop preview

## Setup
Install the optional voice packages with `python -m pip install -r requirements-voice.txt`. Obtain a complete local CTranslate2 faster-whisper model folder, such as https://huggingface.co/Systran/faster-whisper-tiny.en, containing model.bin, config.json, tokenizer.json and preprocessor_config.json. Model downloads are manual. Select the folder in Settings. Transcription uses CPU INT8, two threads, English, and 16 kHz mono audio. Unsupported microphones report an error.

Hold to talk or use Ctrl+Enter while the app has focus. Review the transcript before sending. Capture is limited to 30 seconds. Optional one-shot wake listener uses Windows System.Speech recognition and the default microphone for approximately 60 seconds; after detection, it records for eight seconds. Arm it manually, or disarm at any time. No persistent microphone monitoring, automatic submission, or audio uploads. Windows desktop TTS uses the default output device; specify an exact installed voice name or leave blank. Stop speech, speed, volume, and opt-in spoken replies/alerts are supported.

## Desktop
Command deck, Operations, Settings and Diagnostics tabs; an optional separate always-on-top status window; tray show/hide/exit; locally stored configuration; profile/personality and performance controls; hangar/inventory display shortcuts; diagnostic checks of knowledge, Ollama and audio dependencies. Game monitoring remains opt-in and read-only. Overlay is not injected into the game.

## Validation
50 tests passed locally; one Qt startup test skipped because PySide6 was unavailable. Audio/model tests use simulated dependencies. Windows audio, actual model inference, wake recognition, overlay, tray, packaging and gameplay compatibility require runtime verification. The manual Windows Actions workflow includes voice dependencies; it has not run. Global in-game PTT, persistent wake-word mode, neural TTS, full inventory editing UI, installer and updates remain open. No CIG approval is claimed.
