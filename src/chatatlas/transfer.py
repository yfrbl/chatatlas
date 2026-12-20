"""One bounded, temporary large ZIP upload per single-worker server."""

import secrets
import tempfile
import threading
import time
from pathlib import Path

from flask import abort, request

from .server import MAX_UPLOAD, space

PART = 8 << 20


class ZipTransfer:
    def __init__(self, base):
        self.base = base
        self.guard = threading.Lock()
        self.temp = None
        self.writing = set()

    def expire(self, key):
        with self.guard:
            if self.temp and self.key == key:
                if self.writing or time.monotonic() - self.last < 300:
                    self.schedule()
                else:
                    self.clear()

    def schedule(self):
        self.timer = threading.Timer(300, self.expire, (self.key,))
        self.timer.daemon = True
        self.timer.start()

    def clear(self):
        self.timer.cancel()
        self.temp.cleanup()
        self.temp = None

    def begin(self, size):
        if not 0 < size <= MAX_UPLOAD:
            abort(413)
        with self.guard:
            if self.temp:
                abort(409)
            space(self.base, size)
            self.temp = tempfile.TemporaryDirectory()
            self.key = secrets.token_urlsafe(32)
            self.size = size
            self.path = Path(self.temp.name) / "export.zip"
            self.done = set()
            self.last = time.monotonic()
            self.schedule()
            return {"key": self.key, "part": PART}

    def check(self, key):
        if not self.temp or not secrets.compare_digest(key.encode(), self.key.encode()):
            abort(403)

    def write(self, key, index):
        start = index * PART
        with self.guard:
            self.check(key)
            length = min(PART, self.size - start)
            if index < 0 or length <= 0 or request.content_length != length:
                abort(400)
            if index in self.writing or index in self.done or len(self.writing) >= 4:
                abort(409)
            self.path.touch(exist_ok=True)
            self.writing.add(index)
        try:
            with self.path.open("r+b") as output:
                output.seek(start)
                while length:
                    block = request.stream.read(min(length, 256 << 10))
                    if not block:
                        abort(400)
                    output.write(block)
                    length -= len(block)
            with self.guard:
                self.done.add(index)
        finally:
            with self.guard:
                self.writing.remove(index)
                self.last = time.monotonic()
        return "", 204

    def cancel(self, key):
        with self.guard:
            self.check(key)
            if self.writing:
                abort(409)
            self.clear()
        return "", 204

    def finish(self, key, dest):
        with self.guard:
            self.check(key)
            if self.writing or len(self.done) != (self.size + PART - 1) // PART:
                abort(409)
            with self.path.open("rb") as f:
                if f.read(2) != b"PK" or self.path.stat().st_size != self.size:
                    self.clear()
                    abort(400)
            path = self.path.rename(dest / "export.zip")
            self.clear()
            return [path]
