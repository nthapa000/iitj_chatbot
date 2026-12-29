// The addresses in an answer that may be opened: the institute's own, over https. A list lookup
// writes them as text (D-096); any other address stays plain text.

const OFFICIAL = /(https:\/\/(?:[a-z0-9-]+\.)*iitj\.ac\.in(?![\w.-]*[\w-])(?:\/[^\s<>"()]*)?)/gi;
const TRAILING = /[.,;:!?।]+$/;

export interface Part {
  text: string;
  href?: string;
}

export function linkParts(text: string): Part[] {
  // Splitting on a captured pattern leaves the addresses at the odd places.
  return text.split(OFFICIAL).flatMap((piece, index): Part[] => {
    if (index % 2 === 0) return piece ? [{ text: piece }] : [];
    const href = piece.replace(TRAILING, "");
    const rest = piece.slice(href.length);
    return [{ text: href, href }, ...(rest ? [{ text: rest }] : [])];
  });
}
