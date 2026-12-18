# Contributing to ChatAtlas

Thanks for helping people keep their conversations readable.

## Local setup

Use Git 2.28+, Python 3.11 or newer with SQLite FTS5, and [uv](https://docs.astral.sh/uv/). The supported development platforms are macOS and Linux.

```sh
uv sync --locked
uv run --locked chatatlas demo
```

Open the URL printed by the demo and use Ctrl+C to exit. To exercise project matching in tests, create temporary SQLite fixtures like those in [test_project_sync.py](tests/test_project_sync.py).

## Before a pull request

```sh
uvx ruff@0.17.8 check .
uvx ruff@0.17.8 format --check .
uv run --locked python -m unittest discover -v
uv build
```

CI runs on macOS and Linux with Python 3.11 and 3.14. It also installs the wheel in a separate environment. When dependencies change, update `pyproject.toml` and `uv.lock` together.

- Use invented examples only. Do not share real ZIPs, chat IDs, message content, project mappings, screenshots of private conversations or viewer URLs.
- Include a regression test for behavior changes. For import changes, test a repeated import and an export missing a previously saved chat.
- Preserve old archive readability. Document any migration, new network activity or change to data retention.
- For UI changes, use the built-in demo and check both color schemes and a narrow viewport.

## Code map

| Module | Responsibility |
| --- | --- |
| `archive.py` | CLI, import pipeline, Git, search and verification |
| `incremental.py` | File fingerprints, snapshots and import reports |
| `project_sync.py` | Read-only desktop metadata matching |
| `viewer.py`, `importer.py` | Loopback server, import UI and native macOS picker |
| `ui.py`, `formatting.py`, `media.py` | Conversation rendering, formatting and file previews |
| `demo.py` | Fictional sample archive |

Please read the [security policy](SECURITY.md) before reporting a vulnerability. Contributions are licensed under the [MIT License](LICENSE).
