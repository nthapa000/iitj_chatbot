import { z } from "zod";
import { errorEnvelope } from "../api/http";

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

// One answer to tap, with what it tells about the student.
const clarify = z.object({
  question: z.string(),
  options: z.array(
    z.object({
      label: z.string(),
      cohort_patch: z.object({
        program: z.string().optional(),
        mode: z.string().optional(),
        joined: z.number().optional(),
      }),
    }),
  ),
});

// Who can answer what the documents do not.
const office = z.object({ name: z.string(), email: z.string().nullable() });

// Last event: status, citations and extras.
export const finalEvent = z.object({
  answer_id: z.string(),
  status: z.enum(["answered", "not_found", "clarify", "personal", "could_not_verify", "blocked"]),
  verified: z.boolean(),
  citations: z.array(citation),
  cohort_used: cohortUsed,
  clarify: clarify.nullable(),
  office: office.nullable(),
  erp_link: z.string().nullable(),
});

// Sent instead of `final` when the stream breaks after it has started.
export const errorEvent = errorEnvelope;

export type MetaEvent = z.infer<typeof metaEvent>;
export type SourcesEvent = z.infer<typeof sourcesEvent>;
export type FinalEvent = z.infer<typeof finalEvent>;
export type Clarify = z.infer<typeof clarify>;
export type Office = z.infer<typeof office>;

// A source as far as it is known: a live answer names it, an old one only has its ids.
export interface ShownSource {
  n: number;
  chunk_id: string;
  title?: string;
  page?: number;
  official_url?: string;
}
export type ErrorBody = z.infer<typeof errorEvent>["error"];
