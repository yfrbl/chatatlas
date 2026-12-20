# ChatAtlas 1.0.2 release checklist

Build from a clean source snapshot. Keep archives, credentials, private history and working files outside the distribution. Check the [license](LICENSE), [notices](NOTICE), image dependencies and security contact before distribution.

## Local verification

Run the CI matrix and manual release rehearsal. Both workflows are read-only. Verify the wheel and source package, check both Compose profiles and test import, repeat import, restart and restore with synthetic data on Linux ARM64 and AMD64. Scan each platform with a current Trivy database. Retain checksums and per-platform CycloneDX inventories.

## Registry handoff

The intended image is `ghcr.io/yfrbl/chatatlas:1.0.2` for `linux/arm64` and `linux/amd64`. Keep the source tag, package metadata and image version aligned. After separate approval and publication, verify anonymous pulls and record the actual registry index digest for both platforms. Never substitute a local image ID. The [Umbrel template](packaging/umbrel/README.md) requires that digest and separate store approval.

## Third-party materials

Check the installed wheel against NOTICE and retain the bundled htmx license. The Community License covers ChatAtlas only. Before distributing a container, inventory each platform separately, retain the applicable license texts and arrange access to corresponding source for covered binaries, including Git and the Alpine packages. Keep matching versions, patches and build instructions with the release records. A vulnerability report or an SBOM alone does not provide those materials.
