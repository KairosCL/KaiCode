"""Merge a stable T3 release and settle the conflicts that have only one answer.

    python3 .github/scripts/kaicode-upstream-sync.py vX.Y.Z

The merge stays uncommitted. Conflicts that need a decision are listed and left alone.
"""

import json
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

UPSTREAM = "https://github.com/pingdotgg/t3code.git"
WORKFLOWS = ".github/workflows/"


def git(*args):
    return subprocess.check_output(["git", *args], text=True)


def paths(*args):
    return [path for path in git(*args, "-z").split("\0") if path]


def entries(text):
    """Map each key to its exact text, so merged catalogs keep the generator's format."""
    lines = text.splitlines()
    if not lines or lines[0] != "{" or lines[-1] != "}":
        raise ValueError("Unexpected catalog layout")
    blocks = []
    for line in lines[1:-1]:
        if re.match(r'  "', line):
            blocks.append([])
        blocks[-1].append(line)
    found = {}
    for block in blocks:
        raw = "\n".join(block).removesuffix(",")
        (key,) = json.loads("{" + raw + "}")
        if key in found:
            raise ValueError(f"Duplicate catalog key {key}")
        found[key] = raw
    return found


def merge_catalog(base, ours, theirs):
    """Three-way merge by key. Returns None when both sides changed the same translation."""
    base, ours, theirs = entries(base), entries(ours), entries(theirs)
    merged = []
    for key in [*theirs, *(key for key in ours if key not in theirs)]:
        old, mine, new = base.get(key), ours.get(key), theirs.get(key)
        if mine == new or mine == old:
            value = new
        elif new == old:
            value = mine
        elif mine is None or new is None:
            # Removed on one side, edited on the other. The generator drops it if it is unused.
            value = mine or new
        else:
            return None
        if value is not None:
            merged.append(value)
    text = "{\n" + ",\n".join(merged) + "\n}\n"
    json.loads(text)
    return text


def catalog_driver(base, ours, theirs):
    try:
        text = merge_catalog(*(Path(path).read_text("utf-8") for path in (base, ours, theirs)))
    except ValueError as error:
        print(f"Falling back to a line merge: {error}", file=sys.stderr)
        text = None
    if text is None:
        return min(subprocess.run(["git", "merge-file", ours, base, theirs]).returncode, 1)
    Path(ours).write_text(text, "utf-8")
    return 0


def sync(target):
    if git("status", "--porcelain"):
        raise SystemExit("Commit or move your changes first. The merge needs a clean checkout.")
    script = Path(__file__).resolve()
    driver = f"{shlex.quote(sys.executable)} -B {shlex.quote(str(script))} --catalog %O %A %B"
    with tempfile.TemporaryDirectory() as directory:
        attributes = Path(directory, "attributes")
        attributes.write_text("apps/*/src/i18n/translations/*.json merge=kaicode-catalog\n")
        subprocess.run([
            "git", "-c", f"core.attributesFile={attributes}",
            "-c", f"merge.kaicode-catalog.driver={driver}",
            "merge", "--no-ff", "--no-commit", target,
        ], stdout=subprocess.DEVNULL)
    merging = subprocess.run(["git", "rev-parse", "--quiet", "--verify", "MERGE_HEAD"],
                             stdout=subprocess.DEVNULL).returncode == 0
    if not merging:
        raise SystemExit("Git did not start a merge. The release may already be integrated.")

    stages = {}
    for line in paths("ls-files", "--unmerged"):
        info, path = line.split("\t", 1)
        stages.setdefault(path, set()).add(info.split()[2])
    deleted = [p for p, found in stages.items() if p.startswith(".github/") and found == {"1", "3"}]
    kept = set(paths("ls-tree", "-r", "--name-only", "HEAD", WORKFLOWS))
    added = [p for p in paths("ls-files", "--cached", WORKFLOWS) if p not in kept | set(stages)]
    if deleted or added:
        git("rm", "--quiet", "--force", "--sparse", "--", *deleted, *added)
    return deleted, added, sorted(set(stages) - set(deleted))


def main(tag):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise SystemExit("Expected a stable T3 tag in vX.Y.Z format")
    ref = f"refs/upstream-releases/{tag}"
    subprocess.run([
        "git", "fetch", "--no-tags", "--filter=blob:none", UPSTREAM, f"+refs/tags/{tag}:{ref}",
    ], check=True)
    deleted, added, remaining = sync(ref)
    for title, found in [
        ("Kept deleted, T3 changed them", deleted),
        ("Removed new T3 workflows", added),
        ("Conflicts to resolve by hand", remaining),
    ]:
        print(f"\n{title} ({len(found)})", *found, sep="\n  ")
    print("\nThen run `vp i` and `vp run i18n:generate` in apps/web, apps/mobile and apps/desktop.")
    print("Review the diff before committing the merge.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--catalog"]:
        sys.exit(catalog_driver(*sys.argv[2:]))
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
