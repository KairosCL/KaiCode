const assert = require("node:assert/strict");
const { readdirSync, readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");

const { setMobileVersion } = require("./set-mobile-version.cjs");
const { RELEASE_PACKAGE_FILES, setReleaseVersion } = require("./set-release-version.cjs");

const read = (path) => readFileSync(join(__dirname, "..", path), "utf8");

test("KaiCode checks run on PRs without a write token or retained credentials", () => {
  const ci = read("workflows/kaicode-ci.yml");
  assert.match(ci, /^  pull_request:\n    branches: \[kaicode\]$/m);
  assert.doesNotMatch(ci, /^ +(?:pull_request_target|push|paths|paths-ignore):/m);
  assert.match(ci, /^    name: KaiCode checks$/m);
  assert.match(ci, /^permissions:\n  contents: read$/m);
  assert.doesNotMatch(ci, /: write\b|secrets\./);
  const checkouts = ci
    .split(/^ +(?:- )?uses: /m)
    .filter((step) => step.startsWith("actions/checkout@"));
  assert.equal(checkouts.length, 1);
  assert.match(checkouts[0], /^ +persist-credentials: false$/m);
});

// Workflows added by a T3 sync merge without conflicts and start enabled.
test("only reviewed workflows ship in the fork", () => {
  assert.deepEqual(
    readdirSync(join(__dirname, "../workflows")).sort(),
    [
      "ci.yml",
      "kaicode-ci.yml",
      "kaicode-cli.yml",
      "kaicode-linux-appimage.yml",
      "kaicode-macos-dmg.yml",
      "kaicode-release.yml",
      "kaicode-upstream.yml",
    ],
    "Delete the unexpected workflow, or review its triggers and permissions and list it here.",
  );
});

test("a version override rewrites only the app version", () => {
  const config = read("../apps/mobile/app.config.ts");
  const next = setMobileVersion(config, "9.8.7");
  assert.match(next, /^ {2}version: repoEnv\.T3CODE_MOBILE_VERSION \?\? "9\.8\.7",$/m);
  assert.equal(setMobileVersion(next, "9.8.7"), next);
  assert.deepEqual(
    next.split("\n").filter((line, index) => line !== config.split("\n")[index]).length,
    1,
  );
  for (const version of ["", "1", "1.2.3.4", "1.2-beta", '1.2", extra: "x']) {
    assert.throws(() => setMobileVersion(config, version), /two or three dot-separated integers/);
  }
  assert.throws(() => setMobileVersion("export default {};", "1.2.3"), /Could not update/);
});

test("a release version bump rewrites only the version of each release manifest", () => {
  const listed = /releasePackageFiles = \[\n([^\]]+)\]/.exec(
    read("../scripts/lib/tagged-source-version.ts"),
  )[1];
  assert.deepEqual(
    RELEASE_PACKAGE_FILES,
    Array.from(listed.matchAll(/"([^"]+)"/g), (m) => m[1]),
  );
  for (const file of RELEASE_PACKAGE_FILES) {
    const manifest = read(`../${file}`);
    const next = setReleaseVersion(manifest, "98.7.6");
    assert.equal(JSON.parse(next).version, "98.7.6");
    assert.deepEqual(
      { ...JSON.parse(next), version: "" },
      { ...JSON.parse(manifest), version: "" },
    );
    assert.equal(setReleaseVersion(next, "98.7.6"), next);
    assert.deepEqual(
      next.split("\n").filter((line, index) => line !== manifest.split("\n")[index]).length,
      1,
    );
  }
  for (const version of ["", "1", "1.2", "v1.2.3", '1.2.3", "x": "y']) {
    assert.throws(() => setReleaseVersion('{\n  "version": "1.0.0"\n}\n', version), /Invalid/);
  }
  assert.equal(
    setReleaseVersion('{\n  "version": "1.0.0"\n}\n', "1.2.3-rc.1"),
    '{\n  "version": "1.2.3-rc.1"\n}\n',
  );
  assert.throws(() => setReleaseVersion('{\n  "name": "x"\n}\n', "1.2.3"), /exactly one/);
});
