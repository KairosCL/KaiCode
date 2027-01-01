import {
  managedNightlyDeniedMessage,
  managedUpdatesMessage,
  type ManagedPolicyDocument,
} from "@t3tools/contracts/managedPolicy";
import type { CliReleaseChannel } from "@t3tools/shared/cliRelease";

import packageJson from "../../package.json" with { type: "json" };

/**
 * The update mirror the policy sends updates to, or `undefined` for the public releases. It wins
 * over the environment, which a user can set.
 */
export function managedUpdateMirror(document: ManagedPolicyDocument | undefined) {
  const feedUrl = document?.limits?.updates?.feedUrl;
  return feedUrl === undefined || document === undefined
    ? undefined
    : { organization: document.organization, feedUrl };
}

/** Every updater here installs T3 Code's releases, which would replace a KaiCode build. */
const KAICODE_UPDATE_REFUSAL =
  "KaiCode does not update itself, because this would install the official T3 Code build. Download new versions from https://github.com/KairosCL/KaiCode/releases.";

/**
 * Why this build or the managed policy refuses an update a user or maintainer asked for, or `undefined` when it
 * allows it. Background downloads follow the same limits as explicit requests.
 * Pass `targetChannel` when the caller picks the release; the desktop app gates its own channel.
 */
export function managedUpdateRefusal(
  document: ManagedPolicyDocument | undefined,
  targetChannel?: CliReleaseChannel,
  currentVersion: string = packageJson.version,
): string | undefined {
  if (currentVersion.includes("-kaicode.")) return KAICODE_UPDATE_REFUSAL;
  const updates = document?.limits?.updates;
  if (document === undefined || updates === undefined) return undefined;
  if (updates.mode === "off") return managedUpdatesMessage(document.organization);
  if (updates.allowNightly === false && targetChannel !== undefined && targetChannel !== "stable") {
    return managedNightlyDeniedMessage(document.organization);
  }
  return undefined;
}
