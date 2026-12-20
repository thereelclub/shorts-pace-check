---
name: shorts-pace-check
description: Score a finished vertical Short (MP4) against measured genre bars for animated explainer Shorts - hard cuts per minute, loudness (LUFS) and loudness range, length, first word, speaking rate, longest pause and voice-over-music level - and get a PASS/FAIL per bar with a concrete fix. Use when the user asks "is my Short paced right", "check my Short", "is it loud enough for YouTube", "is my voiceover too fast", "QC this render", or after rendering any AI-made, Remotion, CapCut or stickman Short.
---

# Shorts pace check

Scores one finished Short against bars measured on **103 animated explainer Shorts from 18 channels** (stickman,
2D-in-3D, doodle and cartoon explainers; measured frame by frame and on audio, 21 Nov 2026).

- **Floor** = the line about 90 % of those Shorts meet. **Target** = their median.
- A cut below a floor sits in the bottom ~10 % of the genre on that measure.
- **What it is not:** a hit formula. In the sample, a channel's hits and flops met these floors equally. Use it to catch
  a cut that is too slow, too quiet, too fast-talking or has dead air before you post it.

## Run it

```bash
python3 scripts/pacecheck.py path/to/short.mp4            # table + fixes
python3 scripts/pacecheck.py path/to/short.mp4 --json     # machine-readable
python3 scripts/pacecheck.py path/to/short.mp4 --whisper small   # non-English narration
python3 scripts/pacecheck.py path/to/short.mp4 --whisper none    # skip speech rows (no faster-whisper)
```

Needs `ffmpeg`/`ffprobe` on PATH, Python 3.10+, `numpy` and `scipy`. Speech rows need `pip install faster-whisper`
(the `base.en` model downloads once, ~150 MB). About 8 s for a 60 s Short on a laptop CPU.
Exit code: 0 = every hard bar passes, 1 = a hard bar fails, 2 = the file could not be read.

## The bars

| Metric | Target (median) | Floor / range | Hard bar |
|---|---|---|---|
| hard cuts per minute | 40 | ≥ 15.3 | yes |
| loudness | −14.1 LUFS | −17.9 to −7.2 | yes |
| loudness range | 2.7 LU | ≤ 6.8 | yes |
| length | 46 s | 16 to 87 s | warning |
| first word (narrated) | 0.0 s | ≤ 0.1 s | yes |
| words per minute (narrated) | 172 | 118 to 218 | yes |
| longest pause (narrated) | 1.1 s | ≤ 2.7 s | yes |
| voice over music bed (narrated) | 7.5 dB | 0.6 to 16 dB | yes |

"Narrated" = 30 or more words detected; unnarrated cuts skip those rows. Whisper counts "$160,000" as one word, so
number-heavy scripts read slower than they sound.

## After a FAIL

The script prints one fix per failed bar. The common ones:
1. **Too few cuts:** punch in, reframe or change the shot every 1–2 s. Same-scene punch-ins count.
2. **Too quiet or too loud:** `ffmpeg -i in.mp4 -af loudnorm=I=-14:LRA=3:TP=-1 -c:v copy out.mp4`
3. **Late first word:** trim the lead-in so the voice starts on frame 1.
4. **Talking too fast (> 218 wpm):** slow the TTS 5–10 % or cut words; too slow (< 118): tighten gaps.
5. **No music bed / bed too loud:** keep a bed under the voice the whole time, 7–11 dB below it.

Re-run until it prints `RESULT: PASS`.

## Scope

This free check covers 8 measures. It does **not** score the stimulus clock (cuts + motion spikes + SFX hits per
minute), the hook's first visual change, bass hits or pitch spread of the voice. Those, plus a full production
pipeline for one fixed visual style, are in The Reel Club kits: https://thereelclub.orcymgroup.tech/?utm_source=skillzip&utm_medium=skill&utm_campaign=shorts-pace-check
