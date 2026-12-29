import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { ApiError, call, getJson } from "../api/http";

// GET /v1/me (DESIGN section 8.1).
const profileSchema = z.object({
  user_id: z.string(),
  role: z.string(),
  program: z.string().nullable(),
  mode: z.string().nullable(),
  joined: z.number().nullable(),
  consented: z.boolean(),
  consent_notice: z.string(),
});
export type Profile = z.infer<typeof profileSchema>;

export interface ProfileForm {
  program: string;
  mode: string;
  joined: number;
  consent: true;
}

export const SIGN_IN_URL = "/auth/google/login";
export const ME = ["me"];

// The signed-in student, or null for a guest. Any other failure stays a failure, so that a
// signed-in student is never treated as a guest by mistake.
export async function fetchMe(): Promise<Profile | null> {
  try {
    return await getJson("/v1/me", profileSchema);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export function useMe() {
  return useQuery({ queryKey: ME, queryFn: fetchMe, retry: false });
}

// Save the profile; the server answers with it and renews the session cookie.
export function useSaveProfile() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (form: ProfileForm) =>
      profileSchema.parse(await (await call("PUT", "/v1/me/profile", form)).json()),
    onSuccess: (profile) => client.setQueryData(ME, profile),
  });
}

// Start again as a guest. The page is emptied before it is left, so that the Back button cannot
// show this student's words to the next person.
function startOver(): void {
  document.body.replaceChildren();
  window.location.replace("/");
}

export async function signOut(): Promise<void> {
  await call("POST", "/auth/logout");
  startOver();
}

// Remove everything kept about the student; the server also ends the session.
export async function deleteMyData(): Promise<void> {
  await call("DELETE", "/v1/me");
  startOver();
}
