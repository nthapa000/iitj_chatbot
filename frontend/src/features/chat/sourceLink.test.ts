import { describe, expect, it } from "vitest";
import { openAt } from "./sourceLink";

const PDF = "https://iitj.ac.in/PageImages/regulations.PDF";
const PAGE = "https://iitj.ac.in/office-of-students/en/hostel";

describe("openAt", () => {
  it("opens a PDF at the cited page", () => {
    expect(openAt(PDF, 14, "A student needs 75% attendance.")).toBe(`${PDF}#page=14`);
  });

  it("opens a web page scrolled to the first words of the passage", () => {
    const text = "Laundry\nThe hostel laundry is run by a vendor, twice a week - on campus.";
    expect(openAt(PAGE, 1, text)).toBe(
      `${PAGE}#:~:text=The%20hostel%20laundry%20is%20run%20by%20a%20vendor%2C`,
    );
  });

  it("encodes a dash, which a text fragment would read as a range", () => {
    expect(openAt(PAGE, 1, "Call the non-teaching staff office")).toContain("non%2Dteaching");
  });

  it("leaves the address alone when no line can be searched for", () => {
    expect(openAt(PAGE, 1, "| Fee | 100 |\nRoll [roll number] listed here today")).toBe(PAGE);
    expect(openAt(PAGE, 1)).toBe(PAGE);
  });

  it("replaces an anchor the address already has, and keeps an empty address empty", () => {
    expect(openAt(`${PDF}#top`, 2)).toBe(`${PDF}#page=2`);
    expect(openAt("", 2, "Some words of a passage")).toBe("");
  });
});
