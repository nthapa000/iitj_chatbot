import { describe, expect, it } from "vitest";
import { en } from "./locales/en";
import { hi } from "./locales/hi";

// Find the {{name}} placeholders in a text, sorted, so two languages can be compared.
function placeholders(text: string): string[] {
  return (text.match(/\{\{\w+\}\}/g) ?? []).sort();
}

describe("locales", () => {
  it("English and Hindi have exactly the same keys", () => {
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
  });

  it("no text is empty", () => {
    for (const [key, text] of [...Object.entries(en), ...Object.entries(hi)]) {
      expect(text.trim(), key).not.toBe("");
    }
  });

  it("each Hindi text keeps the placeholders of its English text", () => {
    for (const key of Object.keys(en) as (keyof typeof en)[]) {
      expect(placeholders(hi[key]), key).toEqual(placeholders(en[key]));
    }
  });
});
