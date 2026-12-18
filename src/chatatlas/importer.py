import json
import subprocess
import sys
import tempfile
import time
from html import escape
from pathlib import Path

from . import language
from .archive import convert, load
from .language import tr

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
        [
            "/usr/bin/osascript",
            "-e",
            PICK_FOLDER.replace(
                "Entpackten ChatGPT-Export auswählen",
                tr(
                    "Entpackten ChatGPT-Export auswählen",
                    "Select an extracted ChatGPT export",
                ),
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError(
            tr(
                "Der macOS-Dialog konnte nicht geöffnet werden. Alternativ den Ordner hier ablegen.",
                "Could not open the macOS picker. Drop the folder here instead.",
            )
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
            raise ValueError(
                tr("Ungültige Größe der Dateiliste.", "Invalid file list size.")
            )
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
        raise ValueError(tr("Unvollständige Dateiliste.", "Incomplete file list."))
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
                    raise ValueError(
                        tr(
                            "Ungültiger relativer Dateipfad.",
                            "Invalid relative file path.",
                        )
                    )
                dest = folder / name
            else:
                dest = base / str(index) / "export"
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as file:
                while remaining:
                    data = stream.read(min(remaining, 1024 * 1024))
                    if not data:
                        raise ValueError(
                            tr("Übertragung abgebrochen.", "Transfer canceled.")
                        )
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
                    tr(
                        "Bitte einen ZIP-Export oder conversations.json wählen.",
                        "Select a ZIP export or conversations.json.",
                    )
                )
            dest.rename(path)
            paths.append(path)
        if folder.exists():
            paths.append(folder)
        report(tr("Export prüfen", "Checking export"), 0, 0)
        convert(root, paths, False, report)
        report(tr("Import abschließen", "Finalizing import"), 0, 0)
    return load(root)


def screen(root, count):
    return (
        template()
        .replace("@NATIVE@", "yes" if sys.platform == "darwin" else "no")
        .replace("@ROOT@", escape(str(root)))
        .replace(
            "@BACK@",
            tr('<a href="./">← Archiv öffnen</a>', '<a href="./">← Open archive</a>')
            if count
            else tr("Lokales Archiv", "Local archive"),
        )
    )


def template():
    return rf"""<!doctype html>
<html lang="{language.language.get()}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{tr("Backup importieren", "Import backup")} · ChatAtlas</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;color:#16382f;background:#f6f7f3;font:16px/1.5 system-ui}}
header{{display:flex;justify-content:space-between;align-items:center;padding:20px 5%;border-bottom:1px solid #dfe5df;font-size:14px}}
b{{font-size:18px}} a{{color:#08634b}} main{{max-width:680px;margin:9vh auto;padding:0 22px}}
h1{{font-size:clamp(30px,5vw,40px);letter-spacing:-.04em;margin:0}}
p,small,header span{{color:#54675f}}p{{margin:8px 0 26px}}
section{{padding:42px 18px;text-align:center;border:2px dashed #9cb9ae;border-radius:20px;background:white}}
section.over{{background:#e2f6ec;border-color:#067352}}
svg{{display:block;margin:auto;background:#e4f3ec;color:#057753;padding:13px;border-radius:16px}}
strong{{display:block;font-size:19px;margin:16px 0 4px;white-space:pre-line;overflow-wrap:anywhere}}
button,a.action{{display:inline-block;background:#09664e;color:white;font:600 15px system-ui;padding:13px 22px;border:none;border-radius:11px;cursor:pointer;margin-top:22px;text-decoration:none}}
button:disabled{{opacity:.55;cursor:wait}}button.secondary{{color:#09664e;background:#edf5f1}}
[hidden]{{display:none!important}}progress{{width:80%;accent-color:#09664e;display:block;margin:18px auto 0}}
footer{{padding-top:22px;overflow-wrap:anywhere}}#error{{color:#a52a21;overflow-wrap:anywhere}}
{language.CSS}</style>
<header><b>◈ &nbsp; {tr("Chatarchiv", "Chat archive")}</b>{language.switch()}<span style="margin-left:14px">@BACK@</span></header>
<main><strong>ChatAtlas</strong><h1>{tr("ChatGPT-Backup importieren", "Import a ChatGPT backup")}</h1>
<p>{tr("Für entpackte Exporte „Ordner auswählen“ verwenden. Bei mehrteiligen ZIP-Exporten alle Teile gemeinsam auswählen.", "Use “Select folder” for an extracted export. For multipart ZIP exports, select all parts together.")}</p>
<section id="drop">
<svg width="60" height="60" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V3m-5 5 5-5 5 5M3 15v4a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4"/></svg>
<div aria-live="polite"><strong id="titleText">{tr("Backup hier ablegen", "Drop your backup here")}</strong>
<small id="detail">{tr("Entpackter Ordner, ZIP-Dateien oder conversations.json", "Extracted folder, ZIP files or conversations.json")}</small></div>
<progress hidden aria-label="{tr("Übertragung", "Transfer")}"></progress>
<small id="timing"></small><div><small id="sync"></small></div>
<div id="error" role="alert"></div>
<input type="file" accept=".zip,.json" multiple hidden>
<input id="directory" type="file" webkitdirectory multiple hidden>
<button id="folder" data-native="@NATIVE@">{tr("Ordner auswählen", "Select folder")}</button>
<button id="pick" class="secondary">{tr("Dateien auswählen", "Select files")}</button>
<button id="start" hidden>{tr("Import starten", "Start import")}</button>
<div id="diff"></div><a class="action" href="./" hidden>{tr("Archiv öffnen", "Open archive")} →</a>
</section>
<footer><small>{tr("Speicherort", "Archive location")}<br>@ROOT@</small></footer></main>
<script src="import.js"></script></html>"""


SCRIPT = (
    language.JS
    + r"""
const $ = s => document.querySelector(s);
const drop = $('#drop'), input = $('input'), pick = $('#pick'), start = $('#start');
const title = $('#titleText'), detail = $('#detail'), bar = $('progress'), error = $('#error');
const folder = $('#folder'), directory = $('#directory'), timing = $('#timing');
let items = [], busy = false, native = null;
if (folder.dataset.native==='yes') detail.textContent=tr('„Ordner auswählen“ liest direkt vom Mac. Drag & Drop nutzt den Browser.','“Select folder” reads files directly from your Mac. Drag and drop uses your browser.');
function showFolder() {
  title.textContent=native.name;
  detail.textContent=tr('Direkt vom Mac · Keine Übertragung über den Browser','Directly from your Mac · No browser upload');
  start.hidden=false;
}
function disable(value) {
  languageButton.disabled = busy = pick.disabled = folder.disabled = start.disabled = value;
}
function select(rows) {
  native=null;
  items = rows.filter(({path})=>!path || !/(^|\/)(\.DS_Store|__MACOSX)(\/|$)/.test(path));
  error.textContent = timing.textContent = '';
  const dirs = [...new Set(items.filter(r=>r.path).map(r=>r.path.split('/')[0]))];
  const names = items.filter(r=>!r.path).map(r=>r.file.name);
  title.textContent = [...dirs,...names].join('\n') || tr('Keine Dateien gefunden','No files found');
  const mb = items.reduce((sum,r)=>sum+r.file.size,0)/1048576;
  detail.textContent = items.length+countLabel(items.length,tr(' Datei · ',' file · '),tr(' Dateien · ',' files · '))+mb.toLocaleString(document.documentElement.lang,{maximumFractionDigits:2})+' MB';
  start.hidden = !items.length;
  if (items.some(r=>!r.path && (!r.file.size || !/\.(zip|json)$/i.test(r.file.name)))) {
    error.textContent = tr('Bitte ZIP, JSON oder einen ganzen Exportordner auswählen.','Select a ZIP, JSON file or an entire export folder.');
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
  timing.textContent=tr('Ordner im macOS-Dialog auswählen …','Choose a folder in the macOS picker …');
  try {
    const response=await fetch('choose-folder',{method:'POST',headers:{'X-Choose-Folder':'1'}});
    if (response.status===409) throw new Error(tr('Archiv ist gerade belegt.','The archive is busy.'));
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
    if (rows.length%100===0) detail.textContent=rows.length+tr(' Dateien gefunden',' files found');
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
  title.textContent=tr('Ordner durchsuchen …','Scanning folder …');
  detail.textContent=error.textContent='';
  try {
    const rows=[];
    for (const entry of entries) if(entry) await walk(entry,rows);
    select(rows);
  } catch {
    select([]);
    error.textContent=tr('Ordner konnte nicht gelesen werden. Bitte „Ordner auswählen“ verwenden.','Could not read the folder. Use “Select folder”.');
  } finally { disable(false); }
};
function duration(seconds) {
  const s=Math.ceil(seconds);
  return s<60 ? s+tr(' Sek.',' sec') : Math.floor(s/60)+tr(' Min. ',' min ')+s%60+tr(' Sek.',' sec');
}
function meter(done,total,seconds) {
  if (total) bar.value=done/total;
  else bar.removeAttribute('value');
  const percent=total ? Math.floor(100*done/total)+' % · ' : '';
  const eta=done && done<total && seconds>=1
    ? tr('Noch ca. ','About ')+duration(seconds*(total-done)/done)+tr(' in diesem Schritt',' in this step')
    : tr('Bisher ','Elapsed ')+duration(seconds)+tr(' in diesem Schritt',' in this step');
  timing.textContent=percent+eta;
}
start.onclick = () => {
  if (busy || (!native && !items.length)) return;
  disable(true);
  error.textContent = '';
  title.textContent = native ? tr('Ordner einlesen …','Reading folder …') : tr('Dateien lokal übertragen','Transferring files locally');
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
      const chats=p.chatsTotal ? p.chats+' / '+p.chatsTotal+tr(' Chats aufbereitet',' chats processed') : (p.found||0)+tr(' Chats gefunden',' chats found');
      detail.textContent=p.filesTotal ? p.files+' / '+p.filesTotal+tr(' Dateien eingelesen · ',' files read · ')+chats : tr('Bitte diesen Tab geöffnet lassen.','Keep this tab open.');
      meter(p.done,p.total,p.seconds);
    } catch { /* Retry while the import request is active. */ }
    finally { if (!ended) setTimeout(poll,500); }
  }
  const begin=performance.now();
  req.upload.onprogress = e => { if (e.lengthComputable) meter(e.loaded,e.total,(performance.now()-begin)/1000); };
  if (!native) req.upload.onload = () => {
    title.textContent=tr('Export prüfen','Checking export');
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
      error.textContent=req.response?.error || (req.status===409?tr('Archiv ist gerade belegt.','The archive is busy.'):tr('Verbindung unterbrochen. Bitte Archiv prüfen.','Connection interrupted. Check your archive.'));
      return;
    }
    folder.hidden = pick.hidden = start.hidden = true;
    title.textContent=tr('Import abgeschlossen','Import complete');
    detail.textContent=req.response.files+countLabel(req.response.files,tr(' Datei eingelesen · ',' file read · '),tr(' Dateien eingelesen · ',' files read · '))+req.response.count+countLabel(req.response.count,tr(' Chat im Archiv · ',' chat in the archive · '),tr(' Chats im Archiv · ',' chats in the archive · '))+req.response.missing+countLabel(req.response.missing,tr(' fehlender Dateiverweis',' missing file reference'),tr(' fehlende Dateiverweise',' missing file references'));
    $('#sync').textContent=req.response.projectSync;
    timing.textContent=tr('Gesamtdauer ','Total time ')+duration((performance.now()-begin)/1000);
    const counts=req.response.summary.chats;
    $('#diff').textContent=counts.new.length+countLabel(counts.new.length,tr(' Chat neu · ',' new chat · '),tr(' Chats neu · ',' new chats · '))+counts.changed.length+tr(' geändert · ',' changed · ')+counts.missing.length+tr(' im Export nicht enthalten · ',' absent from the export · ');
    const report=document.createElement('a');
    report.href='?report=1';report.textContent=tr('Importbericht','Import report');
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
)
