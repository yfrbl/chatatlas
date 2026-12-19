# ChatAtlas on a server

This is a private release candidate. It has no official Umbrel listing.
Use one archive per trusted household or team. Everyone with access has the
same permissions, including reading old revisions and deleting chats or media.

## Docker on a personal computer

From this checkout run `docker compose up --build -d` and open
[localhost](http://127.0.0.1:8080/). The named volume stores the archive.
Use `docker compose logs web` to check startup and `docker compose stop` to stop.
Do not add a public port, tunnel, or LAN binding. Standalone has no login.
Use a trusted computer. All local users and services that can reach the
container can potentially read the data.

## Umbrel candidate

See the [packaging notes](../packaging/umbrel/README.md). Open the app via
Umbrel after installation and keep Require Umbrel login enabled. Only that
proxy is trusted to enforce access. Never expose port 8080 directly.
Use TLS for network imports. The service listens at the root of its own origin.

## Import

Select all ZIP parts together. Check the free space shown before starting.
The browser sends one streaming upload to the server. It is processed in
1 MiB blocks. Keep the tab open until the upload finishes. During conversion
the import page can reconnect to the worker after a reload. A disconnected
transfer must be selected again. Do not retry until you check the report.
The desktop picker and local project sync are disabled. The server uses
project information in the export and saved mappings.

An optional operator-managed alternative for large extracted exports is a
dedicated read-only bind mount at `/imports` with `CHATATLAS_INBOX=1`.
Use the server folder button. Only mount the intended trusted export, never
a home directory. Do not modify the source during processing. Browser
drag-and-drop and ZIP selection remain available. No host mount is enabled
in the default Umbrel package.

Limits per import are 16 GiB transferred, 100,000 entries, 32 GiB expanded
and 512 MiB per JSON file. The server checks estimated working space before
processing and reserves 256 MiB. Allow room for the previous archive, a copy,
expanded files, the index and Git. Available RAM must fit parsed JSON.
If the check fails, free storage or reduce the input. If the proxy rejects
a large request, use the inbox. Missing export parts may affect comparisons.

## Backup, restore and upgrade

Stop the service first. Save the whole private volume including hidden files
and keep an encrypted offline copy. Git alone excludes media and SQLite.
For standalone Compose, run these from the same directory and project.
Keep the backup directory outside the checkout. The runtime has no shell or
BusyBox tools. These commands use the bundled Python interpreter.

```sh
umask 077
docker compose stop
mkdir -p "$HOME/ChatAtlas-private"
docker compose run --rm -T --no-deps web python -c '
import sys, tarfile
with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as backup:
    backup.add("/data/archive", arcname="archive")
' > "$HOME/ChatAtlas-private/backup.tar"
docker compose start
```

To test recovery on a **fresh** volume, pick an unused Compose project name.
Extract only a trusted archive created above and never overwrite a live volume.

```sh
docker compose -p atlasrestore run --rm -T --no-deps web python -c '
import pathlib, sys, tarfile
if any(pathlib.Path("/data").iterdir()):
    sys.exit("Restore needs an empty volume")
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as backup:
    backup.extractall("/data", filter="data")
' < "$HOME/ChatAtlas-private/backup.tar"
docker compose -p atlasrestore run --rm -T --no-deps web chatatlas --archive /data/archive verify
```

On Umbrel restore the app data directory with the app stopped. Preserve UID
and GID 1000. Check the chat count, a prior version and media before use.
For an upgrade, stop, back up, rebuild and start with the same volume.
Rollback by restoring the matching backup and previous image. Do not use
`down -v` on a real archive. There is no schema conversion in this release.
A failed server import keeps the previous archive. Startup restores the
previous directory after an interrupted swap and removes incomplete staging.
Reserve /data for this application alone. An unhealthy service may indicate
a volume ownership issue, lock contention or a damaged archive.
