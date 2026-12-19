# ChatAtlas 1.0.0-rc.1 · Private release review

**HOLD. No release, registry push, store submission or public repository change.**
The desktop CLI remains local. The server is a separate single-archive deployment.
This is a candidate for evaluation, not a production release.

## Verified locally

| Check | Result |
| --- | --- |
| Python | 59 unit and integration tests passed on macOS, Python 3.14 |
| Linux ARM64 | Native Docker, 3,000 synthetic chats, repeated import, unchanged Git HEAD, recreation and recovery into a second volume passed |
| Linux AMD64 | Same tests under Docker emulation on ARM64 passed |
| Recovery | Git fsck, media digest, SQLite integrity and chat IDs verified after restore |
| Browser | Echo mark and SVG favicon verified on six views in light or dark mode. Synthetic English server import resumed progress after reload and completed in Chrome |
| Proxy | Isolated Docker network, a simulated proxy peer received HTTP 200 and another peer HTTP 403. Unit checks cover mismatched origins and spoofed forwarding headers. |
| Packaging | Compose configuration checked with a local placeholder for Umbrel's injected service. No live Umbrel installation. |
| Privacy | Scanned reachable Git blobs, author records, candidate sources and store assets for email addresses, local identifiers, paths, credentials and URL tokens. Local OCR sampled 56 frames across 34 raster assets. No unexpected matches in the defined checks. This cannot prove absence of all private content. |

The large-count test uses short fictional chats and a small attachment. It does
not benchmark a multi-gigabyte upload through a real Umbrel proxy. Existing
desktop data and real user exports are outside the test set. The author name,
GitHub handle and GitHub noreply identity are intentional. The public links in
this candidate may not resolve until the project is public.

## Security hold

Local OCI index `sha256:fdf8556663b6a75c2b0346362e516ba6b8f31779a747c8911085fb4d6474f7f1`.
This identifies the tested local build, not a public registry artifact.

Trivy 0.77.0 reported no findings in the AMD64 scan. On ARM64 it reported
0 critical, 4 high, 6 medium and 3 low package findings. High findings:

| Advisory | Installed | Minimum fix reported by scanner |
| --- | --- | --- |
| CVE-2026-124747 | busybox, busybox-binsh and ssl_client 1.38.0-r9 | 1.38.0-r12 |
| CVE-2026-119586 | sqlite-libs 3.54.1-r0 | 3.54.1-r1 |

The available signed Alpine 3.25 ARM64 package indexes did not offer these
updates during the test. The scanner also warned its EOL table lacked Alpine
3.25. Refresh the index and scanner database, rebuild without cached system
packages, verify both platforms and reassess all remaining findings. Do not
bypass the high/critical gate. See the private CycloneDX and Trivy JSON reports.
Re-run the same tests after each image change.

## Licensing and publication gates

1. Confirm rights in the code, assets, dependencies and contributor terms.
   Previous MIT grants remain unaffected. The proposed [license](LICENSE)
   is a review draft. Obtain legal review, including employment-related
   rights, the Umbrel distribution exception and third-party notices.
   Preserve the earlier MIT text with copies to which it applies. Update
   the draft status in documentation, UI and metadata only after approval.
2. Run the separate [Umbrel device checklist](packaging/umbrel/README.md).
   Confirm proxy naming, client Host and scheme, signed-out access, storage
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
builder, use `docker buildx build --pull --no-cache --platform linux/arm64,linux/amd64 --load -t chatatlas:1.0.0-rc.1 .`.
Follow the two [smoke tests](packaging/umbrel/README.md) with synthetic data.
For each architecture export the image using `docker image save --platform linux/ARCH -o image.tar chatatlas:1.0.0-rc.1` outside the checkout.
Run Trivy offline against the tar with an updated database, producing
CycloneDX and JSON reports. Keep private reports out of the release repository.
The [store gallery](packaging/umbrel/assets/) contains only fictional examples.
