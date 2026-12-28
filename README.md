# KaiCode

KaiCode is an unofficial fork of T3 Code maintained by Kairós Digital. T3 Tools, Inc. is not affiliated with KaiCode and does not maintain or endorse it.

KaiCode runs coding agents locally. Product usage analytics require an explicit opt-in. The fork's changes are maintained on the [`kaicode` branch](https://github.com/KairosCL/KaiCode/tree/kaicode). See the [telemetry guide](https://github.com/KairosCL/KaiCode/blob/kaicode/docs/user/telemetry.md) for configuration.

The source code is licensed under the [MIT License](./LICENSE). T3 Tools, Inc. retains its trademarks and branding as described in its [trademark policy](./TRADEMARK.md). The original source is available in the [upstream repository](https://github.com/pingdotgg/t3code).

## Custom frontend credits

KaiCode's optional frontend builds on [T3 Code](https://github.com/pingdotgg/t3code). These projects inspired the interface we implemented for KaiCode.

- [Refurnish](https://github.com/maria-rcks/refurnish) by maria-rcks inspired the sidebar previews, the way we identify agents waiting for a reply, and the quota display in the model picker. [MIT license](https://github.com/maria-rcks/refurnish/blob/main/LICENSE)
- [Styal](https://github.com/incognitojam/styal) by incognitojam inspired the shortcut hints that appear when you hold Ctrl or Command and the simpler rows when you filter by project. [MIT license](https://github.com/incognitojam/styal/blob/main/LICENSE)
- [Better T3](https://github.com/paolo-auletta/better-t3) by Paolo Auletta inspired the compact sidebar, the visual connection between the sidebar and chat, and the colors for inline references. [MIT license](https://github.com/paolo-auletta/better-t3/blob/main/LICENSE)

The custom frontend uses the existing [Lucide icons](https://lucide.dev/license) (ISC, with MIT notices for Feather) and [Inter typeface](https://github.com/rsms/inter/blob/master/LICENSE.txt) (SIL Open Font License 1.1). We imported no code, icons or fonts from these three forks. The web build includes third-party notices in `third-party-licenses.json`. You can read them in [Settings → About → Legal → Open source licenses](./docs/user/open-source-licenses.md).
