import { describe, expect, it } from "vitest";
import { linkParts } from "./linkParts";

const links = (text: string) => linkParts(text).flatMap((part) => (part.href ? [part.href] : []));

describe("linkParts", () => {
  it("finds the official address of a list and keeps the words around it", () => {
    const text = "• Shortlist: page 2\nhttps://iitj.ac.in/notices/a%20b.pdf#page=2\nbye";

    expect(links(text)).toEqual(["https://iitj.ac.in/notices/a%20b.pdf#page=2"]);
    expect(
      linkParts(text)
        .map((part) => part.text)
        .join(""),
    ).toBe(text);
  });

  it("leaves the full stop or bracket after an address out of the link", () => {
    expect(links("see https://iitj.ac.in. (https://cse.iitj.ac.in/x)")).toEqual([
      "https://iitj.ac.in",
      "https://cse.iitj.ac.in/x",
    ]);
  });

  it("never links any other site", () => {
    const others = "https://example.com https://iitj.ac.in.example.com http://iitj.ac.in/a";

    expect(links(others + " https://notiitj.ac.in javascript:alert(1)")).toEqual([]);
  });
});
