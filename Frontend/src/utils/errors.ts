import { ApiError } from "@/services/ApiError";

export interface FieldErrors {
  [field: string]: string[];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function collectMessages(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(collectMessages);
  if (isRecord(value)) return Object.values(value).flatMap(collectMessages);
  return [];
}

/** Turn DRF validation `details` into per-field messages. */
export function extractFieldErrors(error: unknown): FieldErrors {
  if (!(error instanceof ApiError) || !isRecord(error.details)) return {};
  const result: FieldErrors = {};
  for (const [field, value] of Object.entries(error.details)) {
    const messages = collectMessages(value);
    if (messages.length > 0) result[field] = messages;
  }
  return result;
}

export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "An unexpected error occurred.";
}

export function firstFieldError(errors: FieldErrors, field: string): string | undefined {
  return errors[field]?.[0];
}
