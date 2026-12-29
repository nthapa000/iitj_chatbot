// Where "open the official page" goes (FR6). The institute's server lets no other site read its
// files, so the browser's own viewer is used and nothing is served by us (D-095).

const SEARCH_WORDS = 8;
const FEWEST_WORDS = 4;

// The first line of a passage that a browser can look for: not a table row, nothing masked.
function searchable(passage: string): string | null {
  for (const line of passage.split("\n")) {
    const words = line.trim().split(/\s+/);
    if (words.length >= FEWEST_WORDS && !/[|[\]]/.test(line))
      return words.slice(0, SEARCH_WORDS).join(" ");
  }
  return null;
}

// A PDF opens at its page; a web page scrolls to the passage and marks it (a text fragment).
export function openAt(url: string, page: number, passage?: string): string {
  if (!url) return url;
  const address = url.split("#")[0];
  if (/\.pdf($|\?)/i.test(address)) return `${address}#page=${page}`;
  const words = passage ? searchable(passage) : null;
  if (!words) return url;
  // A dash means a range inside a text fragment, so it is encoded too.
  return `${address}#:~:text=${encodeURIComponent(words).replace(/-/g, "%2D")}`;
}
