<div align="center">

# ChatAtlas

**A local archive for ChatGPT conversations and Codex sessions.**<br>
Search across exports, revisit earlier answers, and keep your chats in Markdown with Git history.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![macOS and Linux](https://img.shields.io/badge/macOS_%C2%B7_Linux-24292f)](#quick-start)
[![Local Git history](https://img.shields.io/badge/Git-local_history-167764?logo=git&logoColor=white)](#revisit-an-earlier-answer)
[![MIT license](https://img.shields.io/badge/License-MIT-167764)](LICENSE)

[Try the demo](#quick-start) · [Compare with the export](#what-changes-after-your-second-export) · [Import](#import-your-first-backup) · [Privacy](#privacy-and-recovery) · [Deutsch](docs/README.de.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/archive-dark.png">
  <img width="100%" src="docs/images/archive-light.png" alt="A fictional astrophotography chat with project folders, a shooting schedule and syntax-highlighted Python code.">
</picture>

<sub>Actual viewer with fictional data. The viewer supports English and German. Your conversations keep their original language.</sub>

</div>

## Quick start

ChatAtlas follows your browser’s language preference. Switch between **English** and **Deutsch** on the import page or at the bottom of the sidebar. A local cookie saves your choice. For English terminal output, use `chatatlas --lang en` before the subcommand, for example `chatatlas --lang en verify`.

With [uv](https://docs.astral.sh/uv/) and Git 2.28+ installed, download or clone this repository and run the following command from its root.

```sh
uv run --locked chatatlas demo
```

Open the local URL printed in your terminal. Press <kbd>⌘</kbd> + <kbd>K</kbd> or <kbd>Ctrl</kbd> + <kbd>K</kbd> and search for **Milchstraße**. The demo includes ten fictional chats and a Codex task. It runs in a temporary directory with imports and desktop metadata access disabled. Press <kbd>Ctrl</kbd> + <kbd>C</kbd> to close it and remove the demo archive.

## What changes after your second export?

The viewer included in a ChatGPT export is useful for exploring a single snapshot. ChatAtlas keeps a running collection. If you import March’s export and then April’s, you can still find a conversation that disappeared in April and open the March version of a chat that changed.

| Workflow | Bundled export viewer | ChatAtlas |
| --- | --- | --- |
| Find an old answer | Search the open export | Search across imports and alternative replies with SQLite FTS5 |
| Compare two exports | Open each snapshot separately | Review new, changed and missing entries in the import report |
| Recover earlier wording | Locate and reopen the older export | Switch between saved chat revisions in the viewer |
| Keep attachments | Retain each export’s files | Store identical file contents once per archive using SHA-256 |
| Read outside the viewer | Work with the exported data files | Open Markdown in any editor, with separate files for alternative paths |
| Organize projects | Use the metadata in the export | Supplement it with optional local desktop metadata or a manual project map |
| Keep items out of future imports | Each export reflects its own contents | Remember local chat and media deletions in the archive |

The comparison refers to the bundled `index.html` viewer. Export contents and viewer features vary by version. Both viewers can show statistics and Codex sessions when the relevant data is present.

### Revisit an earlier answer

Open **History** on a chat that changed between imports. Choose a dated revision to read the earlier answer, then return to the current conversation. In this example, a revised photography schedule moves the Milky Way shoot from 22:00 to 23:45.

![Switching between two local Git revisions of a fictional photography schedule.](docs/images/history.gif)

### Find the message you remember

Search by a phrase from the answer, even if it never appeared in the title. Open a result to jump to the highlighted message. The arrows move between matching messages, including across pages in long conversations.

![Searching for Milchstraße and jumping to the highlighted entry in a table.](docs/images/search.gif)

### Explore your archive

| Activity and models | Codex sessions |
| --- | --- |
| [![Activity heatmap and monthly chat counts](docs/images/overview.png)](docs/images/overview.png) | [![A Codex task showing its prompt, Python reply and branch](docs/images/codex.png)](docs/images/codex.png) |
| Filter by year, compare projects and see which model answered when the export records an Auto resolution. | Search tasks across numbered Codex files. Read prompts, replies, code changes and branch details when available. |

- **Chat reader** — Browse projects and archived chats. Copy code and tables, read formulas, inspect citations and expand images.
- **Media library** — Filter images, PDFs, audio and video. Recover many `.dat` filenames and extensions from metadata and file signatures.
- **Export explorer** — Inspect JSON as a tree, table or raw text. Look up field descriptions and review exported model preferences.
- **Backup history** — See how much space deduplicated file objects occupied at each saved revision.

## Import your first backup

Install the CLI from your checkout and start the local viewer.

```sh
uv tool install .
chatatlas serve
```

The original `chatgpt-archive` command still works. Both commands use the same archive directory.

1. **Open the printed URL.** The server listens on `127.0.0.1`. No API key or hosted account is required to read an export.
2. **Choose the export.** Use **Select files** for ZIPs or drag them into the window. Select all parts of a multipart export together. For an extracted folder, use **Select folder**. On macOS, the native picker reads the folder directly.
3. Click **Start import**. Follow the progress indicator, then open **Import report** to review additions, changes and missing entries.
4. **Repeat with the same archive directory.** Unchanged chats can be reused. A later import keeps chats absent from that export unless you explicitly delete them.

The default location is `~/Documents/ChatGPT-Archiv`. Use a separate directory per account. To change it, pass `--archive PATH` before the command each time. [Choosing an archive location](docs/usage.md#choose-a-location)

> [!IMPORTANT]
> Import in chronological order. Importing an older export can make older content current. A partial import becomes the baseline for the next comparison.

<details>
<summary><strong>Use the terminal instead</strong></summary>

Stop the viewer first. These examples assume a file named `export.zip` in Downloads.

```sh
chatatlas inspect ~/Downloads/export.zip
chatatlas import ~/Downloads/export.zip
chatatlas verify
chatatlas search "night sky"
chatatlas serve
```

The importer also accepts an extracted directory, `conversations.json` or numbered conversation files. A standalone conversation file cannot supply missing attachments. Python needs SQLite FTS5 support.

</details>

## How the viewer works

Flask serves a single archive on the loopback interface. Jinja renders conversations and HTMX updates navigation and search suggestions. Scripts, styles and translations ship with the Python package. No CDN or Node.js runtime is required. Existing archives open in place.

See [viewer architecture](CONTRIBUTING.md#viewer-architecture) for implementation details.

## Privacy and recovery

> [!WARNING]
> **Keep the data archive private and outside this source repository.** Chats, attachments and previous revisions are stored in plaintext. Check whether your Documents folder syncs to a cloud service. Never publish your archive or share the local viewer URL.

**Back up the entire archive directory, including hidden files.** Git tracks the chat files and catalog. A clone alone omits media objects, the search index and the last import report. Keep your original exports until you have verified the archive and its backup.

```text
ChatGPT-Archiv/
├── README.md                 Project and chat index
├── manifest.json             Chat IDs, project links and file references
├── chats/<stable-id>/
│   ├── conversation.md       Active conversation
│   ├── conversation.json     Normalized message tree
│   ├── metadata.json         Dates, project and attachment references
│   └── branches/             Alternative paths, when available
├── objects/<prefix>/         File bytes, deduplicated by SHA-256
├── search.sqlite             Local full-text index
└── .git/                     Local history and last import report
```

- **Verification** checks Git objects, search index integrity and file hashes. The optional [Restic backup](docs/usage.md#storage-and-recovery) uses a separately configured destination, which may be remote.
- **Local deletion** excludes matching chat IDs and media from later imports into the same archive. Original exports, previous Git revisions and separate backups remain intact. [Deletion behavior](docs/usage.md#delete-a-chat-or-media-file)
- **Project matching** can use local metadata under `$CODEX_HOME` or `~/.codex`. Set `CHATGPT_ARCHIVE_APP_SYNC=0` to skip it. [Project mapping](docs/usage.md#projects)

### Export limitations

Some generated images are listed in metadata without a corresponding file. Others lack enough information to identify the correct conversation branch. Interactive widgets, citations, model names and original filenames may also be incomplete. This project reads exports locally and cannot restore conversations into ChatGPT.

---

[Usage and troubleshooting](docs/usage.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

Created by **Yannic Fraebel**. Independent project, unaffiliated with OpenAI.
