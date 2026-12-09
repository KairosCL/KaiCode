import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

const html = readFileSync("apps/web/index.html", "utf8");
assert.match(html, /<title>KaiCode<\/title>/, "The startup window must identify KaiCode");
const splash = html.match(/<div id="boot-shell-card"[^>]*>([\s\S]*?)<\/div>/)?.[1] ?? "";
assert.match(splash, />\s*KaiCode\s*</, "The splash must display the fork name");
assert.doesNotMatch(splash, /<(?:img|svg)\b/, "The text-only splash must not show a logo");

const iconPath = "apps/web/public/kaicode.png";
assert.match(html, /<link rel="icon" href="\/kaicode\.png"/, "Use the fork favicon");
assert.equal(
  createHash("sha256").update(readFileSync(iconPath)).digest("hex"),
  "2815009d7dbd830566582f645fa82db9ff42834d28020a08b545e8402a511908",
  "Update the approved icon when the provisional K is replaced",
);
