import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("./webx-tokens.css", import.meta.url), "utf8");
const luminance = (hex) => {
  const [r, g, b] = hex.match(/[\da-f]{2}/gi).map((part) => {
    const channel = parseInt(part, 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return r * 0.2126 + g * 0.7152 + b * 0.0722;
};

let tokens = {};
for (const [index, block] of css.split(':root[data-theme="dark"]').entries()) {
  tokens = { ...tokens, ...Object.fromEntries(
    [...block.matchAll(/--header-([\w-]+): (#[\da-f]{6})/g)].map((match) => [match[1], match[2]])
  ) };
  const themeTokens = tokens;
  for (const [foreground, background, minimum] of [
    ["text", "panel", 4.5],
    ["muted", "panel", 4.5],
    ["primary-text", "primary", 4.5],
    ["primary-text", "primary-hover", 4.5],
    ["control-border", "panel", 3],
    ["accent", "panel", 3],
  ]) {
    test(`${index ? "dark" : "light"}: ${foreground} on ${background}`, () => {
      const a = luminance(themeTokens[foreground]);
      const b = luminance(themeTokens[background]);
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      assert.ok(ratio >= minimum, `${ratio.toFixed(2)} must be at least ${minimum}`);
    });
  }
}
