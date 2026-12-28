import hashlib
import importlib.util
import io
import json
import os
import shutil
import struct
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage = load("kaicode-stage-release")
guard = load("kaicode-confidentiality")
VERSION = "0.1.0-kaicode.g0123456789ab"


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_only_same_tree_and_pr_parents(self):
        candidate = {
            "sha": "0123456789ab" + "0" * 28,
            "commit": {"tree": {"sha": "tree"}},
            "parents": [{"sha": "base"}, {"sha": "head"}],
        }
        with patch.object(stage, "api", return_value=candidate):
            self.assertEqual(stage.candidate_head(VERSION, candidate), "head")
            for change in [{"parents": []}, {"commit": {"tree": {"sha": "other"}}}]:
                with self.assertRaises(ValueError):
                    stage.candidate_head(VERSION, candidate | change)

        followup = {"sha": "new", "parents": [{"sha": "merged"}, {"sha": "fix"}]}
        commits = {"commits/0123456789ab": candidate, "commits/merged": candidate | {"sha": "merged"}}
        with (
            patch.object(stage, "api", side_effect=commits.__getitem__),
            patch.object(subprocess, "check_output") as diff,
        ):
            verifier = b".github/scripts/kaicode-confidentiality.py\0"
            diff.return_value = verifier
            self.assertEqual(stage.candidate_head(VERSION, followup), "head")
            for extra in [b"apps/server/src/main.ts", b".github/workflows/kaicode-release.yml"]:
                diff.return_value = verifier + extra + b"\0"
                with self.assertRaises(ValueError):
                    stage.candidate_head(VERSION, followup)
            diff.return_value = verifier
            commits["commits/merged"] = candidate | {"parents": followup["parents"]}
            with self.assertRaises(ValueError):
                stage.candidate_head(VERSION, followup)

    def test_reject_untrusted_runs_or_missing_assets(self):
        run = {
            "head_repository": {"full_name": stage.REPO}, "head_sha": "head",
            "path": ".github/workflows/kaicode-cli.yml", "event": "pull_request",
            "conclusion": "success",
        }
        assets = [
            {"name": f"KaiCode-cli-{platform}", "expired": False, "digest": "sha256:" + "a" * 64}
            for platform in ("linux-x64", "darwin-arm64")
        ]
        for asset in assets:
            self.assertEqual(len(stage.select_assets(run, "head", [asset], VERSION)), 1)
        for change in [
            {"head_repository": {"full_name": "other/fork"}}, {"event": "push"},
            {"head_sha": "other"}, {"conclusion": "failure"}, {"path": "other.yml"},
        ]:
            with self.assertRaises(ValueError):
                stage.select_assets(run | change, "head", assets[:1], VERSION)
        for invalid in [[], assets, [assets[0] | {"name": "other"}], [assets[0] | {"expired": True}]]:
            with self.assertRaises(ValueError):
                stage.select_assets(run, "head", invalid, VERSION)

    def test_archive_is_verified_before_unpacking(self):
        dest = self.root / "KaiCode-x86_64.AppImage"
        for names in [["../escape"], [dest.name, "extra"], [dest.name]]:
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as archive:
                for name in names:
                    archive.writestr(name, b"fixture")
            digest = "sha256:" + hashlib.sha256(stream.getvalue()).hexdigest()
            with self.assertRaises(ValueError):
                stage.unpack(stream, "wrong", dest)
            self.assertFalse(dest.exists())
            if names == [dest.name]:
                stage.unpack(stream, digest, dest)
                self.assertEqual(dest.read_bytes(), b"fixture")
            else:
                with self.assertRaises(ValueError):
                    stage.unpack(stream, digest, dest)

    def test_no_private_inventory_no_release(self):
        with patch.dict(os.environ, {"KAICODE_PRIVATE_TERMS": ""}):
            with self.assertRaises(guard.Blocked):
                guard.main()

    def test_settings_examples_are_only_allowed_in_the_original_test_source(self):
        relative = Path("apps/server/src/serverSettings.test.ts")
        test = self.root / relative
        test.parent.mkdir(parents=True)
        shutil.copyfile(Path(__file__).resolve().parents[2] / relative, test)
        terms = ["private-example.invalid"]
        guard.scan(self.root, terms)
        archive = self.root / "package"
        archive.touch()
        with self.assertRaises(guard.Blocked):
            guard.scan(self.root, terms, raw=archive)
        moved = test.rename(test.with_name("other.test.ts"))
        with self.assertRaises(guard.Blocked):
            guard.scan(self.root, terms)
        moved.rename(test)
        with test.open("ab") as stream:
            stream.write(b'\npassword="' + b"x" * 20 + b'"\n')
        with self.assertRaises(guard.Blocked):
            guard.scan(self.root, terms)

    def test_cli_archive_layout_and_version(self):
        for platform, directory in [
            ("linux-x64", "t3-linux-x64"),
            ("darwin-arm64", f"t3-{VERSION}-darwin-arm64"),
        ]:
            path = self.root / f"t3-{VERSION}-{platform}.tar.gz"
            def pack(content):
                with tarfile.open(path, "w:gz") as archive:
                    entry = tarfile.TarInfo(directory + "/t3")
                    entry.size = len(content)
                    archive.addfile(entry, io.BytesIO(content))

            pack(VERSION.encode())
            guard.inspect_asset(path, VERSION, ["private-example.invalid"])
            pack(b"wrong version")
            with self.assertRaises(subprocess.CalledProcessError):
                guard.inspect_asset(path, VERSION, ["private-example.invalid"])

    def test_binary_and_local_files_are_checked_without_echoing_matches(self):
        marker = "private-example.invalid"
        blob = self.root / "bundle"
        blob.write_bytes(b"\x00safe")
        guard.scan(self.root, [marker])
        for sample in [
            marker.upper(), "https://" + "demo.internal", "http://" + "10.12.34.56",
            "API_KEY=" + "x" * 24, "password=" + repr("x" * 20),
        ]:
            blob.write_bytes(b"\x00" + sample.encode() + b"\x00")
            with self.assertRaises(guard.Blocked) as caught:
                guard.scan(self.root, [marker])
            self.assertNotIn(sample, str(caught.exception))
        for name in ("config/.env.local", "data/state.sqlite", "secrets.json", "id_ed25519"):
            with self.assertRaises(guard.Blocked):
                guard.check_name(name, [marker])

    def test_tailscale_addresses_do_not_need_an_inventory_match(self):
        blob = self.root / "bundle"
        terms = ["test-node"]
        for address in [
            "100." + "64.0.0", "ssh user@100." + "127.255.255:22",
            "http://100." + "64.0.1:22", "100." + "100.100.200",
            "fd7a:" + "115c:a1e0::1", "[FD7A:" + "115C:A1E0:0:1:2:3:4]:443",
            "new-host.lab." + "ts.net.", "https://lab." + "TS.NET:443",
            "session_100." + "101.102.103_notes", "host.lab.beta." + "tailscale.net",
        ]:
            with self.subTest(address=address):
                blob.write_bytes(b"\x00" + address.encode() + b"\x00")
                with self.assertRaises(guard.Blocked):
                    guard.scan(self.root, terms)
        blob.write_bytes(
            b"100.63.255.255 100.128.0.0 fd7a:115c:a1e1::1 box.example.ts.net 100.64.0.0/10"
        )
        guard.scan(self.root, terms)
        with self.assertRaises(guard.Blocked):
            guard.check_name("data/100." + "78.1.2.json", terms)

    def test_short_device_names_do_not_match_inside_words(self):
        blob = self.root / "labsuffix.txt"
        blob.write_bytes(b"prefixedLABS and labsuffix")
        guard.scan(self.root, ["labs"])
        blob.write_bytes(b"\x00ssh user@LABS:22\x00")
        with self.assertRaises(guard.Blocked):
            guard.scan(self.root, ["labs"])
        with self.assertRaises(guard.Blocked):
            guard.check_name("data/labs.json", ["labs"])

    def test_only_the_verified_finder_shortcut_is_excluded(self):
        path = self.root / "KaiCode.dmg"
        link = f"KaiCode {VERSION} Installer/Applications"
        listing = f"Path = {link}\nSize = 13\nMode = lrwxr-xr-x\n".encode()
        with patch.object(shutil, "which", return_value="7z"), patch.object(subprocess, "check_output") as read:
            read.side_effect = [listing, b"/Applications"]
            command = guard.dmg_extract_command(path, VERSION, self.root, [])
            self.assertEqual([arg for arg in command if arg.startswith("-x")], ["-x!" + link])
            for entry, target in [
                (listing, b"/ApplicationX"),
                (listing.replace(b"lrwx", b"-rwx"), b"/Applications"),
                (listing * 2, b"/Applications"),
                (b"", b"/Applications"),
            ]:
                read.side_effect = [entry, target]
                with self.assertRaises(guard.Blocked):
                    guard.dmg_extract_command(path, VERSION, self.root, [])

    def test_appimage_uses_elf_table_instead_of_first_magic_string(self):
        path = self.root / "KaiCode-x86_64.AppImage"
        header = bytearray(64)
        header[:11] = b"\x7fELF\x02\x01\x01\x00AI\x02"
        struct.pack_into("<Q10xHH", header, 40, 64, 64, 1)
        path.write_bytes(header + b"hsqs" + bytes(60))
        with self.assertRaises(guard.Blocked):
            guard.appimage_offset(path)
        path.write_bytes(path.read_bytes() + b"hsqs")
        self.assertEqual(guard.appimage_offset(path), 128)

    def test_asar_manifest_and_nested_profile(self):
        manifest = json.dumps({"version": VERSION}).encode()
        files = {"package.json": {"size": len(manifest), "offset": "0"}}
        path = self.root / "app.asar"

        def pack():
            index = json.dumps({"files": files}).encode()
            path.write_bytes(struct.pack("<4I", 4, len(index)+8, len(index)+4, len(index)) + index + manifest)

        pack()
        guard.check_asar(path, VERSION, [])
        with self.assertRaises(guard.Blocked):
            guard.check_asar(path, VERSION + "0", [])
        files["nested"] = {"files": {".env": {"size": 0}}}
        pack()
        with self.assertRaises(guard.Blocked):
            guard.check_asar(path, VERSION, [])


if __name__ == "__main__":
    unittest.main()
