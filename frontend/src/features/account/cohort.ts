// Who a student is, for the rules that depend on it (DESIGN section 8.2).
export interface Cohort {
  program?: string | null;
  mode?: string | null;
  joined?: number | null; // YYYYMM
}

export const PROGRAMS = ["BTech", "BS", "MTech", "MSc", "MBA", "MDes", "PhD", "PGD", "Other"];
export const MODES = ["regular", "executive"] as const;
export const FIRST_JOINING_YEAR = 2008; // the oldest the API accepts

// Put several partial cohorts together; a later known value wins over an earlier one.
export function mergeCohort(...parts: (Cohort | null | undefined)[]): Cohort {
  const merged: Cohort = {};
  for (const part of parts) {
    if (part?.program) merged.program = part.program;
    if (part?.mode) merged.mode = part.mode;
    if (part?.joined) merged.joined = part.joined;
  }
  return merged;
}

export function joinedParts(joined: number): { year: number; month: number } {
  return { year: Math.floor(joined / 100), month: joined % 100 };
}

// The name of a month in the student's language.
export function monthName(month: number, lang: string): string {
  return new Intl.DateTimeFormat(lang, { month: "long", timeZone: "UTC" }).format(
    Date.UTC(2000, month - 1, 1),
  );
}
