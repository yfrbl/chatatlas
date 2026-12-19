import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .archive import SHARD, convert, folder_files, load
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
                tr("select_an_extracted_chatgpt_export"),
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError(tr("could_not_open_the_macos_picker_drop_the_folder_here_i"))
    selected = result.stdout.removesuffix("\n")
    return Path(selected).resolve(strict=True) if selected else None


def folder_preview(folder, root):
    """Only inspect names and sizes, never read or stage the backup here."""
    if root.is_relative_to(folder) or folder.is_relative_to(root):
        raise ValueError(tr("keep_the_source_and_archive_directories_separate"))
    count = size = 0
    shards = []
    for path in folder_files(folder):
        length = path.stat().st_size
        count += 1
        size += length
        if SHARD.fullmatch(path.name):
            if not length:
                raise ValueError(tr("js_empty_shard"))
            shards.append(path.name)
    if not shards:
        raise ValueError(tr("js_no_shard"))
    return {"files": count, "size": size, "shards": shards}


class Progress:
    def __init__(self):
        self.state = {}
        self.started = time.monotonic()

    def report(self, phase, done, total, **counts):
        if self.state.get("phase") != phase:
            self.started = time.monotonic()
            self.state["phases"] = [*self.state.get("phases", []), phase]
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


def unpack(base, headers, stream, report, *, server=False):
    from .server import MAX_FILES, MAX_UPLOAD, space

    length = int(headers.get("Content-Length", "-1"))
    if server:
        if not 0 < length <= MAX_UPLOAD:
            raise ValueError(tr("server_limits"))
        space(base, length)
    size = int(headers.get("X-Manifest-Length", 0))
    if size:
        if not 0 < size <= min(length, 64 * 1024 * 1024):
            raise ValueError(tr("invalid_file_list_size"))
        items = json.loads(stream.read(size))
    else:
        items = [["", n] for n in json.loads(headers.get("X-Export-Sizes", "[]"))]
    if (
        not items
        or not isinstance(items, list)
        or (server and len(items) > MAX_FILES)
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
        raise ValueError(tr("incomplete_file_list"))
    paths = []
    received = size
    folder = base / "folder"
    for index, (name, remaining) in enumerate(items):
        if name:
            if (
                any(part in ("", ".", "..") for part in name.split("/"))
                or chr(92) in name
                or chr(0) in name
            ):
                raise ValueError(tr("invalid_relative_file_path"))
            dest = folder / name
        else:
            dest = base / str(index) / "export"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as file:
            while remaining:
                data = stream.read(min(remaining, 1024 * 1024))
                if not data:
                    raise ValueError(tr("transfer_canceled"))
                file.write(data)
                remaining -= len(data)
                if server:
                    received += len(data)
                    report(tr("server_upload"), received, length)
        if name:
            continue
        with dest.open("rb") as f:
            head = f.read(128).removeprefix(b"\xef\xbb\xbf").lstrip()
        if head.startswith(b"PK"):
            path = dest.with_name("export.zip")
        elif head.startswith((b"[", b"{")):
            path = dest.with_name("conversations.json")
        else:
            raise ValueError(tr("select_a_zip_export_or_conversations_json"))
        dest.rename(path)
        paths.append(path)
    if folder.exists():
        paths.append(folder)
    return paths


def receive(root, headers, stream, report):
    with tempfile.TemporaryDirectory() as tmp:
        paths = unpack(Path(tmp), headers, stream, report)
        report(tr("checking_export"), 0, 0)
        convert(root, paths, False, report)
        report(tr("finalizing_import"), 0, 0)
    return load(root)


def screen(root, *, initialized, guide, server=False, inbox=False, running=False):
    import shutil

    from .templates import render, trusted
    from .ui import icon

    return render(
        "import",
        root=str(root),
        initialized=initialized,
        guide=guide or not initialized,
        icon=trusted(icon),
        native="yes" if sys.platform == "darwin" and not server else "no",
        server=server,
        inbox=inbox,
        running=running,
        available=round(shutil.disk_usage(root.parent).free / 2**30, 1)
        if server
        else None,
    )
