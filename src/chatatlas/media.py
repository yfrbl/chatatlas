import json
from html import escape as h
from pathlib import Path
from urllib.parse import quote

from .language import tr

IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp"}
MIMES = {ext: "image/" + ext[1:] for ext in IMAGES}
MIMES.update(
    {
        ".jpg": "image/jpeg",
        ".pdf": "application/pdf",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".ogg": "audio/ogg",
        ".m4a": "audio/mp4",
        ".flac": "audio/flac",
    }
)


def metadata(root, m, name):
    for k, item in m["files"].items():
        if Path(k).name == name:
            try:
                return json.loads((root / item["object"]).read_bytes())
            except (OSError, ValueError):
                return {}
    return {}


def generation_records(root, m, cid=None):
    """Match by export IDs. A filename alone is not evidence of generation."""
    from .archive import file_lookup

    rows = metadata(root, m, "library_files.json")
    if not isinstance(rows, list):
        return
    deleted = m.get("deleted", {})
    lookup = None
    for row in rows:
        if not isinstance(row, dict) or not row.get("image_gen_generation_id"):
            continue
        if cid is not None and row.get("origination_thread_id") != cid:
            continue
        fid = row.get("file_id")
        if (
            not isinstance(fid, str)
            or not fid
            or fid in deleted.get("file_ids", [])
            or row.get("trashed_at")
            or row.get("is_visible") is False
            or row.get("origination_thread_id") in deleted.get("chats", [])
        ):
            continue
        if lookup is None:
            lookup = file_lookup(m["files"])
        item = lookup.get(fid)
        if item and (
            item["id"] in deleted.get("file_ids", [])
            or Path(item["object"]).stem in deleted.get("objects", [])
        ):
            continue
        yield row, item


def add_generated_images(
    root, m, cid, turns, attachments, *, branched=False, unplaced=None
):
    """Some exports retain generated images only as thread-linked library rows."""
    from .insights import stamp

    candidates = list(generation_records(root, m, cid))
    if not candidates:
        return 0
    seen = {v["object"] for v in attachments.values()}
    if unplaced is not None:
        # A later user upload of the result is not a displayed generation.
        seen = {
            obj
            for obj in seen
            if any(
                obj in body or any(obj in link for link in links)
                for role, body, links, _ in turns
                if role != "user"
            )
        }
    ids = {
        meta["_message_id"]: n
        for n, (_, _, _, meta) in enumerate(turns)
        if meta.get("_message_id")
    }
    times = [(stamp(meta.get("_time")), n) for n, (_, _, _, meta) in enumerate(turns)]
    additions = []
    for row, item in candidates:
        if not item:
            continue
        obj = item["object"]
        if obj in seen or Path(obj).suffix not in IMAGES:
            continue
        when = stamp(
            row.get("file_upload_time")
            or row.get("created_at")
            or row.get("record_creation_time")
        )
        index = ids.get(row.get("origination_message_id"))
        if index is None:
            # A thread alone cannot identify the correct alternative branch.
            if branched:
                if unplaced is not None:
                    unplaced.append(obj)
                    seen.add(obj)
                continue
            index = max(
                (n for dt, n in times if dt and when and dt <= when),
                default=len(turns) - 1,
            )
        seen.add(obj)
        additions.append((index, when.timestamp() if when else 0, obj))
    for index, _, obj in sorted(additions, reverse=True):
        turns.insert(
            index + 1,
            (
                "image",
                "",
                [f"![{tr('Generiertes Bild', 'Generated image')}](../../{obj})"],
                {},
            ),
        )
    return len(additions)


def library(root, m):
    aliases = metadata(root, m, "conversation_asset_file_names.json")
    aliases = aliases if isinstance(aliases, dict) else {}
    rows = metadata(root, m, "library_files.json")
    records = {i.get("file_id"): i for i in rows if isinstance(i, dict)}
    from .archive import references

    generated = set()
    owners = {}
    # Resolve all IDs before deduplicating files by content.
    for row, item in generation_records(root, m):
        if item:
            obj = item["object"]
            generated.add(obj)
            thread = row.get("origination_thread_id")
            if thread in m["chats"]:
                owners.setdefault(obj, thread)
    for c in m["chats"].values():
        if c["attachments"]:
            chat = json.loads((root / c["folder"] / "conversation.json").read_bytes())
            for node in chat["mapping"].values():
                msg = node.get("message") or {}
                if (msg.get("author") or {}).get("role") == "assistant":
                    for fid in references(msg):
                        if fid in c["attachments"]:
                            generated.add(c["attachments"][fid]["object"])
        for item in c["attachments"].values():
            owners.setdefault(item["object"], c["id"])
    result = []
    seen = set()
    for path, item in m["files"].items():
        obj = item["object"]
        if obj in seen:
            continue
        seen.add(obj)
        record = records.get(item["id"], {})
        base = Path(path).name
        name = (
            aliases.get(base)
            or aliases.get(item["id"])
            or record.get("file_name")
            or item["name"]
        )
        name = Path(str(name)).name or base
        suffix = Path(obj).suffix
        if name.lower().endswith(".dat") and suffix != ".dat":
            name = Path(name).stem + suffix
        if suffix == ".dat" and Path(name).suffix.lower() == ".avif":
            with (root / obj).open("rb") as f:
                if f.read(12)[4:] == b"ftypavif":
                    suffix = ".avif"
        is_internal = not (
            base.startswith("file") or record or obj in owners or suffix in MIMES
        )
        thread = record.get("origination_thread_id")
        if thread in m["chats"]:
            owners.setdefault(obj, thread)
        provenance = record.get("version_provenance") or {}
        made = obj in generated or provenance.get("actor") in ("agent", "assistant")
        kind = (
            "Intern"
            if is_internal
            else "Bilder"
            if suffix in IMAGES
            else "PDF"
            if suffix == ".pdf"
            else "Audio & Video"
            if suffix in MIMES
            else "Dokumente"
        )
        result.append((name, obj, kind, made, owners.get(obj)))
    return sorted(result, key=lambda x: x[0].casefold())


def gallery(root, m, *, demo=False):
    html = [
        f'<h1>{tr("Bibliothek", "Library")}</h1><input class="media-search" type="search" placeholder="{tr("Dateien suchen", "Search files")} …" aria-label="{tr("Dateien suchen", "Search files")}"><div class="tabs">'
    ]
    for k, label in [
        ("Alle", "All"),
        ("Bilder", "Images"),
        ("PDF", "PDF"),
        ("Dokumente", "Documents"),
        ("Audio & Video", "Audio & Video"),
        ("Generierte Bilder", "Generated images"),
        ("Generiert", "Generated"),
        ("Intern", "Internal"),
    ]:
        html.append(f'<button data-tab="{h(k)}">{h(tr(k, label))}</button>')
    html.append("</div>")
    missing = {}
    for row, item in generation_records(root, m):
        if item is None or not (root / item["object"]).is_file():
            missing[row["file_id"]] = row
    if missing:
        html.append(
            f'<details class="info"><summary>{tr("Bildgenerierungen ohne Datei", "Generated images without files")} ({len(missing)})</summary><p>{tr("Der Export enthält nur Metadaten. Bei einem späteren Import wird die Datei anhand ihrer ID erneut gesucht.", "The export contains only metadata. Future imports will look for each file by ID.")}</p>'
        )
        for fid, row in missing.items():
            thread = row.get("origination_thread_id")
            link = (
                f'<a class="pill" href="?id={quote(thread)}">{tr("Zum Chat", "Open chat")}</a>'
                if thread in m["chats"]
                else ""
            )
            html.append(
                f'<div class="record"><strong>{h(str(row.get("file_name") or tr("Bild", "Image")))}</strong><small>{h(fid)}</small>{link}</div>'
            )
        html.append("</details>")
    html.append('<small id="media-count"></small><div class="grid">')
    for name, obj, kind, made, cid in library(root, m):
        src = h(obj)
        label = h(name)
        ext = h(Path(name).suffix[1:].upper() or tr("Datei", "File"))
        if kind == "Bilder":
            cover = f'<img loading="lazy" decoding="async" src="{src}" alt="">'
        else:
            cover = f"<b>{ext}</b>"
        link = (
            f'<a href="?id={quote(cid)}">{tr("Zum Chat", "Open chat")}</a>'
            if cid
            else ""
        )
        delete = (
            ""
            if demo or kind == "Intern"
            else f'<button class="delete" data-kind="media" data-id="{h(Path(obj).stem)}" data-label="{label}" aria-label="{tr("Datei löschen", "Delete file")}">{tr("Löschen", "Delete")}</button>'
        )
        html.append(f"""<div class="tile" data-kind="{h(kind)}" data-made="{int(made)}" {"hidden" if kind == "Intern" else ""}>
        <button class="cover" title="{label}" aria-label="{label}">{cover}</button>
        <strong title="{label}">{label}</strong><div><a href="{src}" download="{label}">Download</a> {link} {delete}</div></div>""")
    return (
        "".join(html)
        + f"""</div><dialog id="preview"><form method="dialog"><strong></strong><button aria-label="{tr("Vorschau schließen", "Close preview")}">✕</button></form><div></div></dialog>"""
    )


CSS = """
section:has(.grid){max-width:1220px}
.media-search{padding:12px 18px;border:1px solid var(--sel);border-radius:24px}
.tabs{display:flex;gap:6px;overflow:auto;margin:20px 0}.tabs button{padding:8px 14px;white-space:nowrap;border-radius:22px;background:var(--bubble)}
.tabs .on{background:var(--fg);color:var(--bg)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(180px,100%),1fr));gap:26px 14px;margin-top:12px}
.tile{min-width:0}.cover{width:100%;display:grid;place-items:center;aspect-ratio:1;border-radius:16px;background:var(--bubble);overflow:hidden}
.cover img{width:100%;height:100%;object-fit:cover;min-height:0}.cover b{border:1px solid var(--sel);background:var(--bg);border-radius:12px;padding:24px 12px;color:var(--muted)}
.tile strong{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:500;margin:8px 0 3px}
.tile a{font-size:12px;margin-right:10px;color:var(--muted)}.tile a:hover{text-decoration:underline}
#preview{width:min(980px,94vw);max-height:92vh}#preview form{justify-content:space-between}
#preview>div{display:grid;place-items:center;min-height:150px;padding:12px}
#preview img,#preview video{max-width:100%;max-height:75vh}#preview iframe{width:100%;height:74vh;border:0}
"""
JS = r"""
const grid=document.querySelector('.grid');
if(grid){
 const search=document.querySelector('.media-search'),tabs=document.querySelectorAll('.tabs button'),preview=document.querySelector('#preview');
 let category='Alle';
 function show(){
  let count=0;
  for(const btn of tabs)btn.classList.toggle('on',btn.dataset.tab===category);
  for(const tile of grid.children){
   const kind=tile.dataset.kind;
   const ok=category==='Alle'?kind!=='Intern':category==='Generierte Bilder'?kind==='Bilder'&&tile.dataset.made==='1':category==='Generiert'?tile.dataset.made==='1':category===kind;
   tile.hidden=!ok||!tile.querySelector('strong').textContent.toLowerCase().includes(search.value.toLowerCase());
   if(!tile.hidden)count++;
  }
  document.querySelector('#media-count').textContent=count+countLabel(count,tr(' Datei',' file'),tr(' Dateien',' files'));
 }
 tabs.forEach(b=>b.onclick=()=>{category=b.dataset.tab;show()});search.oninput=show;show();
 const stage=preview.querySelector('div');
 preview.onclose=()=>stage.replaceChildren();
 grid.onclick=e=>{
  const cover=e.target.closest('.cover');if(!cover)return;
  const tile=cover.parentElement,a=tile.querySelector('a'),kind=tile.dataset.kind;
  let tag=kind==='Bilder'?'img':kind==='PDF'?'iframe':kind==='Audio & Video'?(/\.(mp4|webm)$/.test(a.href)?'video':'audio'):null;
  if(!tag){a.click();return}
  const el=document.createElement(tag);el.src=a.href;el.controls=true;el.title=cover.title;
  preview.querySelector('strong').textContent=cover.title;
  stage.replaceChildren(el);preview.showModal();
 };
}
"""
