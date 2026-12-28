"""Inspect release inputs without starting a packaged app or logging matched data."""

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

# Public examples in T3's connection UI, Chromium licenses and proxy documentation.
EXAMPLES = {
    b"box.example.ts.net", b"gateway.example.ts.net", b"hub.example.ts.net",
    b"machine.tailnet.ts.net", b"http://proxy.internal", b"https://source.corp",
    b"http://192.168.1.24", b"https://my.local",
    b'CLIENT_SECRET:"client_secret',  # OAuth field name in the bundled client
}
# The same public JWT example occurs in both Electron packages.
EXAMPLE_JWT = "7f75367e7881255134e1375e723d1dea8ad5f6a4fdb79d938df1f1754a830606"
# Exact credential assignments in the public T3 v0.1.18 settings tests.
SETTINGS_TEST_EXAMPLES = {
    "2cf0ee8bf1ee918a77172ba0702d09ca1228c906415cb69f35623b99593a966a",
    "2932b838fa1f8ee503937f71b90e68cf5ee2dd47476c51944de2bd22232dec9f",
    "b88affa739ed46c8a1c5fd6128ca33a42ec66cecd5b1301131737668d55e48b3",
    "1b79ea74b76de05e2d6fdd2c3831243849501603b8cdaf9e91b2666c9328b684",
}
# Match these bundled network constants before individual addresses. The same
# IP in an SSH command, URL or config must still stop the release.
NETWORK_CONSTANTS = (
    "100.64.0.0/10",
    "[`100.64.0.0`,10]",
    "\x00\x00\x00" + "100.64." + "0.0\x00\x00`\x14",  # Electron's V8 snapshot
    "`::ffff:100.64.0.1`)",
    "`100.100.100.200`,`168.63.129.16`",
)
EXAMPLES.update(value.encode() for value in NETWORK_CONSTANTS)
NETWORK_PATTERN = "|".join(re.escape(value).replace("\x00", r"\x00") for value in NETWORK_CONSTANTS)
ENDPOINT = (
    r"(?:https?|wss?|ssh|postgres(?:ql)?|redis)://(?:"
    r"(?:10|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))"
    r"(?:\.\d{1,3}){2,3}\b|[\w.-]+\.(?:internal|lan|corp|local)\b)"
)
# Match Tailscale's shared IPv4 space, IPv6 prefix and MagicDNS without a URL scheme.
TAILSCALE = re.compile(
    r"(?:\b|_)100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])"
    r"(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){2}(?:\b|_)"
    r"|fd7a:115c:a1e0:[a-f0-9:]"
    r"|(?:[\w-]+\.)+(?:ts\.net|beta\.tailscale\.net)(?:\b|_)",
    re.I | re.ASCII,
)
# Gitleaks' broad generic rule matches translation keys. Check assignments instead.
SENSITIVE = (
    r"eyJ[\w-]{8,}\.[\w-]+\.[\w-]+"
    r"""|\b(?:[\w-]*[_-])?(?:api[_-]?key|access[_-]?token|password|client[_-]?secret|auth[_-]?token)\b["']?(?:\s*[:=]\s*["'][^"'\s]{12,}|=[\w/+-]{20,})"""
    r"|https://chat\.googleapis\.com/v1/spaces/[^\s]+/messages\?"
)
LOCAL = re.compile(
    r"(?:^|/)(?:\.env(?:\..+)?|\.npmrc|\.netrc|\.git-credentials|id_(?:rsa|ed25519)|"
    r"(?:settings(?:\.local)?|secrets|credentials|service-account|auth)\.json|"
    r"[^/]+\.(?:sqlite(?:3)?(?:-wal|-shm)?|p12|pfx|key))$", re.I,
)


class Blocked(ValueError):
    pass


def private_pattern(term):
    # Short device names also occur in words and arbitrary compressed bytes.
    literal = re.escape(term)
    if len(term) > 5:
        return literal
    return (r"""(?:^|[\x00\s"'`/@:=.({\[,;<>\\|_-])""" + literal
            + r"""(?:$|[\x00\s"'`/:.?#)}\],;<>\\|_-])""")


def check_name(name, terms):
    if (LOCAL.search(name) and not name.endswith(".env.example")) or any(
        re.search(private_pattern(term), name.casefold()) for term in terms
    ):
        raise Blocked("Local configuration or private file name detected")
    if TAILSCALE.search(name):
        raise Blocked("Tailscale address in file name")


def scan(root, terms, raw=None):
    for file in root.rglob("*"):
        check_name(file.relative_to(root).as_posix(), terms)
    targets = [str(root)] + ([str(raw)] if raw else [])
    # Supply private names through stdin, never in command arguments or reports.
    rg = ["rg", "--no-config", "--hidden", "--no-ignore", "-a", "-i"]
    result = subprocess.run(
        [*rg, "--no-unicode", "-q", "-f", "-", *targets],
        input="\n".join(map(private_pattern, terms)).encode(), stderr=subprocess.DEVNULL,
    )
    if result.returncode != 1:
        raise Blocked("Private identifier detected or private-name scan failed")
    matches = subprocess.run(
        [*rg, "--no-unicode", "--with-filename", "--null", "-o", "-e", NETWORK_PATTERN,
         "-e", ENDPOINT, "-e", TAILSCALE.pattern,
         "-e", SENSITIVE, *targets],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    if matches.returncode not in (0, 1):
        raise Blocked("Endpoint and credential scan failed")
    settings_test = os.fsencode(root / "apps/server/src/serverSettings.test.ts")
    remaining = SETTINGS_TEST_EXAMPLES.copy()
    for line in matches.stdout.splitlines():
        filename, _, value = line.partition(b"\0")
        digest = hashlib.sha256(value).hexdigest()
        if raw is None and filename == settings_test and digest in remaining:
            remaining.remove(digest)
            continue
        if value not in EXAMPLES and digest != EXAMPLE_JWT:
            raise Blocked("Unexpected internal endpoint or credential pattern")
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp, "rules.toml")
        config.write_text('[extend]\nuseDefault = true\ndisabledRules = ["generic-api-key", "jwt"]\n')
        subprocess.run(
            ["gitleaks", "dir", "--config", str(config), "--redact", "--no-banner",
             "--ignore-gitleaks-allow", "--max-decode-depth=0", str(root.resolve())],
            cwd=tmp, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


def check_asar(path, version, terms):
    # ASAR stores uncompressed contents after a Pickle-encoded JSON file index.
    # Raw scanning covers data; the index also needs a check for nested file names.
    def visit(node, prefix=""):
        for name, child in node.get("files", {}).items():
            check_name(prefix + name, terms)
            visit(child, prefix + name + "/")

    with path.open("rb") as stream:
        _, header, _, size = struct.unpack("<4I", stream.read(16))
        if not 0 < size <= header <= 32 * 1024 * 1024:
            raise Blocked("Invalid ASAR index")
        index = json.loads(stream.read(size))
        visit(index)
        entry = index["files"]["package.json"]
        stream.seek(8 + header + int(entry["offset"]))
        if not 0 < entry["size"] <= 1024 * 1024:
            raise Blocked("Invalid desktop manifest")
        if json.loads(stream.read(entry["size"]))["version"] != version:
            raise Blocked("Desktop version differs from candidate")


def appimage_offset(path):
    # Type 2 x64 AppImages append SquashFS after the ELF section header table.
    with path.open("rb") as stream:
        header = stream.read(64)
        if header[:6] != b"\x7fELF\x02\x01" or header[8:11] != b"AI\x02":
            raise Blocked("Expected a 64-bit type 2 AppImage")
        table, entry_size, count = struct.unpack_from("<Q10xHH", header, 40)
        offset = table + entry_size * count
        stream.seek(offset)
        if stream.read(4) != b"hsqs":
            raise Blocked("Missing AppImage SquashFS")
        return offset


def dmg_extract_command(path, version, root, terms):
    # 7-Zip 23 rejects absolute links. Check the Finder shortcut without creating it.
    tool = shutil.which("7zz") or shutil.which("7z")
    if not tool:
        raise Blocked("7-Zip is required to inspect the DMG")
    link = f"KaiCode {version} Installer/Applications"
    target = b"/Applications"
    check_name(link, terms)
    args = ["-ssc", "-spd", str(path.resolve()), link]
    listing = subprocess.check_output(
        [tool, "l", "-slt", "-ba", *args], stderr=subprocess.DEVNULL,
    ).decode().splitlines()
    if ([line for line in listing if line.startswith("Path = ")] != ["Path = " + link]
            or not any(line.startswith("Mode = l") for line in listing)
            or f"Size = {len(target)}" not in listing):
        raise Blocked("Unexpected DMG Applications shortcut")
    if subprocess.check_output([tool, "x", "-so", *args], stderr=subprocess.DEVNULL) != target:
        raise Blocked("Unexpected DMG Applications target")
    return [tool, "x", "-y", "-ssc", "-spd", "-x!" + link, "-o" + str(root), str(path.resolve())]


def inspect_asset(path, version, terms):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        if path.name.endswith(".tar.gz"):
            with tarfile.open(path, "r:gz") as archive:
                archive.extractall(root, filter="data")
            # Linux shares the unversioned WSL runtime layout in build-cli-archive.ts.
            stem = path.name.removesuffix(".tar.gz")
            if stem == f"t3-{version}-linux-x64":
                stem = "t3-linux-x64"
            binary = root / stem / "t3"
            if binary.parent.is_symlink() or binary.is_symlink() or not binary.is_file():
                raise Blocked("Missing CLI executable")
            subprocess.run(["rg", "--no-config", "-aFq", version, str(binary)], check=True, stderr=subprocess.DEVNULL)
        else:
            # Read SquashFS and the DMG filesystem without mounting or executing them.
            if path.name.endswith(".AppImage"):
                extract = ["unsquashfs", "-no-xattrs", "-d", str(root / "app"),
                           "-o", str(appimage_offset(path)), str(path.resolve())]
            else:
                extract = dmg_extract_command(path, version, root, terms)
            subprocess.run(
                extract,
                check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            asar, = root.rglob("app.asar")
            if asar.is_symlink():
                raise Blocked("Unexpected ASAR link")
            check_asar(asar, version, terms)
        scan(root, terms, path)


def inspect_source(root, version, terms):
    # Scan all files changed by the fork, including tests, against the stable T3 tag.
    upstream = "refs/upstream-releases/v" + version.split("-")[0]
    subprocess.run(["git", "merge-base", "--is-ancestor", upstream, "HEAD"], check=True)
    changed = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "--diff-filter=ACMT", "-z", upstream, "HEAD"]
    )
    with tempfile.TemporaryDirectory() as tmp:
        for name in changed.split(b"\0"):
            if not name:
                continue
            file = root / os.fsdecode(name)
            dest = Path(tmp) / file.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if file.is_symlink():
                dest.write_text(os.readlink(file))
            else:
                shutil.copyfile(file, dest)
        scan(Path(tmp), terms)


def main():
    terms = [v.strip().casefold() for v in os.environ.pop("KAICODE_PRIVATE_TERMS", "").splitlines() if v.strip()]
    if not terms:
        raise Blocked("Set KAICODE_PRIVATE_TERMS before preparing a release")
    version = os.environ["VERSION"]
    inspect_source(Path.cwd(), version, terms)
    print("Fork source checks passed", flush=True)
    assets = Path(sys.argv[1])
    checksums = []
    for path in sorted(assets.iterdir()):
        print(f"Inspecting {path.name}", flush=True)
        inspect_asset(path, version, terms)
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksums.append(f"{digest}  {path.name}\n")
        print(f"Checked package {len(checksums)}", flush=True)
    if not checksums:
        raise Blocked("No release assets")
    (assets / "SHA256SUMS").write_text("".join(checksums))


if __name__ == "__main__":
    try:
        main()
    except Blocked as error:
        sys.exit(str(error))
    except Exception as error:
        # Do not include paths, matched strings or archive-controlled errors in Actions.
        print(f"Confidentiality checks blocked this draft ({type(error).__name__}).", file=sys.stderr)
        sys.exit(1)
