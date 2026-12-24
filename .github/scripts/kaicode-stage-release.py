"""Select existing PR artifacts whose merge tree matches the current kaicode commit."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = "KairosCL/KaiCode"
VERSION = re.compile(r"([0-9]+\.[0-9]+\.[0-9]+)-kaicode\.g([0-9a-f]{12})")
WORKFLOWS = {
    ".github/workflows/kaicode-linux-appimage.yml": {
        "KaiCode-linux-x64": "KaiCode-x86_64.AppImage",
    },
    ".github/workflows/kaicode-macos-dmg.yml": {
        "KaiCode-dmg-darwin-arm64": "KaiCode-{}-arm64.dmg",
    },
    ".github/workflows/kaicode-cli.yml": {
        "KaiCode-cli-linux-x64": "t3-{}-linux-x64.tar.gz",
        "KaiCode-cli-darwin-arm64": "t3-{}-darwin-arm64.tar.gz",
    },
}


def api(path, out=subprocess.PIPE):
    response = subprocess.run(
        ["gh", "api", f"repos/{REPO}/{path}"], stdout=out, stderr=subprocess.DEVNULL, check=True
    )
    if out == subprocess.PIPE:
        return json.loads(response.stdout)


def candidate_head(version, target):
    match = VERSION.fullmatch(version)
    if not match:
        raise ValueError("Expected a version like 0.1.17-kaicode.g0123456789ab")
    candidate = api(f"commits/{match[2]}")
    if (not candidate["sha"].startswith(match[2]) or len(candidate["parents"]) != 2
            or candidate["commit"]["tree"]["sha"] != target["commit"]["tree"]["sha"]
            or candidate["parents"] != target["parents"]):
        raise ValueError("Candidate must match the merged tree and parents of kaicode HEAD")
    return candidate["parents"][1]["sha"]


def select_assets(run, head, artifacts, version):
    outputs = WORKFLOWS.get(run["path"])
    if (not outputs or run["event"] != "pull_request" or run["conclusion"] != "success"
            or run["head_repository"]["full_name"] != REPO or run["head_sha"] != head):
        raise ValueError("Expected a successful KaiCode build for the merged PR head")
    if len(artifacts) != len(outputs) or {a["name"] for a in artifacts} != set(outputs):
        raise ValueError("Missing, duplicated or unexpected build artifact")
    if any(a["expired"] or not re.fullmatch(r"sha256:[0-9a-f]{64}", a.get("digest") or "")
           for a in artifacts):
        raise ValueError("Expired artifact or missing GitHub digest")
    return [(outputs[a["name"]].format(version), a) for a in artifacts]


def unpack(stream, digest, destination):
    stream.seek(0)
    if "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() != digest:
        raise ValueError("GitHub artifact digest mismatch")
    with zipfile.ZipFile(stream) as archive:
        entries = archive.infolist()
        if len(entries) != 1:
            raise ValueError("Expected one file per build artifact")
        entry = entries[0]
        if (entry.orig_filename != destination.name or not 0 < entry.file_size < 2**31
                or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise ValueError("Invalid package name, type or size")
        with archive.open(entry) as src, destination.open("xb") as out:
            shutil.copyfileobj(src, out)


def main(directory):
    version = os.environ["VERSION"]
    runs = [value.strip() for value in os.environ["BUILD_RUNS"].split(",")]
    if not 1 <= len(runs) <= 3 or not all(re.fullmatch(r"[1-9][0-9]{0,19}", i) for i in runs):
        raise ValueError("Specify one to three comma-separated workflow run IDs")
    target = api("commits/kaicode")
    if target["sha"] != os.environ["GITHUB_SHA"]:
        raise ValueError("kaicode moved after dispatch")
    head = candidate_head(version, target)
    selected = {}
    for run_id in runs:
        path = f"actions/runs/{run_id}"
        run = api(path)
        artifacts = api(path + "/artifacts")["artifacts"]
        for filename, artifact in select_assets(run, head, artifacts, version):
            if filename in selected:
                raise ValueError("Multiple builds for the same platform")
            selected[filename] = artifact
    directory.mkdir()
    for filename, artifact in selected.items():
        with tempfile.TemporaryFile() as stream:
            api(f"actions/artifacts/{int(artifact['id'])}/zip", stream)
            unpack(stream, artifact["digest"], directory / filename)
        print(f"Verified archive for {filename}")


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except (subprocess.CalledProcessError, zipfile.BadZipFile, KeyError, TypeError):
        sys.exit("Cannot verify build metadata or download the selected archives")
