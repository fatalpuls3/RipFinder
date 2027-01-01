"""
make_report.py - one-pass scan that produces a single HTML report.

Runs Whisper transcription (speech + timestamps) and the DJ-mix analysis on
every MP3 in a folder, then writes ONE self-contained report file into the
scanned folder itself:

    RipFinder-YYYY-DD-MM.html   (overwritten if it already exists)

The report: follows your system dark/light theme, every track has a player
(play / -10s / +10s / seek bar), speech timestamps are clickable to auto-seek
that part of the track, rows expand for mix-check evidence and transcript,
the summary chips filter the list, Expand all / Collapse all open or close
every row, only one track plays at a time (collapsing a row stops it), and
the list sorts by Speech or Mix-check severity.

Usage:
    python make_report.py "E:/DLMusic/1Go Through"
    python make_report.py "E:/DLMusic/1Go Through" --model medium --window 8
    python make_report.py "E:/DLMusic/1Go Through" --bpm-range 90-160
"""
import argparse
import json
import numpy as np
import shutil
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from find_tags import transcribe  # importing this first puts the nvidia CUDA
                                  # DLL dirs on PATH before ctranslate2 loads
from faster_whisper import WhisperModel
from find_mixes import analyze


def mmss(sec):
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RipFinder Report</title>
<style>
  :root {
    --bg:#f6f7f9; --card:#ffffff; --ink:#1f2430; --muted:#4b5563;
    --red:#d92d20; --red-bg:#fef3f2; --amber:#92400e; --amber-bg:#fff7ed;
    --green:#0a7d3b; --green-bg:#ecfdf3; --line:#d7dbe0; --accent:#1d4ed8;
    --accent-bg:#eff6ff; --th-bg:#f3f4f6; --soft-bg:#f8fafc;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg:#101418; --card:#171c22; --ink:#e7eaf0; --muted:#9ba6b3;
      --red:#f87171; --red-bg:#3a1718; --amber:#fbbf24; --amber-bg:#3a2a0e;
      --green:#4ade80; --green-bg:#10331d; --line:#2a323d; --accent:#60a5fa;
      --accent-bg:#152a47; --th-bg:#1f2630; --soft-bg:#131820;
    }
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
         font-family:"Segoe UI", system-ui, -apple-system, sans-serif; }
  .wrap { max-width:1040px; margin:0 auto; padding:28px 20px 60px; }
  header h1 { font-size:22px; margin:0 0 4px; }
  header .path { color:var(--muted); font-size:14px; margin:0 0 14px; }
  .chips { display:flex; gap:10px; flex-wrap:wrap; margin-bottom:22px; }
  .chip { background:var(--card); border:1px solid var(--line); border-radius:999px;
          padding:6px 14px; font-size:13px; font-weight:600; cursor:pointer; font-family:inherit;
          color:var(--ink); }
  .chip:hover { border-color:var(--accent); }
  .chip.active { background:var(--accent-bg); border-color:var(--accent); }
  .chip b { font-weight:800; }
  .chip.red b{color:var(--red);} .chip.amber b{color:var(--amber);}
  .chip.green b{color:var(--green);} .chip.blue b{color:var(--accent);}

  table.list { width:100%; border-collapse:collapse; background:var(--card);
               border:1px solid var(--line); border-radius:10px; overflow:hidden;
               font-size:14px; }
  table.list th, table.list td { padding:9px 12px; border-bottom:1px solid var(--line); text-align:left; }
  table.list th { background:var(--th-bg); font-size:12px; text-transform:uppercase;
                  letter-spacing:.4px; color:var(--muted); white-space:nowrap; }
  table.list th.sortable { cursor:pointer; }
  table.list th.sortable:hover { color:var(--accent); }
  table.list tr.main:hover td { background:var(--soft-bg); cursor:pointer; }
  .fname { font-weight:600; }
  .badge { display:inline-block; padding:3px 10px; border-radius:999px; font-size:12px; font-weight:700; white-space:nowrap; }
  .badge.mix{background:var(--red-bg);color:var(--red);}
  .badge.unc{background:var(--amber-bg);color:var(--amber);}
  .badge.clean{background:var(--green-bg);color:var(--green);}
  .badge.speech{background:var(--accent-bg);color:var(--accent);}
  .badge.none{background:var(--th-bg);color:var(--muted);}
  .iconbtn { background:none; border:none; cursor:pointer; color:var(--accent);
             font-size:14px; font-weight:700; padding:4px 8px; }
  .exp { color:var(--muted); }

  .detail td { background:var(--soft-bg); padding:12px 16px; }
  .detail .meta { color:var(--muted); font-size:13px; margin:0 0 8px; }
  .detail ul { margin:0 0 8px; padding-left:18px; font-size:13.5px; }
  .detail li { margin-bottom:5px; }
  .detail .w { color:var(--muted); font-size:12px; }
  .speech { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:10px 14px; }
  .speech .row { display:flex; gap:12px; font-size:13.5px; padding:3px 0; }
  .speech .t { font-family:Consolas, monospace; color:var(--accent); font-weight:600;
               min-width:44px; cursor:pointer; }
  .speech .t:hover { text-decoration:underline; }
  .nospeech { color:var(--muted); font-size:13.5px; font-style:italic; }

  .player { display:flex; align-items:center; gap:8px; flex-wrap:wrap;
            background:var(--card); border:1px solid var(--line); border-radius:8px;
            padding:8px 12px; margin-bottom:10px; }
  .player button { background:var(--soft-bg); border:1px solid var(--line); color:var(--ink);
                   border-radius:8px; padding:6px 12px; font-size:13px; font-weight:700; cursor:pointer; }
  .player button:hover { border-color:var(--accent); color:var(--accent); }
  .player .bar { flex:1; min-width:140px; height:8px; background:var(--th-bg);
                 border-radius:999px; cursor:pointer; }
  .player .fill { height:100%; width:0; background:var(--accent); border-radius:999px; }
  .player .time { font-family:Consolas, monospace; font-size:12.5px; color:var(--muted); white-space:nowrap; }
  .player.demo .time::after { content:" (demo tone)"; }
  footer { color:var(--muted); font-size:12.5px; margin-top:30px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>RipFinder Report</h1>
    <p class="path" id="pathline"></p>
    <div class="chips" id="chips"></div>
    <div class="chips" id="tools">
      <button class="chip" id="expandAll">Expand all</button>
      <button class="chip" id="collapseAll">Collapse all</button>
    </div>
  </header>

  <table class="list" id="list">
    <thead>
      <tr>
        <th></th><th>File</th>
        <th class="sortable" id="sort-mix">Mix check <span id="mixarrow"></span></th>
        <th class="sortable" id="sort-speech">Speech <span id="speecharrow"></span></th>
        <th>Tempo</th><th>Length</th><th></th>
      </tr>
    </thead>
    <tbody id="tbody"></tbody>
  </table>

  <footer>Click a row to expand its details. Click the <b>Mix check</b> or <b>Speech</b>
  headers to sort (click again to reverse). Click a summary chip to show only those tracks
  (click it again to clear). <b>Expand all</b> / <b>Collapse all</b> open or close every row;
  collapsing a row stops its playback, and only one track plays at a time. Click a speech
  timestamp to seek that spot in the track. Players load the MP3 sitting next to this report;
  a demo tone plays if a file isn't found. Colors follow your system dark/light setting.</footer>
</div>

<script>
const META = __META__;
const FILES = __DATA__;

const fmt = s => { s=Math.max(0,Math.floor(s)); return Math.floor(s/60)+":"+String(s%60).padStart(2,"0"); };
const SEV = {"from-mix high":0, "from-mix medium":1, "uncertain":2, "standalone high":3, "standalone":3};
FILES.forEach(f => f.sev = SEV[f.verdict + (f.conf ? " " + f.conf : "")] ?? 4);

document.getElementById("pathline").textContent =
  "Scanned: " + META.folder + "  ·  " + FILES.length + " MP3 files  ·  generated " + META.date;

const counts = {mix:0, unc:0, clean:0, speech:0};
FILES.forEach(f => {
  if (f.verdict === "from-mix") counts.mix++;
  else if (f.verdict === "uncertain") counts.unc++;
  else if (f.verdict === "standalone") counts.clean++;
  if (f.speech) counts.speech++;
});
// chips double as filters: click one to show only those tracks, click again to clear
const FILTERS = {
  mix:    f => f.verdict === "from-mix",
  unc:    f => f.verdict === "uncertain",
  clean:  f => f.verdict === "standalone",
  speech: f => !!f.speech,
};
let filter = null;
const chipDefs = [["red","mix","from DJ mix",counts.mix],
                  ["amber","unc","uncertain",counts.unc],
                  ["green","clean","standalone",counts.clean],
                  ["blue","speech","with speech found",counts.speech]];
const chipsEl = document.getElementById("chips");
chipDefs.forEach(([cls,key,label,n]) => {
  const c = document.createElement("button");
  c.className = "chip " + cls;
  c.innerHTML = `<b>${n}</b> ${label}`;
  c.addEventListener("click", () => {
    filter = (filter === key) ? null : key;
    chipsEl.querySelectorAll(".chip").forEach((el,i) =>
      el.classList.toggle("active", filter === chipDefs[i][1]));
    render();
  });
  chipsEl.appendChild(c);
});

function demoUrl(name){
  const sr=22050, secs=12, n=sr*secs;
  let h=0; for(const c of name) h=(h*31+c.charCodeAt(0))>>>0;
  const freq=180+(h%300);
  const bytes=new Uint8Array(44+n*2), dv=new DataView(bytes.buffer);
  const wr=(o,s)=>{for(let i=0;i<s.length;i++)bytes[o+i]=s.charCodeAt(i);};
  wr(0,"RIFF"); dv.setUint32(4,36+n*2,true); wr(8,"WAVE"); wr(12,"fmt ");
  dv.setUint32(16,16,true); dv.setUint16(20,1,true); dv.setUint16(22,1,true);
  dv.setUint32(24,sr,true); dv.setUint32(28,sr*2,true); dv.setUint16(32,2,true); dv.setUint16(34,16,true);
  wr(36,"data"); dv.setUint32(40,n*2,true);
  for(let i=0;i<n;i++){
    const fade=Math.min(1,i/(sr*0.4),(n-i)/(sr*0.4));
    const v=Math.sin(2*Math.PI*freq*i/sr)*fade*0.5;
    dv.setInt16(44+i*2,Math.round(v*32767),true);
  }
  return URL.createObjectURL(new Blob([bytes],{type:"audio/wav"}));
}

const players = {};   // name -> Audio
const rowbtns = {};   // name -> the ▶ button in that track's row
const openState = {};

function stopOthers(name){
  for (const k in players) if (k !== name && !players[k].paused) players[k].pause();
}

function badgeFor(f){
  const cls = f.verdict==="from-mix" ? "mix" : f.verdict==="uncertain" ? "unc"
            : f.verdict==="standalone" ? "clean" : "none";
  const txt = f.verdict + (f.conf ? " · " + f.conf : "");
  return `<span class="badge ${cls}">${txt}</span>`;
}

function detailHtml(f){
  let h = `<div class="player" data-f="${f.name}">
    <button class="pp">▶</button><button class="back">−10s</button><button class="fwd">+10s</button>
    <div class="bar"><div class="fill"></div></div><span class="time">0:00 / —:—</span></div>`;
  h += `<div class="meta">${f.tempo.toFixed(1)} bpm · ${fmt(f.dur)}${f.ev.length ? "" : (f.verdict==="standalone" ? " · clean fade at both edges — no bleed detected" : "")}</div>`;
  if (f.ev.length){
    h += "<ul>" + f.ev.map(([t,w])=>`<li>${t} <span class="w">(+${w})</span></li>`).join("") + "</ul>";
  }
  if (f.speech){
    h += '<div class="speech">' + f.speech.map(([sec,x])=>
      `<div class="row"><span class="t" data-sec="${sec}">${fmt(sec)}</span><span>${x}</span></div>`).join("") + "</div>";
  } else {
    h += '<div class="nospeech">No speech found in this file.</div>';
  }
  return h;
}

function wirePlayer(div, name){
  const audio = new Audio(); audio.src = name;
  const pp=div.querySelector(".pp"), bar=div.querySelector(".bar"),
        fill=div.querySelector(".fill"), time=div.querySelector(".time");
  audio.addEventListener("error",()=>{ audio.src=demoUrl(name); div.classList.add("demo"); });
  audio.addEventListener("loadedmetadata",()=>{ time.textContent="0:00 / "+fmt(audio.duration); });
  audio.addEventListener("timeupdate",()=>{
    fill.style.width=(100*audio.currentTime/audio.duration)+"%";
    time.textContent=fmt(audio.currentTime)+" / "+fmt(audio.duration);
  });
  pp.addEventListener("click",()=>{ audio.paused?audio.play():audio.pause(); });
  audio.addEventListener("play",()=>{ pp.textContent="❚❚"; const rb=rowbtns[name]; if(rb) rb.textContent="❚❚"; stopOthers(name); });
  audio.addEventListener("pause",()=>{ pp.textContent="▶"; const rb=rowbtns[name]; if(rb) rb.textContent="▶"; });
  div.querySelector(".back").addEventListener("click",()=>{ audio.currentTime=Math.max(0,audio.currentTime-10); });
  div.querySelector(".fwd").addEventListener("click",()=>{ audio.currentTime=Math.min(audio.duration||0,audio.currentTime+10); });
  bar.addEventListener("click",e=>{ const r=bar.getBoundingClientRect();
    audio.currentTime=((e.clientX-r.left)/r.width)*audio.duration; });
  players[name]=audio;
}

let sortKey=null, sortDir=1;

function render(){
  // rebuilding replaces every Audio object - stop playback first so old
  // players can't keep going in the background
  Object.values(players).forEach(a=>{ if(!a.paused) a.pause(); });
  let rows = [...FILES];
  if (filter) rows = rows.filter(FILTERS[filter]);
  rows = sortKey==="speech" ? rows.sort((a,b)=>((a.speech?0:1)-(b.speech?0:1))*sortDir || a.sev-b.sev || a.name.localeCompare(b.name))
       : sortKey==="mix"    ? rows.sort((a,b)=>(a.sev-b.sev)*sortDir || a.name.localeCompare(b.name))
       : rows.sort((a,b)=>((a.speech?0:1)-(b.speech?0:1)) || a.sev-b.sev || a.name.localeCompare(b.name));
  const tbody=document.getElementById("tbody");
  tbody.innerHTML="";
  rows.forEach(f=>{
    const tr=document.createElement("tr"); tr.className="main";
    tr.innerHTML=`<td><button class="iconbtn rowbtn" data-f="${f.name}">▶</button></td>
      <td class="fname">${f.name}</td>
      <td>${badgeFor(f)}</td>
      <td>${f.speech?'<span class="badge speech">speech</span>':'<span class="badge none">none</span>'}</td>
      <td>${f.tempo.toFixed(1)} bpm</td>
      <td>${fmt(f.dur)}</td>
      <td><button class="iconbtn exp">▾</button></td>`;
    const dt=document.createElement("tr"); dt.className="detail"; dt.style.display=openState[f.name]?"":"none";
    dt.dataset.file=f.name;
    dt.innerHTML=`<td colspan="7">${detailHtml(f)}</td>`;
    tbody.appendChild(tr); tbody.appendChild(dt);
    wirePlayer(dt.querySelector(".player"), f.name);
    const rb=tr.querySelector(".rowbtn"); rowbtns[f.name]=rb;
    // row play button: toggle playback; the audio's own events keep both
    // icons (row + detail player) in sync
    rb.addEventListener("click",()=>{ const a=players[f.name]; if(!a) return;
      a.paused?a.play():a.pause(); });
    tr.addEventListener("click",e=>{
      if(e.target.classList.contains("rowbtn")) return;  // play/pause handled separately
      openState[f.name]=!openState[f.name];
      dt.style.display=openState[f.name]?"":"none";
      tr.querySelector(".exp").textContent=openState[f.name]?"▴":"▾";
      if(!openState[f.name]){ const a=players[f.name]; if(a && !a.paused) a.pause(); }  // collapse stops playback
    });
  });
  // clickable speech timestamps -> seek that spot in the track
  tbody.querySelectorAll(".speech .t[data-sec]").forEach(t=>{
    t.addEventListener("click",()=>{
      const name=t.closest("tr.detail").dataset.file;
      const a=players[name]; if(!a) return;
      a.currentTime=Number(t.dataset.sec);
      a.play();
    });
  });
  document.getElementById("mixarrow").textContent = sortKey==="mix" ? (sortDir>0?"▼":"▲") : "";
  document.getElementById("speecharrow").textContent = sortKey==="speech" ? (sortDir>0?"▼":"▲") : "";
}

document.getElementById("sort-mix").addEventListener("click",()=>{
  if(sortKey==="mix") sortDir*=-1; else {sortKey="mix"; sortDir=1;} render();
});
document.getElementById("sort-speech").addEventListener("click",()=>{
  if(sortKey==="speech") sortDir*=-1; else {sortKey="speech"; sortDir=1;} render();
});
document.getElementById("expandAll").addEventListener("click",()=>{
  FILES.forEach(f=>openState[f.name]=true); render();
});
document.getElementById("collapseAll").addEventListener("click",()=>{
  FILES.forEach(f=>openState[f.name]=false); render();  // render() also stops playback
});
render();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--model", default="small", help="tiny/base/small/medium")
    ap.add_argument("--window", type=float, default=5.0, help="mix-check edge window seconds")
    ap.add_argument("--device", default="auto",
                    help="auto (default: GPU when the machine has one), cpu or cuda")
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

    folder = Path(args.folder)
    files = sorted(folder.glob("*.mp3"))  # top level only
    print(f"Found {len(files)} mp3 files in {folder}")

    device = args.device
    if device == "auto":
        # use the GPU when the machine has one, CPU otherwise
        device = "cuda" if shutil.which("nvidia-smi") else "cpu"

    def make_model(dev):
        return WhisperModel(args.model, device=dev,
                            compute_type="int8" if dev == "cpu" else "float16")

    model = make_model(device)
    if device == "cuda":
        # nvidia-smi alone doesn't prove the GPU stack works: cuBLAS/cuDNN can
        # be missing or unloadable, and that only fails on the first real
        # encode - not on model creation. Force a tiny encode to find out.
        try:
            model.transcribe(np.zeros(16000, dtype=np.float32),
                             vad_filter=False, beam_size=1)
        except Exception as e:
            print(f"GPU test failed ({type(e).__name__}: {str(e)[:90]}) - falling back to CPU")
            device = "cpu"
            model = make_model(device)

    rows = []
    for i, f in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {f.name}")

        speech = None
        try:
            segs, dur = transcribe(model, f)
            speech = [[int(s[0]), s[2]] for s in segs] or None
        except Exception:
            import traceback; traceback.print_exc()
            print("    (transcription failed - report will show no speech)")

        try:
            verdict, conf, info = analyze(f, args.window, (lo, hi))
        except Exception:
            import traceback; traceback.print_exc()
            verdict, conf, info = "failed", "", {}

        rows.append({
            "name": f.name,
            "verdict": verdict,
            "conf": conf,
            "tempo": info.get("tempo", 0.0),
            "dur": info.get("duration", 0.0),
            "speech": speech,
            "ev": [list(e) for e in info.get("evidence", [])],
        })

    meta = {"folder": str(folder), "date": date.today().isoformat()}
    out = folder / f"RipFinder-{date.today().strftime('%Y-%d-%m')}.html"
    out.write_text(
        TEMPLATE.replace("__META__", json.dumps(meta))
               .replace("__DATA__", json.dumps(rows)),
        encoding="utf-8",
    )
    print(f"\nDone. Report: {out}")


if __name__ == "__main__":
    main()