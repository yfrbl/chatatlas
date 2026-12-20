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

Please read the [security policy](SECURITY.md) before reporting a vulnerability. Read the [Community License](LICENSE) before contributing. Do not accept external contributions until inbound rights for both community and commercial licensing have been agreed in writing.

## Viewer architecture

- `viewer.create_app` builds an isolated Flask app for one archive. Use the CLI to start it so Werkzeug binds to an ephemeral loopback port and checks the expected host. Keep writes behind the origin check, action headers and shared lock. Progress polling must remain available during imports.
- Jinja renders the shell, sidebar, import screen, search results, dialogs and conversation template in `src/chatatlas/templates/`. Pass archive values through autoescaping. Only mark fragments safe when their renderer already escapes untrusted data.
- HTMX boosts navigation and fetches live search suggestions. Browser history snapshots are disabled to keep chat contents out of local storage. All scripts and styles ship in `src/chatatlas/static/`. The vendored `htmx.min.js` comes from `htmx.org@2.0.11` (Zero-Clause BSD, see `htmx.LICENSE`). To update it, unpack the npm release in a temporary directory, copy its distribution file and license, and test navigation under the viewer's content security policy.
- Keep keys in `translations/de.json` and `translations/en.json` in sync. Only keys beginning with `js_` are included in the browser label dictionary.
