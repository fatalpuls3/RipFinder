"""
find_mixes.py - detect whether mp3s look ripped from a DJ mix.

A rip of the ORIGINAL song has clean edges: beats stop at the song's ending,
energy fades to silence, and there is a fade-in at the start. A track lifted
out of a mix bleeds into the next song: beats run right up to the last second,
energy does not decay, and crossfade ramps appear at the boundaries.

For each file we score the first and last --window seconds (default 2.0) on
three signals (max score 8):
  * beat continuity  - beats still firing right up to the END edge
  * energy decay     - energy at each edge close to the middle-of-file average
  * crossfade ramp   - energy rising into the end edge / falling away from the start edge

Verdicts: from-mix / standalone / uncertain, written to MixCheck.txt.

Usage:
    python find_mixes.py "E:/DLMusic/1Go Through"
    python find_mixes.py "E:/DLMusic/1Go Through" --window 3
"""
import argparse
import traceback
from pathlib import Path

import librosa
import numpy as np


def beat_times(y, sr):
    try:
        tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
        tempo = float(np.atleast_1d(tempo)[0])
        return librosa.frames_to_time(beats, sr=sr), tempo
    except Exception:
        return np.array([]), 0.0


def edge_signals(rms, times, beats, tempo, dur, window, edge):
    """Return (score, reasons) for one edge ('start' or 'end' of the file)."""
    median = float(np.median(rms)) or 1.0
    anchor = 0.0 if edge == "start" else dur
    # tolerance for "beat still firing at the edge": a quarter of a beat, min 0.3s
    tol = max(0.3, (60.0 / tempo) * 0.25) if tempo > 0 else 0.3

    score = 0
    reasons = []

    # 1. beats running right up to the edge (end edge only - every track has beats at its start)
    if edge == "end":
        near = beats[np.abs(beats - anchor) < tol]
        if len(near):
            score += 2
            reasons.append("beats run to the edge")

    # 2. energy at the edge close to the middle-of-file average (no fade in/out)
    edge_mask = np.abs(times - anchor) < 1.0
    edge_rms = float(np.mean(rms[edge_mask])) if edge_mask.any() else 0.0
    ratio = edge_rms / median
    if ratio > 0.75:
        score += 2
        reasons.append(f"no energy decay at edge ({ratio:.0%} of average)")

    # 3. crossfade ramp over the window
    win_mask = np.abs(times - anchor) < window
    if win_mask.sum() >= 8:
        t = times[win_mask] - anchor
        v = rms[win_mask] / median
        slope = np.polyfit(t, v, 1)[0]  # per second, normalized
        # at the end, energy climbing toward the edge = blending INTO the next track;
        # at the start, energy already high and falling away = tail of a blend
        if edge == "end" and slope > 0.15:
            score += 1
            reasons.append(f"energy rising into the edge (slope {slope:+.2f}/s)")
        elif edge == "start" and slope < -0.15:
            score += 1
            reasons.append(f"energy falling away from the edge (slope {slope:+.2f}/s)")

    return score, reasons


def classify(path, window=2.0):
    y, sr = librosa.load(str(path), sr=22050, mono=True)
    dur = len(y) / sr
    if dur < window * 2 + 4:
        return "uncertain", ["file too short for edge analysis"], {}

    rms = librosa.feature.rms(y=y)[0]
    times = librosa.times_like(rms, sr=sr)
    beats, tempo = beat_times(y, sr)

    start_score, start_reasons = edge_signals(rms, times, beats, tempo, dur, window, "start")
    end_score, end_reasons = edge_signals(rms, times, beats, tempo, dur, window, "end")

    total = start_score + end_score  # max 8
    if total >= 4:
        verdict = "from-mix"
    elif total <= 1:
        verdict = "standalone"
    else:
        verdict = "uncertain"

    info = {"tempo": round(tempo, 1), "duration": round(dur, 1),
            "start": start_reasons, "end": end_reasons, "score": total}
    return verdict, start_reasons + end_reasons, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--window", type=float, default=2.0, help="edge window seconds (default 2)")
    args = ap.parse_args()

    files = sorted(Path(args.folder).glob("*.mp3"))  # top level only
    print(f"Found {len(files)} mp3 files")

    with open("MixCheck.txt", "w", encoding="utf-8") as out:
        out.write(f"Mix/rip analysis of: {args.folder}\n\n")

        for i, f in enumerate(files, 1):
            print(f"[{i}/{len(files)}] {f.name}")
            try:
                verdict, reasons, info = classify(f, args.window)
            except Exception:
                traceback.print_exc()
                out.write(f"{f.name}\n    (failed to analyze)\n\n")
                continue

            out.write(f"{f.name}  ->  {verdict}\n")
            out.write(f"    tempo {info['tempo']} bpm, {info['duration']}s, score {info['score']}/8\n")
            if reasons:
                for r in reasons:
                    out.write(f"    - {r}\n")
            else:
                out.write("    (clean edges - looks standalone)\n")
            out.write("\n")
            out.flush()

    print("\nDone. See MixCheck.txt")


if __name__ == "__main__":
    main()