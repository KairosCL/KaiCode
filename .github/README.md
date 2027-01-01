# KaiCode

Run coding agents on your own machine, with telemetry off until you turn it on.

KaiCode is an unofficial fork of T3 Code that we maintain at [Kairós Digital](https://kairosdigital.cl). T3 Tools, Inc. is not affiliated with KaiCode and does not maintain or endorse it.

[Download](https://github.com/KairosCL/KaiCode/releases) · [What changes](#what-kaicode-changes) · [Security](./SECURITY.md) · [Contributing](./CONTRIBUTING.md) · [Español](./README.es.md)

![KaiCode showing a finished agent thread and its diff, using demo data](./readme/kaicode-hero.webp)

## Why KaiCode

We like privacy by default. T3 Code is a great app, so we keep a small fork that starts from there.

## What KaiCode changes

- Telemetry starts off. Usage events, error reports and T3 Connect traces stay off until you choose Minimal or Full. If you do, they go to T3 Tools, not to Kairós. The [telemetry guide](../docs/user/telemetry.md) lists what each level sends.
- Claude reset credits are not available.
- We review each T3 Code release before merging it.
- There is a Kairós theme under Settings → Appearance.

Everything else comes from T3 Code. Its phone apps have separate diagnostics switches that KaiCode does not change.

## What it does not do

Turning telemetry off does not stop your code or prompts from reaching the model provider. The agent you choose still sends them under that provider's terms. Agents also run with your user's permissions, so review what you let them do.

## Install

You need at least one agent installed and signed in, such as Claude Code or Codex. Grab the file for your system from [Releases](https://github.com/KairosCL/KaiCode/releases).

| System | File |
| --- | --- |
| Linux x64, desktop | `KaiCode-x86_64.AppImage` |
| Linux x64, command line | `t3-<version>-linux-x64.tar.gz` |
| macOS, Apple Silicon | `KaiCode-<version>-arm64.dmg` |

We do not build for Windows or Intel Macs. Check the download before you open it:

```sh
sha256sum --check --ignore-missing SHA256SUMS   # Linux
shasum -a 256 KaiCode-*.dmg                     # macOS, compare with SHA256SUMS
```

A few things to know before your first launch:

- The macOS app is not notarized, so macOS blocks it the first time until you allow it in System Settings → Privacy & Security.
- KaiCode shares T3 Code's data folder, `~/.t3`. If you already use T3 Code, back it up first. On the command line you can keep them apart with `--base-dir`.
- The command is still `t3`. Skip `t3 update`, because it downloads T3 Code's official build. Get new KaiCode versions from Releases instead.

## Contributing

If you hit a bug in our changes, let us know. Read [CONTRIBUTING](./CONTRIBUTING.md) before you send a pull request, and report vulnerabilities in private through our [security policy](./SECURITY.md).

## Maintenance

GitHub shows this file instead of the root [README](../README.md), which stays identical to T3 Code's.

To merge a stable T3 release, start from a clean branch off `kaicode`:

```sh
python3 .github/scripts/kaicode-upstream-sync.py vX.Y.Z
```

It merges translations by key, keeps T3's workflows deleted and lists the conflicts left to resolve. It does not commit.

## License

The source code is under the [MIT License](../LICENSE). T3 Tools, Inc. keeps its trademarks and branding, as its [trademark policy](../TRADEMARK.md) explains. The original project is [pingdotgg/t3code](https://github.com/pingdotgg/t3code).
