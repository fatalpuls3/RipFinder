"""
find_mixes.py - detect whether mp3s look ripped from a DJ mix (v2).

A rip of the ORIGINAL song ends cleanly: energy fades out (or a final hit
rings out), the intro fades in, and nothing else is playing. A track lifted
out of a DJ mix bleeds into the next song: the next track's energy is
audible at the boundary.

Why v2 beats the old beat-count score: DJ tracks often end on a drum break
(kick drops out, snare/hat/clap run to the end), so "beats to the edge"
fires on legit standalone tracks too. Drum breaks, however, keep the same
tempo and don't add extra events. Blends do:

  * onset burst    - two tracks playing at once = more onsets than usual
  * tempo shift    - a non-beat-matched blend changes tempo near the edge
                     (measured with the onset envelope, a beat-grid fit and a
                     rekordbox-style BPM range fold, so octave errors and
                     quiet tails don't fake a shift)
  * harmonic shift - chord content at the edge differs from the track's body
                     (a different key/track bleeding in; not every blend
                     shifts key, but when it does it's strong evidence)
  * energy rise    - the next track fades in over this one's tail
  * no fade-out    - music still at full energy when the file ends

Verdicts are rule-based, not a flat total:
  * from-mix (high)   - onset burst or tempo shift at either edge (alone is enough)
  * from-mix (medium) - energy ramp or harmonic shift at an edge
  * standalone        - no evidence at all: clean fade at both edges
  * uncertain         - only weak signals (e.g. full energy at the end, which
                        could be a drum break OR a blend); review by ear

Usage:
    python find_mixes.py "E:/DLMusic/1Go Through"
    python find_mixes.py "E:/DLMusic/1Go Through" --window 8
    python find_mixes.py "E:/DLMusic/1Go Through" --bpm-range 90-160
"""
import argparse
import traceback
from pathlib import Path

import librosa
import numpy as np


BURST_WIN = 2.0    # seconds of audio used for the onset-burst check
RAMP_WIN = 3.0     # seconds used for the energy-ramp check
STILL_WIN = 1.5    # seconds used for the "still at full energy" check
BURST_RATIO = 1.8  # edge onset density must be 1.8x the track's median
TEMPO_SHIFT = 0.04 # local tempo must differ 4% from global
TEMPO_WIN = 12.0    # seconds of audio used for each edge's local tempo check
DEFAULT_BPM_RANGE = (78.0, 155.0)  # rekordbox-style range: estimates outside
                                   # it get folded one octave back into it
STILL_RATIO = 0.8  # edge energy >= 80% of median counts as "no fade"
RAMP_SLOPE = 0.15  # normalized energy slope per second for a ramp
HARMONIC_SIM = 0.75 # edge-vs-body chroma similarity below this = harmonic shift
                    # (calibrated: same-track edges measure 0.95-1.0, so this
                    #  leaves headroom while still catching true key changes)


def track_tempo(y, sr, onsets, t0, t1):
    """Tempo of [t0, t1) in bpm, or None if it can't be measured reliably.

    beat_track needs the onset envelope: without it the beat grid collapses
    to half-tempo values on drum-heavy tracks (69.8 for a 143 bpm track).
    The raw tempo is also quantized to whole analysis frames (at 22050 Hz /
    hop 512 it can only be 2584/integer); a least-squares fit through the
    beat frames gives the sub-frame value DJ software reports.
    """
    f0, f1 = int(round(t0 * sr / 512)), int(round(t1 * sr / 512))
    seg_env = onsets[f0:f1]
    seg = y[int(t0 * sr):int(t1 * sr)]
    if len(seg) < sr * 6 or len(seg_env) < 128:
        return None
    try:
        tempo, beats = librosa.beat.beat_track(y=seg, sr=sr, onset_envelope=seg_env)
    except Exception:
        return None
    tempo = float(np.atleast_1d(tempo)[0])
    if len(beats) >= 4:
        slope = np.polyfit(np.arange(len(beats)), beats, 1)[0]
        if slope > 1:
            fit = 60.0 * (sr / 512) / slope
            if 0.75 * tempo < fit < 1.35 * tempo:
                tempo = fit
    return tempo


def fold_to_range(tempo, lo, hi):
    """Rekordbox/Engine DJ style BPM range folding. Beat trackers routinely
    return half (or double) tempo on drum-heavy tracks; DJ tools offer a BPM
    range setting so the analysis knows what tempo family it is looking for.
    If the measured tempo falls outside the range, shift it one octave (x2 or
    /2) into it - only one direction can ever land inside the range, so the
    correction is unambiguous. Estimates that cannot fold into the range are
    returned unchanged."""
    if tempo <= 0:
        return tempo
    if tempo < lo:
        doubled = tempo * 2
        return doubled if doubled <= hi else tempo
    if tempo > hi:
        halved = tempo / 2
        return halved if halved >= lo else tempo
    return tempo


def analyze(path, window=5.0, bpm_range=DEFAULT_BPM_RANGE):
    lo, hi = bpm_range
    y, sr = librosa.load(str(path), sr=22050, mono=True)
    dur = len(y) / sr
    if dur < window * 2 + 6:
        return "uncertain", ["file too short for edge analysis"], {}

    rms = librosa.feature.rms(y=y)[0]
    times = librosa.times_like(rms, sr=sr)
    onsets = librosa.onset.onset_strength(y=y, sr=sr)
    onset_times = librosa.times_like(onsets, sr=sr)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
    chroma_times = librosa.times_like(chroma, sr=sr)

    # global tempo: envelope-aware beat tracking with a beat-grid refinement,
    # folded into the user's BPM range so half/double-tempo estimates land
    # where DJ software would put them (69.8 -> 139.6, not a fake 2x shift)
    gtempo = fold_to_range(track_tempo(y, sr, onsets, 0.0, dur) or 0.0, lo, hi)

    # onset density per 1-second bin -> track-wide median (robust baseline)
    edges = np.arange(0, dur + 1, 1.0)
    idx = np.clip(np.digitize(onset_times, edges) - 1, 0, len(edges) - 2)
    bin_sum = np.zeros(len(edges) - 1)
    bin_cnt = np.zeros(len(edges) - 1)
    np.add.at(bin_sum, idx, onsets)
    np.add.at(bin_cnt, idx, 1)
    dens = bin_sum / np.maximum(bin_cnt, 1)
    base = float(np.median(dens[bin_cnt > 0])) or 1.0

    median_rms = float(np.median(rms)) or 1.0

    def edge_evidence(t0, t1, edge, inward):
        """Signals for one edge. `inward` is +1 at the end, -1 at the start."""
        ev = []
        still = False  # only meaningful at the end edge

        # 1. onset burst - another track bleeding in
        mask = (onset_times >= t0) & (onset_times <= t1)
        local_dens = float(np.mean(onsets[mask])) if mask.any() else 0.0
        if local_dens >= BURST_RATIO * base:
            ev.append((f"onset burst at {edge} edge ({local_dens / base:.0%} of average "
                       f"density - another track is bleeding in)", 3))

        # 2. tempo shift - non-beat-matched blend. Tempo is measured on a
        #    12-second window reaching across the edge, with the onset
        #    envelope and a beat-grid fit; a quiet fade-out tail (below half
        #    the track's median energy) is skipped - beat tracking on silence
        #    is meaningless and would fake a shift.
        w_mask = np.abs(times - (t1 if inward > 0 else t0)) < window
        w_rms = float(np.mean(rms[w_mask])) if w_mask.any() else 0.0
        ta = t1 if inward > 0 else t0
        ts0 = max(0.0, ta - TEMPO_WIN) if inward > 0 else ta
        ts1 = dur if inward > 0 else min(dur, ta + TEMPO_WIN)
        t_mask = (times >= ts0) & (times < ts1)
        t_rms = float(np.mean(rms[t_mask])) if t_mask.any() else 0.0
        lt = track_tempo(y, sr, onsets, ts0, ts1) if t_rms >= 0.5 * median_rms else None
        if lt:
            lt = fold_to_range(lt, lo, hi)
        if lt and gtempo > 0 and abs(lt - gtempo) / gtempo >= TEMPO_SHIFT:
            ev.append((f"tempo shift at {edge} edge ({lt:.1f} vs {gtempo:.1f} bpm "
                       f"- different track bleeding in)", 3))

        # 3. still at full energy - no fade-out (END edge only: dance tracks
        #    legitimately start at full energy, so a start-edge fade-in check
        #    fires on every file and proves nothing)
        if inward > 0:
            e_mask = np.abs(times - t1) < STILL_WIN
            e_rms = float(np.mean(rms[e_mask])) if e_mask.any() else 0.0
            still = e_rms / median_rms >= STILL_RATIO
            if still:
                ev.append((f"still at full energy at end edge "
                           f"({e_rms / median_rms:.0%} of average - no fade-out)", 1))

        # 4. energy ramp - next/previous track fading over this one
        r_mask = np.abs(times - (t1 if inward > 0 else t0)) < RAMP_WIN
        if r_mask.sum() >= 8:
            t = times[r_mask] - (t1 if inward > 0 else t0)
            v = rms[r_mask] / median_rms
            slope = np.polyfit(t, v, 1)[0]
            if inward > 0 and slope > RAMP_SLOPE:
                ev.append((f"energy rising into {edge} edge ({slope:+.2f}/s - "
                           f"next track fading in)", 2))
            elif inward < 0 and slope < -RAMP_SLOPE:
                ev.append((f"energy falling away from {edge} edge ({slope:+.2f}/s - "
                           f"tail of a blend)", 2))

        # 5. harmonic shift - chord content at the edge differs from the body.
        #    Same energy guard as tempo: chroma on a silent fade-out tail is
        #    noise and would fake a shift.
        anchor = t1 if inward > 0 else t0
        if w_rms >= 0.5 * median_rms:
            c_mask = np.abs(chroma_times - anchor) < window
            b_mask = np.abs(chroma_times - anchor) >= window
            if c_mask.any() and b_mask.any():
                edge_c = chroma[:, c_mask].mean(axis=1)
                body_c = chroma[:, b_mask].mean(axis=1)
                sim = float(np.dot(edge_c, body_c) /
                            (np.linalg.norm(edge_c) * np.linalg.norm(body_c) + 1e-9))
                if sim < HARMONIC_SIM:
                    ev.append((f"harmonic content differs at {edge} edge "
                               f"(chroma similarity {sim:.2f} vs track body - "
                               f"different key/track bleeding in)", 2))

        return ev, still

    end_ev, end_still = edge_evidence(max(0.0, dur - window), dur, "end", +1)
    start_ev, start_still = edge_evidence(0.0, min(dur, window), "start", -1)

    burst_or_shift = any(w >= 3 for _, w in end_ev + start_ev)
    ramp = any(w >= 2 for _, w in end_ev + start_ev)
    total = sum(w for _, w in end_ev + start_ev)

    if burst_or_shift:
        # another track's events or tempo at an edge - alone is strong proof
        verdict, conf = "from-mix", "high"
    elif ramp:
        # energy ramp or harmonic shift at an edge - blending signature
        verdict, conf = "from-mix", "medium"
    elif total == 0:
        # clean fade at both edges, nothing else bleeding in
        verdict, conf = "standalone", "high"
    else:
        # only weak evidence (e.g. full energy at the end - could be a drum
        # break or a blend): needs a human ear
        verdict, conf = "uncertain", ""

    info = {"tempo": round(gtempo, 1), "duration": round(dur, 1),
            "evidence": end_ev + start_ev, "total": total}
    return verdict, conf, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--window", type=float, default=5.0,
                    help="edge analysis window in seconds (default 5)")
    ap.add_argument("--bpm-range", default="78-155",
                    help="BPM range for octave folding, e.g. 78-155 (default "
                         "78-155, matching rekordbox)")
    args = ap.parse_args()

    try:
        lo, hi = (float(x) for x in args.bpm_range.split("-", 1))
    except ValueError:
        ap.error("--bpm-range must look like 78-155")
    if lo >= hi:
        ap.error("--bpm-range low end must be below high end")

    files = sorted(Path(args.folder).glob("*.mp3"))  # top level only
    print(f"Found {len(files)} mp3 files")

    counts = {"from-mix": 0, "standalone": 0, "uncertain": 0}

    with open("MixCheck.txt", "w", encoding="utf-8") as out:
        out.write(f"Mix/rip analysis of: {args.folder}\n\n")

        for i, f in enumerate(files, 1):
            print(f"[{i}/{len(files)}] {f.name}")
            try:
                verdict, conf, info = analyze(f, args.window, (lo, hi))
            except Exception:
                traceback.print_exc()
                out.write(f"{f.name}\n    (failed to analyze)\n\n")
                continue

            counts[verdict] += 1
            label = f"{verdict} ({conf} confidence)" if conf else verdict
            out.write(f"{f.name}  ->  {label}\n")
            out.write(f"    tempo {info['tempo']} bpm, {info['duration']}s\n")
            if info["evidence"]:
                for text, w in info["evidence"]:
                    out.write(f"    - {text} (+{w})\n")
            else:
                out.write("    (clean fade at both edges - looks standalone)\n")
            out.write("\n")
            out.flush()

        out.write(f"Summary: {counts['from-mix']} from-mix, "
                  f"{counts['standalone']} standalone, "
                  f"{counts['uncertain']} uncertain\n")

    print("\nDone. See MixCheck.txt")


if __name__ == "__main__":
    main()