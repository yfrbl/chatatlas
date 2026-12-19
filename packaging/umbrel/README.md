# ChatAtlas on Umbrel · private candidate

No official listing or endorsement. The [request](submission.md) is a draft.
Check [current submission instructions](https://github.com/getumbrel/umbrel-apps#readme)
and [package rules](https://github.com/getumbrel/umbrel-apps/blob/master/.agents/skills/umbrel-package-app/SKILL.md)
before any submission. Do not publish this directory directly.

## Local verification

1. Build the image from the repository root. See [server operations](../../docs/server.md).
2. Run `python3 scripts/smoke-server.py chatatlas:1.0.0-rc.1 arm64 3000`
   and repeat with amd64. These checks use throwaway volumes and only synthetic data.
3. On a disposable umbrelOS device, create a local package directory named
   `chatatlas` with both YAML files and an empty data directory owned by 1000:1000.
   For offline testing replace the image field in this copy with the locally
   loaded image. Umbrel injects the app proxy image. Do not run that package
   as a standalone Compose file or publish the backend port.
4. Verify the app proxy resolves as `chatatlas_app_proxy_1`, preserves Host and
   supplies the external protocol. The web service rejects other source addresses.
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
`docker buildx imagetools inspect ghcr.io/yfrbl/chatatlas:1.0.0-rc.1`.
Use the digest of the registry index with both Linux platforms. Run `python3 scripts/prepare-umbrel.py DIGEST DESTINATION` for a verified local copy. In a separate
distribution copy replace the **entire** digest expression after @ with the
literal sha256 digest, retaining the release tag. The expression deliberately
blocks accidental use of the draft. Update versions together for the final
release. Replace submission with the actual PR URL if a PR is requested.
Only include the package YAMLs and data placeholder in the official app folder.
The store manages official icon and gallery files separately. The assets here
are synthetic samples for editorial review.
