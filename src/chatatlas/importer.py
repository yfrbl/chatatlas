import json
import subprocess
import sys
import tempfile
import time
from html import escape
from pathlib import Path

from .archive import convert, load

PICK_FOLDER = """
try
    activate
    set exportFolder to choose folder with prompt "Entpackten ChatGPT-Export auswählen"
    return POSIX path of exportFolder
on error number -128
    return ""
end try
"""


def choose_folder():
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", PICK_FOLDER],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError(
            "Der macOS-Dialog konnte nicht geöffnet werden. Alternativ den Ordner hier ablegen."
        )
    selected = result.stdout.removesuffix("\n")
    return Path(selected).resolve(strict=True) if selected else None


class Progress:
    def __init__(self):
        self.state = {}
        self.started = time.monotonic()

    def report(self, phase, done, total, **counts):
        if self.state.get("phase") != phase:
            self.started = time.monotonic()
        self.state = {
            **self.state,
            **counts,
            "phase": phase,
            "done": done,
            "total": total,
            "started": self.started,
        }

    def snapshot(self):
        state = self.state.copy()
        if state:
            state["seconds"] = time.monotonic() - state.pop("started")
        return state


def receive(root, headers, stream, report):
    length = int(headers.get("Content-Length", "-1"))
    size = int(headers.get("X-Manifest-Length", 0))
    if size:
        if not 0 < size <= min(length, 64 * 1024 * 1024):
            raise ValueError("Ungültige Größe der Dateiliste.")
        items = json.loads(stream.read(size))
    else:
        items = [["", n] for n in json.loads(headers.get("X-Export-Sizes", "[]"))]
    if (
        not items
        or not isinstance(items, list)
        or any(
            not isinstance(row, list)
            or len(row) != 2
            or not isinstance(row[0], str)
            or type(row[1]) is not int
            or row[1] < 0
            for row in items
        )
        or sum(row[1] for row in items) + size != length
    ):
        raise ValueError("Unvollständige Dateiliste.")
    paths = []
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        folder = base / "folder"
        for index, (name, remaining) in enumerate(items):
            if name:
                if (
                    any(part in ("", ".", "..") for part in name.split("/"))
                    or chr(92) in name
                    or chr(0) in name
                ):
                    raise ValueError("Ungültiger relativer Dateipfad.")
                dest = folder / name
            else:
                dest = base / str(index) / "export"
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as file:
                while remaining:
                    data = stream.read(min(remaining, 1024 * 1024))
                    if not data:
                        raise ValueError("Übertragung abgebrochen.")
                    file.write(data)
                    remaining -= len(data)
            if name:
                continue
            with dest.open("rb") as f:
                head = f.read(128).removeprefix(b"\xef\xbb\xbf").lstrip()
            if head.startswith(b"PK"):
                path = dest.with_name("export.zip")
            elif head.startswith((b"[", b"{")):
                path = dest.with_name("conversations.json")
            else:
                raise ValueError(
                    "Bitte einen ZIP-Export oder conversations.json wählen."
                )
            dest.rename(path)
            paths.append(path)
        if folder.exists():
            paths.append(folder)
        report("Export prüfen", 0, 0)
        convert(root, paths, False, report)
        report("Import abschließen", 0, 0)
    return load(root)


def screen(root, count):
    return (
        TEMPLATE.replace("@NATIVE@", "yes" if sys.platform == "darwin" else "no")
        .replace("@ROOT@", escape(str(root)))
        .replace(
            "@BACK@", '<a href="./">← Archiv öffnen</a>' if count else "Lokales Archiv"
        )
    )


TEMPLATE = r"""<!doctype html>
<html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Backup importieren · ChatAtlas</title>
<style>
*{box-sizing:border-box}
body{margin:0;color:#16382f;background:#f6f7f3;font:16px/1.5 system-ui}
header{display:flex;justify-content:space-between;align-items:center;padding:20px 5%;border-bottom:1px solid #dfe5df;font-size:14px}
b{font-size:18px} a{color:#08634b} main{max-width:680px;margin:9vh auto;padding:0 22px}
h1{font-size:clamp(30px,5vw,40px);letter-spacing:-.04em;margin:0}
p,small,header span{color:#54675f}p{margin:8px 0 26px}
section{padding:42px 18px;text-align:center;border:2px dashed #9cb9ae;border-radius:20px;background:white}
section.over{background:#e2f6ec;border-color:#067352}
svg{display:block;margin:auto;background:#e4f3ec;color:#057753;padding:13px;border-radius:16px}
strong{display:block;font-size:19px;margin:16px 0 4px;white-space:pre-line;overflow-wrap:anywhere}
button,a.action{display:inline-block;background:#09664e;color:white;font:600 15px system-ui;padding:13px 22px;border:none;border-radius:11px;cursor:pointer;margin-top:22px;text-decoration:none}
button:disabled{opacity:.55;cursor:wait}button.secondary{color:#09664e;background:#edf5f1}
[hidden]{display:none!important}progress{width:80%;accent-color:#09664e;display:block;margin:18px auto 0}
footer{padding-top:22px;overflow-wrap:anywhere}#error{color:#a52a21;overflow-wrap:anywhere}
</style>
<header><b>◈ &nbsp; Chatarchiv</b><span>@BACK@</span></header>
<main><strong>ChatAtlas</strong><h1>ChatGPT-Backup importieren</h1>
<p>Für entpackte Exporte „Ordner auswählen“ verwenden. Bei mehrteiligen ZIP-Exporten alle Teile gemeinsam auswählen.</p>
<section id="drop">
<svg width="60" height="60" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V3m-5 5 5-5 5 5M3 15v4a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4"/></svg>
<div aria-live="polite"><strong id="titleText">Backup hier ablegen</strong>
<small id="detail">Entpackter Ordner, ZIP-Dateien oder conversations.json</small></div>
<progress hidden aria-label="Übertragung"></progress>
<small id="timing"></small><div><small id="sync"></small></div>
<div id="error" role="alert"></div>
<input type="file" accept=".zip,.json" multiple hidden>
<input id="directory" type="file" webkitdirectory multiple hidden>
<button id="folder" data-native="@NATIVE@">Ordner auswählen</button>
<button id="pick" class="secondary">Dateien auswählen</button>
<button id="start" hidden>Import starten</button>
<div id="diff"></div><a class="action" href="./" hidden>Archiv öffnen →</a>
</section>
<footer><small>Speicherort<br>@ROOT@</small></footer></main>
<script src="import.js"></script></html>"""

SCRIPT = r"""
const $ = s => document.querySelector(s);
const drop = $('#drop'), input = $('input'), pick = $('#pick'), start = $('#start');
const title = $('#titleText'), detail = $('#detail'), bar = $('progress'), error = $('#error');
const folder = $('#folder'), directory = $('#directory'), timing = $('#timing');
let items = [], busy = false, native = null;
if (folder.dataset.native==='yes') detail.textContent='„Ordner auswählen“ liest direkt vom Mac. Drag & Drop nutzt den Browser.';
function showFolder() {
  title.textContent=native.name;
  detail.textContent='Direkt vom Mac · Keine Übertragung über den Browser';
  start.hidden=false;
}
function disable(value) {
  busy = pick.disabled = folder.disabled = start.disabled = value;
}
function select(rows) {
  native=null;
  items = rows.filter(({path})=>!path || !/(^|\/)(\.DS_Store|__MACOSX)(\/|$)/.test(path));
  error.textContent = timing.textContent = '';
  const dirs = [...new Set(items.filter(r=>r.path).map(r=>r.path.split('/')[0]))];
  const names = items.filter(r=>!r.path).map(r=>r.file.name);
  title.textContent = [...dirs,...names].join('\n') || 'Keine Dateien gefunden';
  const mb = items.reduce((sum,r)=>sum+r.file.size,0)/1048576;
  detail.textContent = items.length+' Dateien · '+mb.toLocaleString('de',{maximumFractionDigits:2})+' MB';
  start.hidden = !items.length;
  if (items.some(r=>!r.path && (!r.file.size || !/\.(zip|json)$/i.test(r.file.name)))) {
    error.textContent = 'Bitte ZIP, JSON oder einen ganzen Exportordner auswählen.';
    start.hidden = true;
  }
}
function choose(input) {
  if (input.files.length) select(Array.from(input.files,file=>({file,path:file.webkitRelativePath || ''})));
  input.value='';
}
pick.onclick = () => input.click();
folder.onclick = async () => {
  if (folder.dataset.native!=='yes') return directory.click();
  disable(true);
  error.textContent='';
  timing.textContent='Ordner im macOS-Dialog auswählen …';
  try {
    const response=await fetch('choose-folder',{method:'POST',headers:{'X-Choose-Folder':'1'}});
    if (response.status===409) throw new Error('Archiv ist gerade belegt.');
    const data=await response.json();
    if (!response.ok) throw new Error(data.error);
    if (data.token) {
      items=[];
      native=data;
      showFolder();
    }
  } catch (e) { error.textContent=e.message; }
  finally { disable(false); timing.textContent=''; }
};
input.onchange = () => choose(input);
directory.onchange = () => choose(directory);
async function walk(entry,rows,nested=false) {
  if (entry.isFile) {
    const file=await new Promise((ok,fail)=>entry.file(ok,fail));
    rows.push({file,path:nested ? entry.fullPath.slice(1) : ''});
    if (rows.length%100===0) detail.textContent=rows.length+' Dateien gefunden';
    return;
  }
  const reader=entry.createReader();
  while (true) {
    const batch=await new Promise((ok,fail)=>reader.readEntries(ok,fail));
    if (!batch.length) break;
    for (const child of batch) await walk(child,rows,true);
  }
}
window.ondragover = e => { e.preventDefault(); if (!busy) drop.classList.add('over'); };
window.ondragleave = e => { if (!e.relatedTarget) drop.classList.remove('over'); };
window.ondrop = async e => {
  e.preventDefault(); drop.classList.remove('over');
  if (busy) return;
  const entries = Array.from(e.dataTransfer.items,i=>i.webkitGetAsEntry?.());
  if (!entries.some(t=>t?.isDirectory)) {
    select(Array.from(e.dataTransfer.files,file=>({file,path:''})));
    return;
  }
  disable(true);
  title.textContent='Ordner durchsuchen …';
  detail.textContent=error.textContent='';
  try {
    const rows=[];
    for (const entry of entries) if(entry) await walk(entry,rows);
    select(rows);
  } catch {
    select([]);
    error.textContent='Ordner konnte nicht gelesen werden. Bitte „Ordner auswählen“ verwenden.';
  } finally { disable(false); }
};
function duration(seconds) {
  const s=Math.ceil(seconds);
  return s<60 ? s+' Sek.' : Math.floor(s/60)+' Min. '+s%60+' Sek.';
}
function meter(done,total,seconds) {
  if (total) bar.value=done/total;
  else bar.removeAttribute('value');
  const percent=total ? Math.floor(100*done/total)+' % · ' : '';
  const eta=done && done<total && seconds>=1
    ? 'Noch ca. '+duration(seconds*(total-done)/done)+' in diesem Schritt'
    : 'Bisher '+duration(seconds)+' in diesem Schritt';
  timing.textContent=percent+eta;
}
start.onclick = () => {
  if (busy || (!native && !items.length)) return;
  disable(true);
  error.textContent = '';
  title.textContent = native ? 'Ordner einlesen …' : 'Dateien lokal übertragen';
  bar.hidden = false; bar.value = 0;
  const req = new XMLHttpRequest();
  const manifest = new Blob([JSON.stringify(items.map(r=>[r.path,r.file.size]))]);
  req.open('POST','import');
  if (native) req.setRequestHeader('X-Folder-Token',native.token);
  else req.setRequestHeader('X-Manifest-Length',String(manifest.size));
  req.responseType = 'json';
  let ended=false;
  async function poll() {
    try {
      const p=await (await fetch('progress',{cache:'no-store'})).json();
      if (ended || !p.phase) return;
      title.textContent=p.phase;
      const chats=p.chatsTotal ? p.chats+' / '+p.chatsTotal+' Chats aufbereitet' : (p.found||0)+' Chats gefunden';
      detail.textContent=p.filesTotal ? p.files+' / '+p.filesTotal+' Dateien eingelesen · '+chats : 'Bitte diesen Tab geöffnet lassen.';
      meter(p.done,p.total,p.seconds);
    } catch { /* Retry while the import request is active. */ }
    finally { if (!ended) setTimeout(poll,500); }
  }
  const begin=performance.now();
  req.upload.onprogress = e => { if (e.lengthComputable) meter(e.loaded,e.total,(performance.now()-begin)/1000); };
  if (!native) req.upload.onload = () => {
    title.textContent='Export prüfen';
    bar.removeAttribute('value');
    timing.textContent='';
    poll();
  };
  req.onloadend = () => {
    ended=true;
    bar.hidden = true;
    if (req.status !== 200 || !req.response) {
      disable(false);
      if (native) { showFolder(); timing.textContent=''; } else select(items);
      error.textContent=req.response?.error || (req.status===409?'Archiv ist gerade belegt.':'Verbindung unterbrochen. Bitte Archiv prüfen.');
      return;
    }
    folder.hidden = pick.hidden = start.hidden = true;
    title.textContent='Import abgeschlossen';
    detail.textContent=req.response.files+' Dateien eingelesen · '+req.response.count+' Chats im Archiv · '+req.response.missing+' fehlende Dateiverweise';
    $('#sync').textContent=req.response.projectSync;
    timing.textContent='Gesamtdauer '+duration((performance.now()-begin)/1000);
    const counts=req.response.summary.chats;
    $('#diff').textContent=counts.new.length+' Chats neu · '+counts.changed.length+' geändert · '+counts.missing.length+' im Export nicht enthalten · ';
    const report=document.createElement('a');
    report.href='?report=1';report.textContent='Importbericht';
    $('#diff').append(report);
    $('.action').hidden=false;
    items=[];
  };
  if (native) {
    bar.removeAttribute('value');
    req.send();
    setTimeout(poll,150);
  } else req.send(new Blob([manifest,...items.map(r=>r.file)]));
};
"""
