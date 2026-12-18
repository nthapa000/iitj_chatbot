// One complete server-sent message: the event name and its data text.
export interface SseMessage {
  event: string;
  data: string;
}

// Build a parser that accepts text pieces as they arrive and returns the messages they complete.
export function createSseParser() {
  let buffer = "";

  // Turn one block (lines between blank lines) into a message; blocks without data are skipped.
  function parseBlock(block: string): SseMessage | null {
    let event = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
    }
    return dataLines.length > 0 ? { event, data: dataLines.join("\n") } : null;
  }

  // Add a piece of text; keep the unfinished tail in the buffer for the next call.
  function feed(chunk: string): SseMessage[] {
    buffer += chunk.replace(/\r\n/g, "\n");
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    return blocks.map(parseBlock).filter((message) => message !== null);
  }

  return { feed };
}
