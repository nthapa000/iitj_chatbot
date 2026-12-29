import { z } from "zod";

// Base address of the API; empty in development because Vite proxies /v1 to it.
export const API_URL: string = import.meta.env.VITE_API_URL ?? "";

// The one error envelope of the API (DESIGN section 8.4).
export const errorEnvelope = z.object({
  error: z.object({ code: z.string(), message: z.string(), request_id: z.string() }),
});

// A failed call, ready to show to the student.
export class ApiError extends Error {
  code: string;
  requestId: string | null;
  status: number | undefined;

  constructor(code: string, message: string, requestId: string | null, status?: number) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.requestId = requestId;
    this.status = status;
  }
}

// Read the error envelope of a failed response; fall back to a generic error.
export async function errorFromResponse(response: Response): Promise<ApiError> {
  const parsed = errorEnvelope.safeParse(await response.json().catch(() => null));
  if (!parsed.success)
    return new ApiError("UNKNOWN", `Request failed (${response.status})`, null, response.status);
  const { code, message, request_id } = parsed.data.error;
  return new ApiError(code, message, request_id, response.status);
}

// Call the API; a failure is thrown as an ApiError. A `body` is sent as JSON.
export async function call(method: string, path: string, body?: unknown): Promise<Response> {
  const sent = body === undefined ? {} : { body: JSON.stringify(body) };
  const headers: Record<string, string> =
    body === undefined ? {} : { "content-type": "application/json" };
  const response = await fetch(`${API_URL}${path}`, { method, headers, ...sent });
  if (!response.ok) throw await errorFromResponse(response);
  return response;
}

// GET a JSON answer and check it against what the API promises.
export async function getJson<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  return schema.parse(await (await call("GET", path)).json());
}
