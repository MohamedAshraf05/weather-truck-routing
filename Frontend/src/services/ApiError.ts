export type ApiErrorKind = "http" | "network" | "timeout" | "invalid_response";

interface ApiErrorInit {
  message: string;
  code: string;
  status?: number | null;
  details?: unknown;
  kind?: ApiErrorKind;
}

/** Normalised error type for every failed API request or response validation. */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number | null;
  readonly details: unknown;
  readonly kind: ApiErrorKind;

  constructor({
    message,
    code,
    status = null,
    details = null,
    kind = "http",
  }: ApiErrorInit) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
    this.kind = kind;
  }
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}
