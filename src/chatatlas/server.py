"""One private archive per container. No desktop metadata or public listener by default."""

import contextlib
import fcntl
import os
import shutil
import socket
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from .archive import folder_files
from .language import tr

MAX_FILES = 100_000
MAX_UPLOAD = 16 << 30
MAX_EXPANDED = 32 << 30
MAX_JSON = 512 << 20
RESERVE = 256 << 20


def space(base, needed):
    if needed + RESERVE > shutil.disk_usage(base).free:
        raise ValueError(tr("server_space"))


def check_export(paths, base):
    count = total = 0

    def add(name, size):
        nonlocal count, total
        count += 1
        total += size
        path = PurePosixPath(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or len(name) > 4096
            or count > MAX_FILES
            or total > MAX_EXPANDED
            or (path.suffix.lower() == ".json" and size > MAX_JSON)
        ):
            raise ValueError(tr("server_limits"))

    for path in paths:
        if path.is_dir():
            for child in folder_files(path):
                add(child.relative_to(path).as_posix(), child.stat().st_size)
        elif path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                for entry in z.infolist():
                    if (
                        entry.external_attr >> 16
                    ) & 0o170000 == 0o120000 or entry.flag_bits & 1:
                        raise ValueError(tr("server_limits"))
                    add(entry.filename, entry.file_size)
        else:
            add(path.name, path.stat().st_size)
    space(base, total * 3)


def umbrel_gateway(routes):
    """Umbrel 2 runs its app gateway on the host of the shared Docker bridge."""
    candidates = set()
    for line in routes.splitlines():
        fields = line.split()
        if len(fields) < 8 or fields[1] != "00000000" or fields[7] != "00000000":
            continue
        if int(fields[3], 16) & 3 != 3:
            continue
        address = int(fields[2], 16)
        if address:
            candidates.add(socket.inet_ntoa(address.to_bytes(4, sys.byteorder)))
    if len(candidates) != 1:
        raise RuntimeError("Expected one Umbrel bridge gateway")
    return candidates.pop()


def trusted_peer(peer, proxy):
    try:
        return bool(proxy) and any(
            peer == a[4][0] for a in socket.getaddrinfo(proxy, None)
        )
    except OSError:
        return False


def recover(root):
    """Recover a directory swap interrupted between two atomic renames."""
    previous = root.with_name(".atlas-previous")
    if previous.exists():
        if not root.exists():
            previous.rename(root)
        else:
            shutil.rmtree(previous)
    for name in (".atlas-pending", ".atlas-scratch"):
        folder = root.with_name(name)
        if folder.exists():
            shutil.rmtree(folder)


@contextlib.contextmanager
def transaction(root, *, replace=False):
    pending = root.with_name(".atlas-pending")
    previous = root.with_name(".atlas-previous")
    if previous.exists():
        raise RuntimeError("Archive recovery required")
    try:
        if root.exists() and not replace:
            space(root.parent, sum(p.stat().st_size for p in folder_files(root)))
            shutil.copytree(root, pending, symlinks=True)
        yield pending
        if root.exists():
            root.rename(previous)
        try:
            pending.rename(root)
        except OSError:
            if previous.exists():
                previous.rename(root)
            raise
        if previous.exists():
            shutil.rmtree(previous, ignore_errors=True)
    finally:
        if pending.exists():
            shutil.rmtree(pending, ignore_errors=True)


def application():
    from .viewer import create_app

    os.umask(0o077)
    # A detached Git repack could remove loose objects during the next snapshot.
    os.environ.update(
        GIT_CONFIG_COUNT="2",
        GIT_CONFIG_KEY_0="gc.autoDetach",
        GIT_CONFIG_VALUE_0="false",
        GIT_CONFIG_KEY_1="maintenance.autoDetach",
        GIT_CONFIG_VALUE_1="false",
    )
    os.environ["CHATGPT_ARCHIVE_APP_SYNC"] = "0"
    base = Path(os.environ.get("CHATATLAS_DATA", "/data")).resolve()
    base.mkdir(parents=True, exist_ok=True)
    lock = (base / ".atlas.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    root = base / "archive"
    if root.is_symlink() or (
        root.exists() and not (root / "manifest.json").is_file() and any(root.iterdir())
    ):
        raise RuntimeError("Invalid archive location")
    recover(root)
    scratch = base / ".atlas-scratch"
    scratch.mkdir(mode=0o700)
    tempfile.tempdir = str(scratch)
    inbox = Path("/imports") if os.getenv("CHATATLAS_INBOX") == "1" else None
    proxy = os.getenv("CHATATLAS_PROXY")
    if proxy == "umbrel-gateway":
        proxy = umbrel_gateway(Path("/proc/net/route").read_text())
    app = create_app(root, server=True, proxy=proxy, inbox=inbox)
    app.extensions["archive_lock"] = lock
    return app
