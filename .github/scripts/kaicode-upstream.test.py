import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "upstream", Path(__file__).with_name("kaicode-upstream.py")
)
upstream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upstream)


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


if __name__ == "__main__":
    unittest.main()
