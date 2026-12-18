# Security and privacy in ChatAtlas

## Reporting a vulnerability

Please use **Security → Report a vulnerability** on GitHub if private reporting is available. If it is unavailable, ask the maintainer for a private channel without disclosing details. Do not post exploit details, private exports, authentication data, local paths, archive URLs or unredacted logs in a public issue.

Include the version, platform, impact and a minimal reproduction with invented data. Security fixes target the current main branch.

## Trust boundaries

- Use exports you trust. Imports may require substantial temporary disk space. The importer has no general protection against decompression bombs.
- Treat the archive as sensitive plaintext. It includes hidden message data, old revisions, original file bytes, project names and a search index. The archive Git repository is separate from this source repository.
- Use only a directory you control. Never run archive commands against a third-party checkout or an untrusted Git configuration.
- The browser server binds to loopback and uses a random session URL. Anyone with local access and that URL may be able to read the archive. Do not expose it through proxies or tunnels. Stop the viewer when finished.
- Desktop metadata matching reads two local databases during import or preview. To disable it, set `CHATGPT_ARCHIVE_APP_SYNC=0`. The demo never needs the desktop cache.
- Markdown opened in other apps may load remote images. Links and downloaded files can point to untrusted content. Inspect them before opening.
- Dependency installation and optional Restic backups may use the network. The import process does not send the export to an AI service.

A successful integrity check confirms consistency of stored data. It cannot establish that the original export was complete or authentic.
