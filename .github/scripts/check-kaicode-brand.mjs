import * as NodeAssert from "node:assert/strict";
import * as NodeCrypto from "node:crypto";
import * as NodeFS from "node:fs";

const html = NodeFS.readFileSync("apps/web/index.html", "utf8");
NodeAssert.match(html, /<title>KaiCode<\/title>/, "The startup window must identify KaiCode");
const splash = html.match(/<div id="boot-shell-card"[^>]*>([\s\S]*?)<\/div>/)?.[1] ?? "";
NodeAssert.match(splash, />\s*KaiCode\s*</, "The splash must display the fork name");
NodeAssert.doesNotMatch(splash, /<(?:img|svg)\b/, "The text-only splash must not show a logo");

const signIn = NodeFS.readFileSync(
  "apps/web/src/components/onboarding/DesktopSignInStep.tsx",
  "utf8",
);
NodeAssert.doesNotMatch(signIn, /Welcome to T3 Code/, "The sign-in page must use the fork name");

const iconPath = "apps/web/public/kaicode.png";
NodeAssert.match(html, /<link rel="icon" href="\/kaicode\.png"/, "Use the fork favicon");
NodeAssert.equal(
  NodeCrypto.createHash("sha256").update(NodeFS.readFileSync(iconPath)).digest("hex"),
  "2815009d7dbd830566582f645fa82db9ff42834d28020a08b545e8402a511908",
  "Update the approved icon when the provisional K is replaced",
);
NodeAssert.deepEqual(
  NodeFS.readFileSync("apps/web/public/icon-512x512.png"),
  NodeFS.readFileSync(iconPath),
  "The packaged web icons must show the fork logo",
);
for (const file of ["T3AppIcon.tsx", "t3WordmarkPath.ts"]) {
  const source = NodeFS.readFileSync(`apps/web/src/components/${file}`, "utf8");
  NodeAssert.match(source, /kaicode(?:-180)?\.png/, `${file} must use the fork logo`);
}
