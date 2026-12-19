# ChatAtlas 1.0.1 · Private release review

**HOLD. No release, registry push, store submission or public repository change.**
The desktop CLI remains local. The server is a separate single-archive deployment.
This is a candidate for evaluation, not a production release.

## Verified locally

| Check | Result |
| --- | --- |
| Python | 63 unit and integration tests passed on macOS, Python 3.14 |
| Linux ARM64 | Native Docker, 3,000 synthetic chats, repeated import, unchanged Git HEAD, recreation and recovery into a second volume passed |
| Linux AMD64 | Same tests under Docker emulation on ARM64 passed |
| Recovery | Git fsck, media digest, SQLite integrity and chat IDs verified after restore |
| Browser | Echo mark and SVG favicon verified on six views in light or dark mode. Synthetic English server import resumed progress after reload and completed in Chrome |
| Proxy | Isolated Docker network, a simulated proxy peer received HTTP 200 and another peer HTTP 403. Unit checks cover mismatched origins and spoofed forwarding headers. |
| Packaging | Compose configuration checked with a local placeholder for Umbrel's injected service. Private Umbrel Home test on 2.0.1 passed RC1 to RC2 update, Echo dashboard rendering, authentication, direct peer rejection and chat persistence. An offline RC1 archive was restored separately and rendered correctly. The 1.0.0 install used the final app ID, a loopback image source and an embedded Echo icon. After updating to 1.0.1, the Settings action cleared all 2,610 synthetic chats and media. The empty archive passed verification. The device stayed on umbrelOS 2.0.1. |
| Privacy | Scanned reachable Git blobs, author records, candidate sources and store assets for email addresses, local identifiers, paths, credentials and URL tokens. Local OCR sampled 56 frames across 34 raster assets. No unexpected matches in the defined checks. This cannot prove absence of all private content. |

On an Umbrel Home, the signed-in browser imported 2,610 short synthetic
chats and 2,610 distinct PNG images (half with .dat file names). The ZIP
was 843,706,284 bytes. One run took 122.6 seconds from the import click to
completion, including 103.5 seconds for the upload request through Umbrel.
The search index contained all chat IDs. All library links and image types
matched the expected set. Twelve chat opens including image decoding took
275 ms at the median during concurrent validation. Network conditions and
the mix of short chats limit comparisons with other archives. Existing
desktop data and real user exports are outside the test set. The author name,
GitHub handle and GitHub noreply identity are intentional. The public links in
this candidate may not resolve until the project is public.

## Container security review

Local OCI index `sha256:84d586819275da25fadaa9d18f41b67cbe5dc0f9e7e84d6f9247d9c7d0cba976`.
This identifies the tested local build. Registry publication remains on hold.

Trivy 0.77.0 (database updated 2026-12-19 13:11 UTC) scanned OS and Python
packages in separate image exports. Both passed the HIGH/CRITICAL gate.
No findings at any severity were reported in either JSON report. Trivy
warned that Alpine 3.25 was absent from its end-of-life table. These results
do not establish lifecycle support or rule out unknown vulnerabilities.

| Platform | BusyBox, busybox-binsh and ssl_client | sqlite-libs |
| --- | --- | --- |
| ARM64 | Removed | 3.55.0-r0 |
| AMD64 | Removed | 3.54.1-r1 |

Removing the BusyBox packages resolves the three CVE-2026-124747 findings.
The SQLite upgrade addresses CVE-2026-119586. Stable Alpine 3.25 on ARM64
still offered only 3.54.1-r0. The Dockerfile prefers patched stable packages
and otherwise checks the SHA-256 and Alpine signature of one pinned ARM64
SQLite APK from edge. If that file disappears before stable catches up,
the build fails closed. Retire the fallback when the stable fix is available.
Rebuild and scan both platforms again before publication.

The runtime has no shell. Both images passed the Python-based health check,
backup stream, empty-volume restore and overwrite refusal. Follow the updated
[backup instructions](docs/server.md#backup-restore-and-upgrade).
Keep the CycloneDX inventories and Trivy JSON reports private.

## Licensing and publication gates

1. Confirm rights in the code, assets, dependencies and contributor terms.
   Previous MIT grants remain unaffected. The proposed [license](LICENSE)
   is a review draft. Obtain legal review, including employment-related
   rights, the Umbrel distribution exception and third-party notices.
   Preserve the earlier MIT text with copies to which it applies. Update
   the draft status in documentation, UI and metadata only after approval.
2. Run the separate [Umbrel device checklist](packaging/umbrel/README.md).
   Retest final registry packaging, HTTPS, signed-out access, storage
   ownership, device restart, large upload, backup, update and rollback.
   Confirm the proposed port is available. Single shared archive access
   must be acceptable for all permitted users. Never disable login.
3. Recheck the intended source snapshot and its history, contact route,
   issue settings, registry visibility and third-party redistribution
   obligations. The private source history is not the public release.
   Review the single-root private candidate bundle before any distribution.
4. Only after explicit release approval, select the final version, rebuild,
   scan and sign off the exact artifacts. A separate public source URL and
   real registry index digest must exist before a final package can use them.
   The manual workflow is verification-only. It cannot publish packages.
5. Only after explicit submission approval, check for duplicates and use the
   [official request form](https://github.com/getumbrel/umbrel-apps/issues/new?template=app-request.yml)
   with the [draft](packaging/umbrel/submission.md). Confirm compatibility
   with the proposed license. No PR or contact has been made.

## Rehearsal

Use a clean checkout. Run `uv sync --locked --extra server`, the test suite,
`uv build`, and `sh packaging/umbrel/verify-compose.sh`. With a multi-platform
builder, use `docker buildx build --pull --no-cache --platform linux/arm64,linux/amd64 --load -t chatatlas:1.0.1 .`.
Follow the two [smoke tests](packaging/umbrel/README.md) with synthetic data.
For each architecture export the image using `docker image save --platform linux/ARCH -o image.tar chatatlas:1.0.1` outside the checkout.
Run Trivy offline against the tar with an updated database, producing
CycloneDX and JSON reports. Keep private reports out of the release repository.
The [store gallery](packaging/umbrel/assets/) contains only fictional examples.
