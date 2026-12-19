"""Start isolated throwaway containers with synthetic data. Never use a real volume."""

import io
import json
import secrets
import subprocess
import sys
import time
import zipfile
from urllib.request import Request, urlopen

image = sys.argv[1]
arch = sys.argv[2]
count = int(sys.argv[3])
name = "chatatlas-check-" + secrets.token_hex(5)
volume = name + "-data"
backup = name + "-restore"


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def run(disk):
    docker(
        "run",
        "-d",
        "--name",
        name,
        "--platform",
        "linux/" + arch,
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "-p",
        "127.0.0.1::8080",
        "-v",
        disk + ":/data",
        image,
    )
    url = "http://" + docker("port", name, "8080/tcp")
    for _ in range(60):
        try:
            with urlopen(url + "/healthz", timeout=2) as res:
                assert json.load(res)["status"] == "ok"
                return url
        except OSError:
            time.sleep(0.5)
    print(docker("logs", name)[-500:])
    raise RuntimeError("startup failed")


def get(path):
    with urlopen(url + path, timeout=20) as res:
        return res.read()


def load():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "conversations.json",
            json.dumps(
                [
                    {
                        "id": str(i),
                        "title": "SyntheticAtlas" + str(i),
                        "mapping": {
                            "a": {
                                "message": {
                                    "author": {"role": "user"},
                                    "content": {"parts": ["Example " + str(i)]},
                                }
                            }
                        },
                    }
                    for i in range(count)
                ]
            ),
        )
        z.writestr("media.dat", b"example image")
    body = buf.getvalue()
    req = Request(
        url + "/import",
        body,
        headers={"Origin": url, "X-Export-Sizes": json.dumps([len(body)])},
    )
    with urlopen(req, timeout=60) as res:
        assert res.status == 202
    start = time.monotonic()
    while time.monotonic() - start < 600:
        state = json.loads(get("/progress"))
        if not state["running"]:
            assert not state.get("error"), state.get("error")
            assert state["result"]["count"] == count
            print(
                arch, count, round(time.monotonic() - start, 1), "seconds", flush=True
            )
            return
        time.sleep(0.3)
    raise RuntimeError("import timed out")


def check():
    assert b"SyntheticAtlas0" in get("/?id=0")
    assert b"Yannic Fraebel" in get("/?settings=1")
    docker("exec", name, "chatatlas", "--archive", "/data/archive", "verify")
    return docker("exec", name, "git", "-C", "/data/archive", "rev-parse", "HEAD")


try:
    url = run(volume)
    assert b'data-guided="yes"' in get("/")
    load()
    sha = check()
    load()
    assert sha == check()
    assert "SyntheticAtlas" not in docker("logs", name)
    docker("stop", name)
    docker("rm", name)
    url = run(volume)
    assert check() == sha
    docker("stop", name)
    docker("rm", name)
    docker(
        "run",
        "--rm",
        "--platform",
        "linux/" + arch,
        "-v",
        volume + ":/from:ro",
        "-v",
        backup + ":/data",
        image,
        "python",
        "-c",
        "import shutil; shutil.copytree('/from/archive', '/data/archive')",
    )
    url = run(backup)
    assert check() == sha
    print(arch, "PASS import, repeat, restart, restore, verify")
finally:
    subprocess.run(["docker", "rm", "-f", name], check=False)
    for disk in (volume, backup):
        subprocess.run(["docker", "volume", "rm", disk], check=False)
