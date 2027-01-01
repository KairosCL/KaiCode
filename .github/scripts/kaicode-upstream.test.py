import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


upstream = load("kaicode-upstream")
upstream_sync = load("kaicode-upstream-sync")


class UpstreamTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(directory.name)
        # Git hooks can export the actual repository's GIT_DIR and GIT_INDEX_FILE.
        env = patch.dict(
            os.environ, clear=True, PATH=os.environ["PATH"],
            GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
        )
        env.start()
        self.addCleanup(env.stop)
        self.git("init", "--quiet")
        self.base = self.commit("v1.0.0", "base")
        self.git("update-ref", "HEAD", self.base)

    def git(self, *args):
        return upstream.output("git", *args)

    def commit(self, tag, content, path="telemetry.ts"):
        Path(path).write_text(content)
        self.git("add", "--", path)
        parents = ["-p", self.base] if hasattr(self, "base") else []
        sha = self.git(
            "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
            "commit-tree", self.git("write-tree"), *parents, "-m", "fixture",
        )
        self.git("update-ref", f"refs/upstream-releases/{tag}", sha)
        return sha

    def test_current_release_ignores_old_advisories_but_not_new_ones(self):
        advisory = {"ghsa_id": "GHSA-2222-3333-4444", "updated_at": "2000-01-01T00:00:00Z"}
        self.assertFalse(upstream.report("v1.0.0", "v1.0.0", [advisory])[1])
        advisory["updated_at"] = "2099-01-01T00:00:00Z"
        text, attention = upstream.report("v1.0.0", "v1.0.0", [advisory])
        self.assertTrue(attention)
        self.assertIn(advisory["ghsa_id"], text)

    def test_clean_update_lists_sensitive_paths_and_escapes_markup(self):
        self.commit("v1.1.0", "new", "analytics<test>.ts")
        text, attention = upstream.report("v1.0.0", "v1.1.0", [])
        self.assertTrue(attention)
        self.assertIn("Merge conflicts (0)", text)
        self.assertIn("analytics&lt;test&gt;.ts", text)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_conflict_does_not_touch_branch_index_or_files(self):
        self.commit("v1.1.0", "upstream")
        fork = self.commit("fork", "fork")
        self.git("update-ref", "HEAD", fork)
        text, attention = upstream.report("v1.0.0", "v1.1.0", [])
        self.assertTrue(attention)
        self.assertIn("Merge conflicts (1)", text)
        self.assertIn("Changed by both KaiCode and T3 (1)", text)
        self.assertIn("telemetry.ts", text)
        self.assertEqual(self.git("rev-parse", "HEAD"), fork)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_overlap_without_conflicts_is_visible_even_outside_sensitive_paths(self):
        self.base = self.commit("v1.0.1", "one\ntwo\nthree\n", "other.ts")
        self.commit("v1.1.0", "T3\ntwo\nthree\n", "other.ts")
        fork = self.commit("fork", "one\ntwo\nKaiCode\n", "other.ts")
        self.git("update-ref", "HEAD", fork)
        text, attention = upstream.report("v1.0.1", "v1.1.0", [])
        self.assertTrue(attention)
        self.assertIn("Merge conflicts (0)", text)
        self.assertIn("Changed by both KaiCode and T3 (1)", text)
        self.assertIn("other.ts", text)

    def test_invalid_or_missing_release_never_reports_current(self):
        with self.assertRaises(ValueError):
            upstream.report("v1.0.0", "v1.1.0-nightly", [])
        with self.assertRaises(subprocess.CalledProcessError):
            upstream.report("v1.0.0", "v2.0.0", [])


class SyncTests(unittest.TestCase):
    CATALOG = "apps/web/src/i18n/translations/es.json"

    setUp = UpstreamTests.setUp
    git = UpstreamTests.git
    commit = UpstreamTests.commit

    def tree(self, tag, files, parent=None):
        """Commit exactly these files."""
        self.git("rm", "-r", "--quiet", "--cached", "--ignore-unmatch", ".")
        for path, content in files.items():
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(content)
            self.git("add", "--", path)
        self.base = parent or self.base
        return self.commit(tag, "same", "unchanged.txt")

    def test_settles_catalogs_and_workflows_and_leaves_real_conflicts(self):
        flow, new_flow = ".github/workflows/release.yml", ".github/workflows/deploy.yml"
        base = self.tree("base", {
            self.CATALOG: '{\n  "a": "A",\n  "gone": "T3 Code",\n  "z": "Z"\n}\n',
            flow: "one", "app.ts": "one", "lib.ts": "one",
        })
        fork = self.tree("fork", {
            self.CATALOG: '{\n  "a": "A",\n  "z": "Z",\n  "ours": ["KaiCode ", ["n"]]\n}\n',
            "app.ts": "KaiCode",
        }, base)
        target = self.tree("target", {
            self.CATALOG: '{\n  "a": "B",\n  "gone": "T3 Code",\n  "z": "Z",\n  "new": "N"\n}\n',
            flow: "two", new_flow: "new", "app.ts": "T3", "lib.ts": "two",
        }, base)
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "test@example.invalid")
        self.git("update-ref", "HEAD", fork)
        self.git("reset", "--hard", "--quiet")
        self.git("clean", "-fdq")

        deleted, added, remaining = upstream_sync.sync(target)

        self.assertEqual((deleted, added), ([flow], [new_flow]))
        # A deletion outside .github can hide a change the fork needs, so it stays for review.
        self.assertEqual(remaining, ["app.ts", "lib.ts"])
        self.assertEqual(
            Path(self.CATALOG).read_text(),
            '{\n  "a": "B",\n  "z": "Z",\n  "new": "N",\n  "ours": ["KaiCode ", ["n"]]\n}\n',
        )
        self.assertEqual(self.git("rev-parse", "HEAD"), fork)

    def test_a_translation_changed_on_both_sides_stays_a_conflict(self):
        one = '{\n  "a": "%s"\n}\n'
        self.assertIsNone(upstream_sync.merge_catalog(one % "A", one % "B", one % "C"))


if __name__ == "__main__":
    unittest.main()
