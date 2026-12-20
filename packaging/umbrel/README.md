# ChatAtlas on Umbrel · private candidate

No official listing or endorsement. The [request](submission.md) is a draft.
Check [current submission instructions](https://github.com/getumbrel/umbrel-apps#readme)
and [package rules](https://github.com/getumbrel/umbrel-apps/blob/master/.agents/skills/umbrel-package-app/SKILL.md)
before any submission. Do not publish this directory directly.

## Local verification

1. Build the image from the repository root. See [server operations](../../docs/server.md).
2. Run `python3 scripts/smoke-server.py chatatlas:1.0.2 arm64 3000`
   and repeat with amd64. These checks use throwaway volumes and only synthetic data.
3. On a disposable umbrelOS 2.x device, stage the two YAML files and a data
   directory owned by 1000:1000 in the local store. Umbrel pulls the image
   during installation and update. For a private rehearsal use a loopback
   registry serving the verified local manifest by digest. Embed the Echo SVG
   as a base64 data URI in the private manifest's icon field only. Keep the
   official manifest free of private icon overrides.
4. Umbrel 2 runs its app gateway on the host. The server reads the single
   IPv4 default gateway from the container routing table at startup. Missing or
   ambiguous gateways abort startup. Keep the default Umbrel network, never
   publish the backend port and restrict host access to trusted administrators.
   Confirm that the gateway preserves Host and supplies the external protocol.
   Test the login redirect while signed out and imports over HTTP and HTTPS with
   a test account. Keep Require Umbrel login enabled. No individual app accounts
   exist. Limit access to trusted users of this single shared archive.
5. Check port 33877 against the current app catalog and installed services.
   Test installation, interrupted imports, deletion, upgrade, backup and restore.
   Verify exports large enough to exercise proxy timeouts. Review CPU and disk use.
   No access to shared storage is requested. The optional standalone inbox is off.

## After separate approvals only

Confirm the license with counsel and Umbrel. Use the official request form
first. Do not submit a package PR unless appropriate under the current rules.
For an approved package, check the exact public image index using
`docker buildx imagetools inspect ghcr.io/yfrbl/chatatlas:1.0.2`.
Use the digest of the registry index with both Linux platforms. Run `python3 scripts/prepare-umbrel.py DIGEST DESTINATION` for a verified local copy. In a separate
distribution copy replace the **entire** digest expression after @ with the
literal sha256 digest, retaining the release tag. The expression deliberately
blocks accidental use of the draft. Update versions together for the final
release. Replace submission with the actual PR URL if a PR is requested.
Only include the package YAMLs and data placeholder in the official app folder.
The store manages official icon and gallery files separately. The assets here
are synthetic samples for editorial review.

## Persistent storage

Umbrel mounts `${APP_DATA_DIR}/data` at `/data`. The archive lives at
`/data/archive`. On the tested Umbrel Home layout the host path is
`/home/umbrel/umbrel/app-data/chatatlas/data/archive`. Keep the same app ID
across updates. Back up the archive separately before uninstalling.
