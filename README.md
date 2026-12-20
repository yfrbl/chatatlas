<div align="center">

<img src="docs/images/chatatlas.svg" width="72" height="72" alt="">

# ChatAtlas

**Take your knowledge home.**

**A backup app for ChatGPT.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![macOS and Linux](https://img.shields.io/badge/macOS_%C2%B7_Linux-24292f)](#quick-start)
[Local Markdown](#why-chatatlas)
[Community License 1.0](LICENSE)

[Try the demo](#quick-start) · [Compare with the export](#what-changes-after-your-second-export) · [Import](#import-your-first-backup) · [Privacy & Security](#privacy--security) · [Deutsch](docs/README.de.md)

</div>

## Why ChatAtlas?

You back up your photos. Your documents. Your memories. What about years of conversations with AI?

ChatAtlas turns your ChatGPT exports into a private, local archive of readable Markdown files. Keep your conversations, preserve their history and reuse your knowledge wherever you want.

**Your data. Your storage. Your choice.**

[![ChatAtlas launch video](docs/images/launch.png)](https://chatatlas.yfio.dev/#demo)

- **Own your AI history.** Read imported conversations even if you lose access to your account.
- **Keep it on your own hardware.** Choose where your archive lives.
- **Take it anywhere with Markdown.** Open a conversation in your editor or share selected files with an agent you trust.
- **Preserve earlier versions.** Revisit changes across imports.
- **Find what matters.** Search across your saved conversations.

ChatAtlas only saves what you import. Export regularly while you have access and keep a separate backup of your archive.

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/archive-dark.png">
  <img width="100%" src="docs/images/en/archive-light.png" alt="How I work, a fictional conversation about keeping Fridays free for family.">
</picture>

<sub>Synthetic archive with 2,610 chats and 40 projects. The viewer supports English and German. Your conversations keep their original language.</sub>

</div>

## Quick start

ChatAtlas follows your browser’s language preference. Switch between **English** and **Deutsch** on the import page or at the bottom of the sidebar. A local cookie saves your choice. For English terminal output, use `chatatlas --lang en` before the subcommand, for example `chatatlas --lang en verify`.

With [uv](https://docs.astral.sh/uv/) and Git 2.28+ installed, download or clone this repository and run the following command from its root.

```sh
uv run --locked chatatlas --lang en demo
```

Open the local URL printed in your terminal. Press <kbd>⌘</kbd> + <kbd>K</kbd> or <kbd>Ctrl</kbd> + <kbd>K</kbd> and search for **Fridays**. The demo includes ten fictional chats and a Codex task. It runs in a temporary directory with imports and desktop metadata access disabled. Press <kbd>Ctrl</kbd> + <kbd>C</kbd> to close it and remove the demo archive.

### From a project to a Markdown file

| Keep related chats together | Reuse a conversation in your editor |
| --- | --- |
| [![Work routines project](docs/images/en/projects.png)](docs/images/en/projects.png) | [![A short Markdown conversation in VS Code](docs/images/en/code.webp)](docs/images/en/code.webp) |

[Browse all 17 English examples](docs/images/en/README.md)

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

### Download one conversation

Open a chat and select the download icon to the right of its title. **Download chat as Markdown** saves the displayed conversation, including the selected revision or alternative, as a single `.md` file. Attachments stay in the archive. Review the file before sharing it with another tool.

### Revisit an earlier answer

Open **History** on a chat that changed between imports. Choose a dated revision to read the earlier answer, then return to the current conversation. For example, you can compare two drafts of a team handoff.

### Find the message you remember

Search by a phrase from the answer, even if it never appeared in the title. Open a result to jump to the highlighted message. The arrows move between matching messages, including across pages in long conversations.

### Explore your archive

[Browse a sample project folder](docs/images/en/projects.png) to see how related conversations stay together. If the export includes a project ID without its name, you can name the folder under **Project names**.

| Activity and models | Codex sessions |
| --- | --- |
| [![Activity heatmap and monthly chat counts](docs/images/en/overview.png)](docs/images/en/overview.png) | [![A Codex task showing its prompt, Python reply and branch](docs/images/en/codex.png)](docs/images/en/codex.png) |
| Filter by year, compare projects and see which model answered when the export records an Auto resolution. | Search tasks across numbered Codex files. Read prompts, replies, code changes and branch details when available. |

- **Chat reader** — Browse projects and archived chats. Copy code and tables, read formulas, inspect citations and expand images.
- **Media library** — Filter images, PDFs, audio and video. Recover many `.dat` filenames and extensions from metadata and file signatures.
- **Export explorer** — Inspect JSON as a tree, table or raw text. Look up field descriptions and review exported model preferences.
- **Backup history** — See how much space deduplicated file objects occupied at each saved revision.

## Docker and Umbrel

**ChatAtlas 1.0.2 · Docker** Run `docker compose up --build -d`
from this checkout and open [localhost](http://127.0.0.1:8080/).
The local Docker profile is for a trusted computer. It has no login.
Server imports send the export to the host. Anyone with access shares the archive.
See [backup and recovery](docs/server.md) and [Umbrel packaging](packaging/umbrel/README.md).
The Umbrel submission has not been sent.

Created by **Yannic Fraebel**. The [Community License](LICENSE)
covers personal and internal business use. See [commercial permissions](COMMERCIAL-LICENSE.md).
Hosting for third parties and resale require written permission.

## Import your first backup

Install the CLI from your checkout and start the local viewer.

```sh
uv tool install .
chatatlas serve
```

The original `chatgpt-archive` command still works. Both commands use the same archive directory.

| Start with a new archive | Check a multipart export |
| --- | --- |
| ![First-run guide with a shortcut for existing backups](docs/images/welcome-en.png) | ![Selection of two ZIP parts with a numbering check](docs/images/select-en.png) |

1. **Open the printed URL.** The server listens on `127.0.0.1`. The first import walks you through requesting a ChatGPT export. Choose **I already have a backup** to skip ahead.
2. **Select the complete export.** Drag in all ZIP parts together or use **Select files**. For an extracted export on macOS, **Select folder** reads directly from disk. Standalone `conversations.json` files lack media attachments.
3. **Review the selection.** ChatAtlas checks names, sizes and recognizable numbering gaps locally. For standard ZIPs it reads the central directory in your browser. ZIP64 and large directories may need to wait until import. A clean numbering check cannot guarantee a complete export.
4. **Start import** to process the data. The estimate applies to the current phase. Review the counts and open **Import report** to investigate changes or missing references.
5. **Use the same archive directory next time.** Subsequent imports open the file picker page directly. Choose **Guide** to revisit the walkthrough. Chats absent from a later export stay in your archive unless explicitly deleted.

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

In desktop mode Flask serves a single archive on the loopback interface. Jinja renders conversations and HTMX updates navigation and search suggestions. Scripts, styles and translations ship with the Python package. No CDN or Node.js runtime is required. Existing archives open in place.

See [viewer architecture](CONTRIBUTING.md#viewer-architecture) for implementation details.

## Privacy & Security

- **Desktop** runs on your computer. Imports do not send conversations to an AI service. To skip matching project metadata against local desktop app databases, set `CHATGPT_ARCHIVE_APP_SYNC=0`.
- **Server** uploads go to the host you choose. Everyone with access can read, import and delete data in the shared archive. Keep the standalone port on loopback and require authentication at the proxy.
- **Markdown** is portable. Check attachments and remote image links before opening files in another tool. Only share the context you intend to disclose.

Read the [security policy](SECURITY.md) for trust boundaries and private reporting.

### Backup and recovery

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
- **Settings → Delete all chats and media** requires typing `DELETE`. It clears the entire shared archive, including projects, export files and the search index. Server deployments also discard the previous Git history. Desktop archives retain earlier Git revisions. The exclusion list persists on both platforms. Separate backups and original exports remain untouched.
- **Single-item deletion** excludes matching chat IDs and media from later imports into the same archive. Original exports, previous Git revisions and separate backups remain intact. [Deletion behavior](docs/usage.md#delete-a-chat-or-media-file)
- **Project matching** can use local metadata under `$CODEX_HOME` or `~/.codex`. Set `CHATGPT_ARCHIVE_APP_SYNC=0` to skip it. [Project mapping](docs/usage.md#projects)

### Export limitations

Some generated images are listed in metadata without a corresponding file. Others lack enough information to identify the correct conversation branch. Interactive widgets, citations, model names and original filenames may also be incomplete. This project reads exports locally and cannot restore conversations into ChatGPT.

---

[Usage and troubleshooting](docs/usage.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [License](LICENSE)

Created by **Yannic Fraebel**. Independent project, unaffiliated with OpenAI.
