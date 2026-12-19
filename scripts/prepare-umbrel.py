"""Render a local package copy after verifying a previously approved registry digest."""

import argparse
import json
import re
import subprocess
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "packaging" / "umbrel"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("digest")
parser.add_argument("destination", type=Path)
args = parser.parse_args()
if not re.fullmatch("sha256:[0-9a-f]{64}", args.digest):
    parser.error("Provide the approved multi-platform index digest")
template = (source / "docker-compose.yml").read_text()
image = template.split("image: ", 1)[1].split("@", 1)[0]
index = json.loads(
    subprocess.check_output(
        [
            "docker",
            "buildx",
            "imagetools",
            "inspect",
            "--raw",
            image + "@" + args.digest,
        ]
    )
)
platforms = {
    (p.get("os"), p.get("architecture"))
    for m in index.get("manifests", [])
    if (p := m.get("platform"))
}
if not {("linux", "amd64"), ("linux", "arm64")} <= platforms:
    parser.error("Both architectures must be present in this index")
tag = json.loads(
    subprocess.check_output(
        [
            "docker",
            "buildx",
            "imagetools",
            "inspect",
            image,
            "--format",
            "{{json .Manifest}}",
        ]
    )
)
if tag.get("digest") != args.digest:
    parser.error("The tag and digest differ")
target = args.destination / "chatatlas"
target.mkdir(parents=True, exist_ok=False)
(target / "data").mkdir()
(target / "data" / ".gitkeep").touch()
(target / "umbrel-app.yml").write_bytes((source / "umbrel-app.yml").read_bytes())
(target / "docker-compose.yml").write_text(
    re.sub(r"\$\{CHATATLAS_DIGEST:[^}]+\}", args.digest, template)
)
