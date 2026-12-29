import { z } from "zod";

// Field names stay snake_case, exactly as the API sends them (DESIGN section 8.2).
const cohortUsed = z.object({
  program: z.string().nullable(),
  mode: z.string().nullable(),
  joined: z.number().nullable(),
});

const citation = z.object({
  n: z.number(),
  chunk_id: z.string(),
  title: z.string(),
  page: z.number(),
  section: z.string().nullable().optional(),
  published: z.string().nullable(), // not every document is dated
  official_url: z.string(),
});

// First event: ids needed before any text arrives.
export const metaEvent = z.object({
  request_id: z.string(),
  conversation_id: z.string(),
  cohort_used: cohortUsed,
});

// One piece of the answer text.
export const tokenEvent = z.object({ text: z.string() });

// Early event: the sources card can show while tokens stream (DESIGN section 8.2).
export const sourcesEvent = z.object({
  items: z.array(
    z.object({
      n: z.number(),
      chunk_id: z.string(),
      title: z.string(),
      page: z.number(),
      published: z.string().nullable(),
    }),
  ),
});

// Last event: status, citations and extras.
export const finalEvent = z.object({
  answer_id: z.string(),
  status: z.enum(["answered", "not_found", "clarify", "personal", "could_not_verify", "blocked"]),
  verified: z.boolean(),
  citations: z.array(citation),
  cohort_used: cohortUsed,
  clarify: z.record(z.string(), z.unknown()).nullable(),
  office: z.record(z.string(), z.unknown()).nullable(),
  erp_link: z.string().nullable(),
});

// Sent instead of `final` when the stream breaks after it has started.
export const errorEvent = z.object({
  error: z.object({ code: z.string(), message: z.string(), request_id: z.string() }),
});

export type MetaEvent = z.infer<typeof metaEvent>;
export type SourcesEvent = z.infer<typeof sourcesEvent>;
export type FinalEvent = z.infer<typeof finalEvent>;
export type ErrorBody = z.infer<typeof errorEvent>["error"];
