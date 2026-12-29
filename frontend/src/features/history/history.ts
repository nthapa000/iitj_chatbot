import { z } from "zod";
import { getJson } from "../api/http";

// The history endpoints (DESIGN section 8.1).
const listSchema = z.object({
  items: z.array(
    z.object({ conversation_id: z.string(), title: z.string().nullable(), created_at: z.string() }),
  ),
  next_cursor: z.string().nullable(),
});

const conversationSchema = z.object({
  conversation_id: z.string(),
  messages: z.array(
    z.object({
      message_id: z.string(),
      role: z.enum(["user", "assistant"]),
      text: z.string(),
      status: z.string().nullable(),
      verified: z.boolean().nullable(),
      citations: z.array(z.object({ n: z.number(), chunk_id: z.string(), cited: z.boolean() })),
    }),
  ),
});

export function fetchConversations(cursor: string) {
  const after = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  return getJson(`/v1/conversations${after}`, listSchema);
}

export function conversationPath(id: string): string {
  return `/v1/conversations/${encodeURIComponent(id)}`;
}

export function fetchConversation(id: string) {
  return getJson(conversationPath(id), conversationSchema);
}

// Dates are shown in India's time, whatever the device says.
export function shownDate(iso: string, lang: string): string {
  return new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeZone: "Asia/Kolkata" }).format(
    new Date(iso),
  );
}
