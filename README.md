# shorts-pace-check

**A free Claude Code skill that checks whether your YouTube Short is paced, voiced and mixed like the animated
explainer Shorts that get watched.** Point it at an MP4 and it prints a PASS/FAIL per bar with a fix.

```bash
git clone https://github.com/thereelclub/shorts-pace-check ~/.claude/skills/shorts-pace-check
```

(Or download the zip from https://thereelclub.orcymgroup.tech/free/shorts-pace-check and unzip it into `~/.claude/skills/`.)

Then ask Claude: *"check my Short at renders/final.mp4"*.

Or run it directly, no Claude needed:

```bash
pip install numpy scipy faster-whisper
python3 scripts/pacecheck.py final.mp4
```

## What it checks

| Metric | Genre median | Floor / range |
|---|---|---|
| hard cuts per minute | 40 | ≥ 15.3 |
| loudness | −14.1 LUFS | −17.9 to −7.2 |
| loudness range | 2.7 LU | ≤ 6.8 |
| length | 46 s | 16 to 87 s (warning) |
| first word | 0.0 s | ≤ 0.1 s |
| words per minute | 172 | 118 to 218 |
| longest pause | 1.1 s | ≤ 2.7 s |
| voice over music bed | 7.5 dB | 0.6 to 16 dB |

## Where the numbers come from

We measured 103 animated explainer Shorts from 18 channels (51 hits and 52 flops from those same channels) frame by frame
and on audio, in November 2026. The floor is the line about 90 % of them meet; the target is the median. This script
uses the same cut detector, loudness meter and Whisper word timing that produced the bars. On our own test render it
gives identical values to our internal checker on all 8 measures.

**Honest limit:** hits and flops from the same channel met these floors equally. Passing means your Short isn't in
the bottom 10 % on pace or mix. It does not mean it will go viral.

## FAQ

**Is it free?** Yes, MIT-licensed. No account, no API key, runs locally.

**Does it work for Hindi or other languages?** Yes, use `--whisper small`. The default `base.en` model is
English-only.

**Does it work on CapCut / Remotion / AI-tool exports?** Yes, any MP4 or MOV that ffmpeg can read.

**What's the right loudness for YouTube Shorts?** The genre median is −14.1 LUFS, with a loudness range under about
3 LU. The fix command is in SKILL.md.

**How fast should a Shorts voiceover be?** The median was 172 words per minute; 90 % fall between 118 and 218.

## Want the whole pipeline?

This skill checks a finished cut. [Kits from The Reel Club](https://thereelclub.orcymgroup.tech/?utm_source=github&utm_medium=readme&utm_campaign=shorts-pace-check)
make the cut: one fixed visual style with camera, characters, voice, captions, sound and measured quality gates, run by
your coding agent.

Made by The Reel Club (ORCYM). Data and method: https://thereelclub.orcymgroup.tech/guides. Not affiliated with any channel mentioned in tutorials about this genre.
