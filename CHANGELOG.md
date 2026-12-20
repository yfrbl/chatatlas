# ChatAtlas changelog

## 1.0.2 · Release candidate

- Import project folders and keep chats linked. Review name suggestions generated locally from chat titles.
- Browse monthly activity by year and compare model usage.
- Upload large ZIP files in parallel on a self-hosted server.
- Explore the English gallery with fictional data and reuse Markdown in other apps.

## 1.0.1 · Private candidate

- Explore a bilingual demo about working habits and reusing personal context in Markdown.

- Clear the archive from Settings after typing DELETE. Earlier desktop Git revisions remain. Server archives start a new history and retain the exclusion list.
- Reject outdated confirmations and leave the archive unchanged when a new import has changed the revision.

## 1.0.0 · Private candidate

- Use the ChatAtlas name and app ID for the Umbrel package.
- Localize author, licensing and server import labels in German and English.
- Verify a media-rich import on Umbrel Home through the signed-in web interface.

## 1.0.0-rc.2 · Private candidate

- Detect the Umbrel 2 host gateway without a fixed bridge IP or proxy container.
- Test the private dashboard icon, offline restore and in-place update on Umbrel Home.

## 1.0.0-rc.1 · Private candidate

- Guided first import in German and English, optional walkthrough for repeat imports.
- Server mode with proxy checks, disk preflight, background conversion, reloadable progress and recovery of interrupted swaps.
- Local Docker and draft Umbrel packaging for Linux ARM64 and AMD64.
- Author credits and proposed Community License for future releases.


### Fixed

- Show generated images outside collapsed tool logs and preserve image positions in multimodal replies.

### Added

- Local Flask viewer with Jinja templates, bundled HTMX navigation, live search suggestions and separate English and German translation catalogs.

- English and German viewer with browser language detection, a language switch and a CLI language option.

- The `chatatlas` command opens the same archive as `chatgpt-archive`. Both commands remain available.

- Codex tasks and search, activity and model statistics, backup storage history and exported model preferences.
- Export file browser with JSON tree, table, field descriptions and raw text.
- Conversation details, resolved model labels, matching-message navigation, pagination and a resizable sidebar.

- In-chat source cards, entity details, local media previews, table copying and code wrapping.

- Confirmed local deletion of chats and media with persistent reimport exclusions.

- Local ZIP, folder and conversation JSON imports with progress and a native macOS folder picker.
- Markdown conversations, original message trees, alternative branches and local Git history.
- Incremental imports, content-addressed media storage and an import comparison report.
- Full-text search, project navigation and optional local desktop metadata matching.
- Offline conversation viewer with code highlighting, math, images and PDF previews.
- Integrity checks and optional backups through a separately configured Restic repository.
- Read-only demo with fictional conversations and a CLI entry point.
