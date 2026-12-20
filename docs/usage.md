# Using ChatAtlas

[Overview](../README.md) · [Deutsch](README.de.md)

## Choose a location

Pick a private, empty directory or an existing archive created by this tool. Set the same path for each command. For example, on a POSIX shell you can define a function for one account.

```sh
personal_archive() {
  chatatlas --archive "$HOME/Archives/personal" "$@"
}
personal_archive inspect "$HOME/Downloads/export.zip"
personal_archive import "$HOME/Downloads/export.zip"
personal_archive stats
personal_archive verify
personal_archive serve
```

Stop the viewer with Ctrl+C before using another command on the same archive. The web importer remains available while the viewer runs.

## Repeat imports

Reimport a complete export to the same location. The importer recognizes unchanged files by filesystem metadata and avoids rendering unchanged conversations. A newly packaged ZIP still requires reading and checking its contents. Attachments are shared by content hash. Only changed tracked files cause an archive commit.

**Import report** compares the latest two successful imports. Chat changes compare normalized JSON. File changes compare paths and content. Project assignments from the local app are reported separately. An absent conversation stays readable. The local comparison cache lives in `.git/chatgpt-import.json`. If unavailable, the current catalog is the starting point.

## Projects

Under **Projects → Project names**, choose **Download names** in the Mac viewer.
Keep this file private. It contains project IDs and names only. On Umbrel,
choose **Open names file** in the same view. Only matching blank fields are
filled in. Review the suggestions, use recent chat titles to identify other
projects and choose **Save names**. Saved names survive later imports.
Expand **Named projects** to edit them.

ChatAtlas groups chats by `conversation_template_id` when it starts with `g-p-`. Other template IDs can identify custom GPTs. The next import also checks previously unassigned chats in older archives. If no project name is available, the project ID appears in the sidebar.

The export may omit project names and memberships. During preview and import, the tool can read `.codex-global-state.sqlite` and `sqlite/codex.db` under `$CODEX_HOME` or `~/.codex`. It matches IDs and requires an unambiguous account. Explicit export IDs take precedence. Cache data may be stale or incomplete. Previously known links survive missing rows. There is no background job.

To use only export and saved archive data for a session, run

```sh
CHATGPT_ARCHIVE_APP_SYNC=0 chatatlas serve
```

To add known memberships, save a mapping **outside the checkout**. Replace the illustrative IDs below with actual IDs. Use one project per conversation.

```json
{
  "project-1": {
    "name": "Field notes",
    "ids": ["conversation-1", "conversation-2"]
  }
}
```

With the viewer stopped, run `chatatlas projects /path/to/mapping.json`. The command updates the archive index, project metadata and Markdown headers. It creates a local archive commit if those files changed.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No conversations found | Select the directory containing the conversation JSON files. HTML alone is insufficient. |
| Slow transfer | On macOS use the native folder button. Browser uploads are temporarily copied on the same machine. Cloud-backed files may have to download first. |
| Unavailable attachment | Check all ZIP parts and original export files. An unknown binary may keep its `.dat` extension. |
| No FTS5 module | Use a Python build with SQLite FTS5 support. |
| Archive in use | Close the other viewer or wait for the import to finish. |
| Git reports local changes | Back up the entire archive and inspect `git status` in it before retrying. Do not discard changes blindly. |

## Storage and recovery

Keep the original ZIPs and a separate copy of the complete archive. To use the optional Restic command, install Restic and configure an initialized repository and credentials separately. Run `chatatlas backup` only after checking the destination. The command verifies the archive and calls `restic backup` with its directory. Restore to a new directory and use `chatatlas --archive PATH verify` before replacing a working copy.

## Delete a chat or media file

Open a conversation and click the trash icon in its header, or open **Library** and click **Delete** on a file. Check the name in the confirmation dialog before choosing **Delete permanently**.

- Deleting a chat removes all branches, the current chat directory and search entries. Its media stay in the library. Later exports with the same conversation ID are skipped.
- Deleting media removes the local file and its links across chats. The archive excludes the SHA-256 digest and known export file IDs. Identical bytes under a new filename are skipped. A modified file with a new ID counts as a new item.
- The exclusion list is part of the archive manifest. Keep using the same archive directory. A new archive or an older restored manifest will not know about later exclusions.

This is local archive deletion. It leaves ChatGPT, source exports, old Git commits and separate backups untouched. Raw message JSON and export metadata may still reference a deleted file. It is not secure erasure.
