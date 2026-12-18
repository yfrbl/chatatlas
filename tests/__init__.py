"""Use an isolated desktop cache for all tests, including CLI subprocesses."""

import os
import tempfile

_cache = tempfile.TemporaryDirectory()
os.environ["CODEX_HOME"] = _cache.name
os.environ.pop("CHATGPT_ARCHIVE_APP_SYNC", None)
