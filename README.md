# RipFinder

Find spoken words (DJ talk, voice tags, intro/outro chatter) in a folder of MP3 files using OpenAI Whisper, and get a review list you can read in Notepad.

## What it does

`find_tags.py` transcribes every `.mp3` in **one folder** (top level only, not subfolders) using [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and writes two review files:

| File | Contents |
|------|----------|
| `FoundVocals.txt` | Only files where speech was found — timestamps (`m:ss`) + words |
| `fullreview.txt` | Every file processed, including ones with no speech |

Both files are written to the folder you run from. `--edges-only` keeps only speech in the first/last 30 seconds of each file — useful for spotting DJ intro/outro tags.

## Requirements

- Python with `faster-whisper` installed (the batch file expects a venv at `E:\tools\whisper-venv`)
- ffmpeg on PATH (required by faster-whisper)

```powershell
python -m venv E:\tools\whisper-venv
E:\tools\whisper-venv\Scripts\pip install faster-whisper
```

## Usage

### Easy mode (Windows)

Double-click `find_djtags.bat`. It:

1. Checks the venv Python and `find_tags.py` exist
2. Asks for the folder to scan (re-asks if it doesn't exist)
3. Asks for the Whisper model (Enter = `small`)
4. Runs the transcription, then opens `FoundVocals.txt` and `fullreview.txt` in Notepad

### Command line

```powershell
python find_tags.py "E:/DLMusic/1Go Through"
python find_tags.py "E:/DLMusic/1Go Through" --edges-only
python find_tags.py "E:/DLMusic/1Go Through" --model medium
python find_tags.py "E:/DLMusic/1Go Through" --device cuda
```

### Options

| Option | Default | Meaning |
|--------|---------|---------|
| `folder` | — | Folder containing MP3s (top level only) |
| `--model` | `small` | Whisper model size: `tiny` / `base` / `small` / `medium` |
| `--edges-only` | off | Keep only speech in the first/last 30 s of each file |
| `--device` | `cpu` | `cpu` (int8) or `cuda` (float16) |

## Notes

- Transcription settings: VAD filtering on (threshold 0.3, min speech 100 ms), beam size 1, no context carry-over between segments — tuned for speed.
- Larger models are more accurate but slower; `medium` is a good tradeoff for noisy or accented speech.
- Files that fail to transcribe are logged in `fullreview.txt` as `(failed to process)` and the run continues.