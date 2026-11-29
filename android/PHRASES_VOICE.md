# Watch phrase clips (WATCH.md §10)

- **en/**: Gradium catalogue voice **Everly** (`vjFyp2BcCyTlUmYb`, en-us, "rounded, soft-edged, easy relaxed delivery"), exact §10 English texts.
- **de/**: Gradium catalogue voice **Nele** (`2A2fFf8SkDEJ8nzx`, de-de, "rounded, open tone, easy flowing rhythm"), German translations of §10 ("Sie" form, same meaning, no time promises).
- **CHIME.wav** stays a tone (rescuer ring), the same file in both languages.
- Processing: Gradium 48 kHz WAV → trim leading/trailing silence (−45 dB) → gain to −16 LUFS integrated (measured per clip, all within ±0.7 dB) → limiter at −1.5 dBFS → 16 kHz mono s16 (ffmpeg).
- Candidates considered for ARE_YOU_TRAPPED: Everly, Elsie (en-gb), Max (en-ca). The samples are outside the repo in `assets/voice_samples/`.
