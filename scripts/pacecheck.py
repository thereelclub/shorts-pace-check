#!/usr/bin/env python3
"""shorts-pace-check: score a finished vertical Short against measured genre bars.

usage: python3 pacecheck.py VIDEO.mp4 [--whisper base.en|small|none] [--json]

Measures, with the same method used to build the bars:
  hard cuts per minute, first cut, length            (ffmpeg frames at 160 px, HSV content change)
  loudness (LUFS) and loudness range (LU)            (ffmpeg ebur128)
  first word, words per minute, longest pause,       (faster-whisper word timestamps, optional)
  voice over music bed (dB)

Bars come from 103 animated explainer Shorts (18 channels, measured 21 Nov 2026). "Floor" is the line about
90 % of those Shorts meet; "target" is their median. Meeting the floor is the entry ticket, not a hit formula:
in that sample, hits and flops from the same channel met it equally.

Needs: ffmpeg + ffprobe on PATH, Python 3.10+, numpy, scipy. Speech rows need `pip install faster-whisper`.
Exit code 0 = every hard bar passes, 1 = at least one hard bar fails, 2 = could not analyse.
"""
import argparse, json, re, subprocess, sys

import numpy as np
from scipy.ndimage import maximum_filter1d, median_filter, uniform_filter1d

# p10 / p50 / p90 over the genre sample. dir: +1 higher is better, -1 lower is better, 0 inside a range.
BARS = {
    "cuts_pm":       dict(label="hard cuts per minute",         p10=15.31, p50=39.98, p90=73.04, dir=+1, hard=True,  speech=False),
    "lufs":          dict(label="loudness (LUFS)",              p10=-17.88, p50=-14.1, p90=-7.2, dir=0,  hard=True,  speech=False),
    "lra":           dict(label="loudness range (LU)",          p10=1.52, p50=2.7, p90=6.76,     dir=-1, hard=True,  speech=False),
    "duration":      dict(label="length (s)",                   p10=16.43, p50=46.19, p90=87.38, dir=0,  hard=False, speech=False),
    "first_word":    dict(label="first word (s)",               p10=0.0, p50=0.0, p90=0.1,       dir=-1, hard=True,  speech=True),
    "wpm":           dict(label="words per minute",             p10=118.35, p50=171.85, p90=217.9, dir=0, hard=True, speech=True),
    "longest_pause": dict(label="longest pause (s)",            p10=0.54, p50=1.06, p90=2.74,    dir=-1, hard=True,  speech=True),
    "voice_bed":     dict(label="voice over music bed (dB)",    p10=0.63, p50=7.52, p90=16.1,    dir=0,  hard=True,  speech=True),
}

FIX = {
    "cuts_pm": "Cut more: punch in, reframe or change the shot every 1-2 s. Same-set punch-ins count.",
    "lufs": "Master to about -14 LUFS (ffmpeg: -af loudnorm=I=-14:LRA=3:TP=-1).",
    "lra": "Compress: the genre keeps loudness steady (range about 3 LU).",
    "duration": "Most genre Shorts run 16-87 s; the median is 46 s.",
    "first_word": "Start speaking on frame 1. Trim lead-in silence.",
    "wpm": "Genre narration runs about 170 wpm (118-218). Tighten TTS gaps or speed up 5-10 %.",
    "longest_pause": "Close any pause over about 2.7 s, or fill it with an SFX hit.",
    "voice_bed": "Keep a music bed under the voice the whole time, 7-11 dB below it. Never silence, never louder.",
}


def probe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams",
                                   "-show_format", str(path)], capture_output=True, text=True, check=True).stdout)
    v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
    num, den = map(int, v.get("avg_frame_rate", "30/1").split("/"))
    return dict(w=int(v["width"]), h=int(v["height"]), fps=num / den if den else 30.0,
                dur=float(j["format"]["duration"]), has_audio=any(s["codec_type"] == "audio" for s in j["streams"]))


def frames(path, W, H, fps, n=240):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf",
                          f"fps={fps:.5f},scale={W}:{H}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE, bufsize=10 ** 7)
    fsz = W * H * 3
    while True:
        buf = p.stdout.read(fsz * n)
        if not buf:
            break
        k = len(buf) // fsz
        if k:
            yield np.frombuffer(buf[: k * fsz], np.uint8).reshape(k, H, W, 3)
    p.wait()


def hsv(f):
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    mx, mn = f.max(-1), f.min(-1)
    d = mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6) * 255, 0)
    dd = np.maximum(d, 1e-6)
    rc, gc, bc = (mx - r) / dd, (mx - g) / dd, (mx - b) / dd
    h = np.where(r == mx, bc - gc, np.where(g == mx, 2 + rc - bc, 4 + gc - rc))
    return np.where(d > 0, (h / 6) % 1 * 180, 0), s, mx


def pick_peaks(x, w_max, w_avg, delta, wait, floor=None):
    if len(x) == 0:
        return np.array([], int)
    ok = (x >= maximum_filter1d(x, 2 * w_max + 1)) & (x >= uniform_filter1d(x, 2 * w_avg + 1) + delta)
    if floor is not None:
        ok &= x >= floor
    out = []
    for i in np.where(ok)[0]:
        if not out or i - out[-1] >= wait:
            out.append(i)
        elif x[i] > x[out[-1]]:
            out[-1] = i
    return np.array(out, int)


def cuts(path, info):
    fps = min(info["fps"], 30.0)
    L = 160
    if info["w"] >= info["h"]:
        W, H = L, int(round(L * info["h"] / info["w"] / 2) * 2)
    else:
        H, W = L, int(round(L * info["w"] / info["h"] / 2) * 2)
    content, thumbs, prev = [], [], None
    for ch in frames(path, W, H, fps):
        f = ch.astype(np.float32)
        h, s, v = hsv(f)
        Y = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
        first = prev if prev else (h[0], s[0], v[0])
        hh, ss, vv = (np.concatenate([first[i][None], x]) for i, x in enumerate((h, s, v)))
        content.append((np.abs(np.diff(hh, axis=0)).mean((1, 2)) + np.abs(np.diff(ss, axis=0)).mean((1, 2))
                        + np.abs(np.diff(vv, axis=0)).mean((1, 2))) / 3)
        h5, w5 = Y.shape[1] // 5, Y.shape[2] // 5
        thumbs.append(Y[:, :h5 * 5, :w5 * 5].reshape(len(f), h5, 5, w5, 5).mean((2, 4)).astype(np.float32))
        prev = (h[-1], s[-1], v[-1])
    c = np.concatenate(content).astype(np.float32); c[0] = 0
    T = np.concatenate(thumbs)
    n = len(c)
    k3 = max(1, int(0.3 * fps))
    P = np.zeros(n, np.float32)
    P[1:n - k3] = np.abs(T[1 + k3:n] - T[0:n - 1 - k3]).mean((1, 2))
    med = median_filter(c, size=max(3, int(fps)) | 1)
    hard = (c >= 27) | ((c >= 8) & (c >= 5 * np.maximum(med, 0.8)) & (P >= 5))
    h2 = max(1, int(0.2 * fps))
    D = np.zeros(n, np.float32)
    D[h2:n - h2] = np.abs(T[2 * h2:] - T[:n - 2 * h2]).mean((1, 2))
    soft = np.zeros(n, bool)
    soft[pick_peaks(D, h2, int(fps), 0, int(0.4 * fps), floor=10.0)] = True
    min_gap = max(1, int(0.3 * fps))
    score = np.maximum(c, D * 2.5)
    out = []
    for i in np.where(hard | soft)[0]:
        if out and i - out[-1] < min_gap:
            if score[i] > score[out[-1]]:
                out[-1] = i
            continue
        out.append(i)
    return np.array([i for i in out if 0.15 * fps < i < n - 0.3 * fps], float) / fps


def loudness(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    summ = r.stderr[r.stderr.rfind("Summary:"):]
    g = lambda k: float(re.search(k, summ).group(1)) if re.search(k, summ) else None
    return g(r"I:\s*(-?[\d.]+) LUFS"), g(r"LRA:\s*(-?[\d.]+) LU")


def audio(path, sr):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def speech(path, model_name, dur):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None, "faster-whisper not installed (pip install faster-whisper); speech rows skipped"
    m = WhisperModel(model_name, device="cpu", compute_type="int8")
    segs, _ = m.transcribe(audio(path, 16000), word_timestamps=True, vad_filter=False, beam_size=1,
                           condition_on_previous_text=False)
    words = [(w.start, w.end, w.word.strip()) for sg in segs for w in (sg.words or [])]
    if len(words) < 30:
        return dict(n_words=len(words)), "fewer than 30 words: treated as unnarrated, speech rows skipped"
    s = np.array([w[0] for w in words]); e = np.array([w[1] for w in words])
    g = s[1:] - e[:-1]
    span = max(1e-6, e[-1] - s[0])
    y = audio(path, 22050)
    w50 = int(0.05 * 22050); m50 = len(y) // w50
    rms = 20 * np.log10(np.sqrt((y[: m50 * w50].reshape(m50, w50) ** 2).mean(1)) + 1e-8)
    rt = np.arange(m50) * 0.05 + 0.025
    inw = np.zeros(m50, bool); gapm = np.zeros(m50, bool)
    for a, b in zip(s, e):
        inw[(rt >= a) & (rt <= b)] = True
    for i in np.where(g >= 0.3)[0]:
        gapm[(rt >= e[i] + 0.08) & (rt <= s[i + 1] - 0.08)] = True
    gapm[rt < s[0] - 0.1] = True
    gapm[rt > e[-1] + 0.1] = True
    vb = (float(np.median(rms[inw])) - float(np.median(rms[gapm]))) if inw.any() and gapm.sum() > 4 else None
    hook = " ".join(w[2] for w in words if w[0] < 3)
    return dict(n_words=len(words), first_word=float(s[0]), wpm=len(words) / span * 60,
                longest_pause=float(g.max()) if len(g) else None, voice_bed=vb, hook=hook), None


def verdict(k, v):
    b = BARS[k]
    if k == "first_word":
        return v <= 0.1, "<= 0.1"
    if b["dir"] > 0:
        return v >= b["p10"], f">= {b['p10']:g}"
    if b["dir"] < 0:
        return v <= b["p90"], f"<= {b['p90']:g}"
    return b["p10"] <= v <= b["p90"], f"{b['p10']:g} to {b['p90']:g}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video")
    ap.add_argument("--whisper", default="base.en", help="faster-whisper model; 'small' for non-English; 'none' to skip")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        info = probe(a.video)
    except Exception as ex:  # noqa: BLE001
        print(f"could not read {a.video}: {ex}", file=sys.stderr); sys.exit(2)
    ct = cuts(a.video, info)
    vals = dict(duration=info["dur"], cuts_pm=len(ct) / info["dur"] * 60)
    notes = []
    if info["has_audio"]:
        vals["lufs"], vals["lra"] = loudness(a.video)
        if a.whisper != "none":
            sp, note = speech(a.video, a.whisper, info["dur"])
            if note:
                notes.append(note)
            if sp and sp.get("n_words", 0) >= 30:
                vals.update({k: sp[k] for k in ("first_word", "wpm", "longest_pause", "voice_bed")})
                notes.append(f'hook (first 3 s): "{sp["hook"]}"')
    else:
        notes.append("no audio track: loudness and speech rows skipped")
    rows, ok = [], True
    for k, b in BARS.items():
        v = vals.get(k)
        if v is None:
            rows.append(dict(key=k, label=b["label"], value=None, status="skip")); continue
        good, bar = verdict(k, v)
        status = "PASS" if good else ("FAIL" if b["hard"] else "warn")
        ok &= good or not b["hard"]
        rows.append(dict(key=k, label=b["label"], value=round(v, 2), target=b["p50"], floor=bar, status=status,
                         fix=None if good else FIX[k]))
    if a.json:
        print(json.dumps(dict(video=a.video, result="PASS" if ok else "FAIL", rows=rows, notes=notes), indent=2))
    else:
        print(f"\n{a.video}  ({info['w']}x{info['h']}, {info['dur']:.1f} s)  vs 103 genre Shorts")
        print(f"  {'':5} {'metric':<28} {'yours':>8} {'target':>8}  floor")
        for r in rows:
            if r["status"] == "skip":
                print(f"  {'skip':5} {r['label']:<28} {'-':>8}"); continue
            print(f"  {r['status']:5} {r['label']:<28} {r['value']:>8.2f} {r['target']:>8g}  {r['floor']}")
        for r in rows:
            if r.get("fix"):
                print(f"  fix  {r['label']}: {r['fix']}")
        for nte in notes:
            print(f"  note {nte}")
        print("  Meeting the floor is the entry ticket, not a hit formula.")
        print("  RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
