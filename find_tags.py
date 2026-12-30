"""
find_tags.py - transcribe mp3s in ONE folder (not subfolders) and write review lists.

Outputs (in the folder you run the command from):
    FoundVocals.txt - only files where speech was found: timestamps + words
    fullreview.txt  - every file (including ones with no speech), timestamps + words

Usage:
    python find_tags.py "E:/DLMusic/1Go Through"
    python find_tags.py "E:/DLMusic/1Go Through" --edges-only
    python find_tags.py "E:/DLMusic/1Go Through" --model medium
"""
import argparse
import traceback
from pathlib import Path

from faster_whisper import WhisperModel


def mmss(sec):
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def transcribe(model, path):
    segments, info = model.transcribe(
        str(path),
        vad_filter=True,
        vad_parameters=dict(threshold=0.3, min_speech_duration_ms=100),
        beam_size=1,
        condition_on_previous_text=False,
    )
    return [(s.start, s.end, s.text.strip()) for s in segments if s.text.strip()], info.duration


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--model", default="small", help="tiny/base/small/medium")
    ap.add_argument("--edges-only", action="store_true", help="only keep speech in first/last 30s")
    ap.add_argument("--device", default="cpu", help="cpu or cuda")
    args = ap.parse_args()

    files = sorted(Path(args.folder).glob("*.mp3"))  # top level only
    print(f"Found {len(files)} mp3 files")
    compute = "int8" if args.device == "cpu" else "float16"
    model = WhisperModel(args.model, device=args.device, compute_type=compute)

    with open("fullreview.txt", "w", encoding="utf-8") as full, \
         open("FoundVocals.txt", "w", encoding="utf-8") as found:
        found.write(f"Files with speech found in: {args.folder}\n\n")

        for i, f in enumerate(files, 1):
            print(f"[{i}/{len(files)}] {f.name}")
            try:
                segs, dur = transcribe(model, f)
            except Exception:
                traceback.print_exc()
                full.write(f"{f.name}\n    (failed to process)\n\n")
                continue

            if args.edges_only:
                segs = [s for s in segs if not (30 < s[0] < dur - 30)]

            full.write(f"{f.name}\n")
            if not segs:
                full.write("    (no speech found)\n")
            else:
                found.write(f"{f.name}\n")
                for start, end, text in segs:
                    found.write(f"    {mmss(start)}  {text}\n")
                found.write("\n")
            for start, end, text in segs:
                full.write(f"    {mmss(start)}  {text}\n")
            full.write("\n")
            full.flush()
            found.flush()

    print("\nDone. See FoundVocals.txt and fullreview.txt")


if __name__ == "__main__":
    main()
