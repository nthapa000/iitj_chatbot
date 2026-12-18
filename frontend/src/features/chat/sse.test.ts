import { describe, expect, it } from "vitest";
import stubStream from "./fixtures/stub-stream.sse?raw";
import { createSseParser } from "./sse";

// Feed the whole text to a fresh parser in pieces of the given size and collect the messages.
function parseInPieces(text: string, size: number) {
  const parser = createSseParser();
  const messages = [];
  for (let start = 0; start < text.length; start += size) {
    messages.push(...parser.feed(text.slice(start, start + size)));
  }
  return messages;
}

describe("createSseParser", () => {
  it("reads meta, 19 tokens and final from a recorded stub stream", () => {
    const messages = parseInPieces(stubStream, stubStream.length);
    const names = messages.map((message) => message.event);
    expect(names[0]).toBe("meta");
    expect(names.filter((name) => name === "token")).toHaveLength(19);
    expect(names.at(-1)).toBe("final");
  });

  it("gives the same messages when the stream arrives in tiny pieces", () => {
    const whole = parseInPieces(stubStream, stubStream.length);
    expect(parseInPieces(stubStream, 7)).toEqual(whole);
  });

  it("accepts CRLF line endings", () => {
    const messages = parseInPieces('event: token\r\ndata: {"text":"hi"}\r\n\r\n', 100);
    expect(messages).toEqual([{ event: "token", data: '{"text":"hi"}' }]);
  });

  it("holds back an unfinished message until its blank line arrives", () => {
    const parser = createSseParser();
    expect(parser.feed('event: token\ndata: {"text":"hi"}\n')).toEqual([]);
    expect(parser.feed("\n")).toHaveLength(1);
  });
});
