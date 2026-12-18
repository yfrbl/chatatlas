import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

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
            raise ValueError(tr("invalid_file_list_size"))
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
        raise ValueError(tr("incomplete_file_list"))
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
        report(tr("checking_export"), 0, 0)
        convert(root, paths, False, report)
        report(tr("finalizing_import"), 0, 0)
    return load(root)


def screen(root, count):
    from .templates import render

    return render(
        "import",
        root=str(root),
        count=count,
        native="yes" if sys.platform == "darwin" else "no",
    )
