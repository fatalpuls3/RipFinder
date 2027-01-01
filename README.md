# RipFinder

I, yes, vibe coded this tool in order to help me scan songs that I had acquired back in the day (when you know things were being done) in order to see if they were ripped from a podcast, dj show or had some sort of DJ tag in them.  Because if they do, theres no sense in adding them to my DJ library and I will have to go purchase those tracks fresh.
This tool will generate a report where you can preview the tracks, seek on the tracks, click the time stamps a spoke word, DD tag, podcast tagline is to locate and verify its findings.  This tool will also attempt to detect whether or not the song was ripped from a DJ mix versus the song being in its original unmixed form.  The DJ mix deteciton is in the early stages of being tuned so there could be some htis or misses that are not valid. You are the DJ, you can listen form the report to determine if the finding is right.

## Install (portable package - recommended)

The portable package is a self-contained zip: Python, all dependencies, and the scripts bundled together. Nothing to install on the target machine — no Python, no admin rights, no configuration.

### Getting the package

Build it from this repo on any Windows machine:

```powershell
.\build_portable.ps1
```

That downloads the Python embeddable runtime (3.12), installs the pinned dependencies from `requirements.txt`, and writes `dist\RipFinder-1.0-win64.zip` (~230 MB). Pass `-Version 1.1` to bump the version or `-PythonVersion 3.11.9` to target a different runtime. You can also just take a `RipFinder-*-win64.zip` that someone already built.

### Using it

1. Unzip `RipFinder-<version>-win64.zip` anywhere, e.g. `C:\Tools\RipFinder`.
2. Double-click `find_djtags.bat` in that folder.
3. Enter the folder of MP3s to scan (top-level `.mp3` files only) and pick a Whisper model (Enter = `small`).
4. The scan runs, writes `RipFinder-YYYY-DD-MM.html` into the scanned folder, and opens it in your browser.

The package layout:

```
RipFinder-1.0-win64\
  find_djtags.bat      <- run this
  find_tags.py  find_mixes.py  make_report.py
  requirements.txt  README.txt
  python\              <- bundled Python 3.12 + all dependencies
  hf-cache\            <- created on first run; whisper model weights live here
```

### First run, offline use, and removal

The first scan downloads the Whisper model and caches it in the package's `hf-cache` folder (~460 MB for `small`, ~1.5 GB for `medium`). After that, everything works with no internet. Because the cache lives inside the package, deleting the unzipped folder removes RipFinder completely — model included.

### GPU

On machines with an NVIDIA GPU the scan uses CUDA automatically and falls back to CPU when there's no GPU or the GPU stack can't initialize (it forces a test encode at startup to find out — a broken GPU stack no longer crashes the scan). Force either with `--device cpu` or `--device cuda` if needed. Note: ctranslate2's Windows wheel doesn't ship cuBLAS, so the package includes `nvidia-cublas-cu12`; without it the GPU stack can't load and every scan silently falls back to CPU.

### Updating

There's no in-place updater: re-run `build_portable.ps1` with a new `-Version` and replace the unzipped folder.

Prefer a normal install instead? `pip install -r requirements.txt` into any Python 3.10+ and run `python make_report.py "folder"` as usual. (`find_djtags.bat` only auto-finds the bundled package python, `%LOCALAPPDATA%\RipFinder\venv`, or the legacy `E:\tools\whisper-venv` — for any other install, call `python` directly.)

## One-pass HTML report (recommended)

`make_report.py` runs both analyses — Whisper speech transcription and DJ-mix rip detection — on every MP3 in a folder and writes a single self-contained report **into the scanned folder**:

    RipFinder-YYYY-DD-MM.html   (overwritten each run; no prompts)

The report:

- follows your system dark/light theme
- lists every track with a player: play/pause, −10s / +10s, click-to-seek bar
- **speech timestamps are clickable** — clicking one seeks that spot in the track and plays it
- rows expand to show the mix-check evidence (measured ratios and weights) plus the transcript
- default order: files with speech first, then mix-check severity; click the **Mix check** or **Speech** column headers to sort either way (click again to reverse)

```powershell
python make_report.py "E:/DLMusic/1Go Through"
python make_report.py "E:/DLMusic/1Go Through" --model medium --window 8
```

If a track's MP3 isn't sitting next to the report (e.g., you moved the HTML), the player falls back to a short demo tone so the controls stay usable.

## Standalone: speech transcription

`find_tags.py` transcribes every `.mp3` in **one folder** (top level only, not subfolders) using [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and writes two review files:

| File | Contents |
|------|----------|
| `FoundVocals.txt` | Only files where speech was found — timestamps (`m:ss`) + words |
| `fullreview.txt` | Every file processed, including ones with no speech |

Both files are written to the folder you run from. `--edges-only` keeps only speech in the first/last 30 seconds of each file — useful for spotting DJ intro/outro tags. (The HTML report supersedes these for combined review; the txt outputs remain for quick grepping.)

## DJ-mix rip detection

`find_mixes.py` tells you whether a track looks ripped out of a DJ mix instead of being a clean copy of the original song. A rip of the original ends cleanly: energy fades out, and nothing else is playing. A track lifted from a mix bleeds into the next song: the next track's events are audible at the boundary.

It checks the first and last `--window` seconds (default 5) of each file for five signals:

| Signal | Why it works |
|--------|--------------|
| **onset burst** (≥1.8× average event density) | Two tracks playing at once = more onsets than usual. Drum breaks don't trigger this — percussion keeps the same density. |
| **tempo shift** (≥4% vs global tempo) | A non-beat-matched blend changes tempo near the edge. Measured with the onset envelope and a beat-grid fit, folded into a BPM range (default 78-155, like rekordbox), and skipped on quiet fade-out tails — octave errors and silence can't fake a shift. |
| **harmonic shift** (edge chroma similarity <0.75 vs track body) | A blend into a different key changes the chord content at the edge. Not every blend shifts key (beat-matched harmonic mixes keep the same pitch classes), but when one does it's strong evidence. Threshold calibrated: same-track edges measure 0.95–1.0. |
| **energy ramp** | The next (or previous) track fading over this one's tail. |
| **full energy at the end** (≥80% of average, no fade-out) | Weak signal on its own — could be a drum break *or* a blend. |

Verdicts are rule-based (no flat score):

| Verdict | Rule |
|---------|------|
| `from-mix` (high) | Onset burst or tempo shift at either edge — alone is strong proof |
| `from-mix` (medium) | Energy ramp or harmonic shift at an edge |
| `standalone` (high) | No evidence at all: clean fade at both edges |
| `uncertain` | Only weak signals (e.g. full energy at the end) — review by ear |

Standalone runs write `MixCheck.txt` with the exact evidence (measured ratios, tempos, slopes) behind every verdict, plus a summary count:

```powershell
python find_mixes.py "E:/DLMusic/1Go Through"
python find_mixes.py "E:/DLMusic/1Go Through" --window 3
```

Requires `librosa` (bundled in the portable package; for a manual install):

```powershell
pip install -r requirements.txt
```

## Requirements

**Portable package (recommended):** none — Python, dependencies, and the scripts are all bundled. See above.

**Manual install:** Python 3.10+ with the pinned dependencies:

```powershell
pip install -r requirements.txt
```

No system ffmpeg needed: faster-whisper decodes audio through PyAV, whose wheels bundle FFmpeg (the portable package ships FFmpeg 9.1).

## Usage

### Easy mode (Windows)

Double-click `find_djtags.bat`. It:

1. Finds a Python (bundled package python, `%LOCALAPPDATA%\RipFinder\venv`, or the legacy `E:\tools\whisper-venv`) and `make_report.py`
2. Asks for the folder to scan (re-asks if it doesn't exist)
3. Asks for the Whisper model (Enter = `small`)
4. Runs the one-pass scan (speech + mix check) and writes `RipFinder-YYYY-DD-MM.html` into the scanned folder
5. Opens the report in your default browser

### Command line

```powershell
python make_report.py "E:/DLMusic/1Go Through"
python find_tags.py "E:/DLMusic/1Go Through" --edges-only
python find_mixes.py "E:/DLMusic/1Go Through" --window 3
```

### Options

| Option | Default | Meaning |
|--------|---------|---------|
| `folder` | — | Folder containing MP3s (top level only) |
| `--model` | `small` | Whisper model size: `tiny` / `base` / `small` / `medium` |
| `--edges-only` | off | Keep only speech in the first/last 30 s of each file (find_tags.py) |
| `--window` | `5` | Mix-check edge window in seconds (make_report.py / find_mixes.py) |
| `--device` | `auto` | `auto` uses the GPU when the machine has one (int8 on CPU, float16 on GPU); `cpu` / `cuda` to force |
| `--bpm-range` | `78-155` | BPM range for octave folding in the mix check, e.g. `90-160` (make_report.py / find_mixes.py) |

## Notes

- Transcription settings: VAD filtering on (threshold 0.3, min speech 100 ms), beam size 1, no context carry-over between segments — tuned for speed.
- Larger models are more accurate but slower; `medium` is a good tradeoff for noisy or accented speech.
- Files that fail to transcribe or analyze are still listed in the report (with a failure note) and the run continues.