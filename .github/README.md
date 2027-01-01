# KaiCode

KaiCode is an unofficial fork of T3 Code maintained by Kairós Digital. T3 Tools, Inc. is not affiliated with KaiCode and does not maintain or endorse it.

KaiCode runs coding agents locally. Product usage analytics require an explicit opt-in. The fork's changes are maintained on the [`kaicode` branch](https://github.com/KairosCL/KaiCode/tree/kaicode). See the [telemetry guide](https://github.com/KairosCL/KaiCode/blob/kaicode/docs/user/telemetry.md) for configuration.

The source code is licensed under the [MIT License](../LICENSE). T3 Tools, Inc. retains its trademarks and branding as described in its [trademark policy](../TRADEMARK.md). The original source is available in the [upstream repository](https://github.com/pingdotgg/t3code).

## Maintenance

GitHub shows this file instead of the root [README](../README.md), which stays identical to T3 Code's. The internal docs also describe T3 Code. KaiCode differs in these points:

- Telemetry defaults to `off`, not `minimal`.
- T3's release, relay and AUR workflows do not run here. The CLI, AppImage and DMG build on request with PR labels, and [KaiCode release draft](./workflows/kaicode-release.yml) takes the verified run IDs.

To merge a stable T3 release, start from a clean branch off `kaicode`:

```sh
python3 .github/scripts/kaicode-upstream-sync.py vX.Y.Z
```

It merges translations by key, keeps T3's workflows deleted and lists the conflicts left to resolve. It does not commit.
