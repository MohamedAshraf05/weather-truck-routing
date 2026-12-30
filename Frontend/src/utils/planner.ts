import {
  DEFAULT_CHECKPOINT_INTERVAL,
  DEFAULT_LOAD_WEIGHT_LBS,
  MAX_LOAD_WEIGHT_LBS,
  SAMPLE_TRIPS,
} from "@/constants/trip";
import { extractFieldErrors } from "@/utils/errors";
import type { CreateTripRequest } from "@/types/api";

export type LocationMode = "address" | "coordinates";

export interface PlannerFormState {
  originMode: LocationMode;
  originAddress: string;
  originLatitude: string;
  originLongitude: string;
  originLabel: string;
  destinationMode: LocationMode;
  destinationAddress: string;
  destinationLatitude: string;
  destinationLongitude: string;
  destinationLabel: string;
  /** Value for `<input type="datetime-local">` in the browser's timezone. */
  departureLocal: string;
  loadWeight: string;
  checkpointInterval: number;
}

export function toLocalInputValue(date: Date): string {
  const pad = (value: number) => value.toString().padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}

export function defaultDepartureLocal(): string {
  const date = new Date(Date.now() + 30 * 60 * 1000);
  date.setSeconds(0, 0);
  date.setMinutes(Math.ceil(date.getMinutes() / 15) * 15);
  return toLocalInputValue(date);
}

export function createInitialFormState(): PlannerFormState {
  const sample = SAMPLE_TRIPS[0];
  return {
    originMode: "address",
    originAddress: sample.origin,
    originLatitude: "39.7392",
    originLongitude: "-104.9903",
    originLabel: "",
    destinationMode: "address",
    destinationAddress: sample.destination,
    destinationLatitude: "39.0997",
    destinationLongitude: "-94.5786",
    destinationLabel: "",
    departureLocal: defaultDepartureLocal(),
    loadWeight: String(DEFAULT_LOAD_WEIGHT_LBS),
    checkpointInterval: DEFAULT_CHECKPOINT_INTERVAL,
  };
}

function parseNumber(raw: string): number | null {
  if (!raw.trim()) return null;
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

export interface PlannerValidationResult {
  request?: CreateTripRequest;
  /** Map from API field name to the form field that should show the message. */
  formErrors: Partial<Record<keyof PlannerFormState | "form", string>>;
}

/** Validate the planner form client-side and build the POST /trips/ request body. */
export function buildTripRequest(form: PlannerFormState): PlannerValidationResult {
  const errors: Partial<Record<keyof PlannerFormState | "form", string>> = {};

  const buildLocation = (
    mode: LocationMode,
    address: string,
    latitude: string,
    longitude: string,
    label: string,
    prefix: "origin" | "destination",
  ): CreateTripRequest["origin"] | null => {
    if (mode === "address") {
      const trimmed = address.trim();
      if (!trimmed) {
        errors[`${prefix}Address`] = "Enter an address, city and state, or place name.";
        return null;
      }
      if (trimmed.length > 300) {
        errors[`${prefix}Address`] = "Address must be at most 300 characters.";
        return null;
      }
      return trimmed;
    }
    const lat = parseNumber(latitude);
    const lon = parseNumber(longitude);
    if (lat === null || lat < -90 || lat > 90) {
      errors[`${prefix}Latitude`] = "Latitude must be a number between -90 and 90.";
    }
    if (lon === null || lon < -180 || lon > 180) {
      errors[`${prefix}Longitude`] = "Longitude must be a number between -180 and 180.";
    }
    if (lat === null || lon === null || errors[`${prefix}Latitude`] || errors[`${prefix}Longitude`]) {
      return null;
    }
    const trimmedLabel = label.trim();
    return trimmedLabel ? { latitude: lat, longitude: lon, label: trimmedLabel } : { latitude: lat, longitude: lon };
  };

  const origin = buildLocation(
    form.originMode,
    form.originAddress,
    form.originLatitude,
    form.originLongitude,
    form.originLabel,
    "origin",
  );
  const destination = buildLocation(
    form.destinationMode,
    form.destinationAddress,
    form.destinationLatitude,
    form.destinationLongitude,
    form.destinationLabel,
    "destination",
  );

  let departureIso: string | null = null;
  const departureDate = form.departureLocal ? new Date(form.departureLocal) : null;
  if (!departureDate || Number.isNaN(departureDate.getTime())) {
    errors.departureLocal = "Choose a departure date and time.";
  } else {
    departureIso = departureDate.toISOString();
    // Allow one minute of clock skew, mirroring the backend tolerance.
    if (departureDate.getTime() < Date.now() - 60_000) {
      errors.departureLocal = "Departure time cannot be in the past.";
    }
  }

  const loadWeight = parseNumber(form.loadWeight);
  if (loadWeight === null || loadWeight <= 0) {
    errors.loadWeight = "Enter a load weight greater than 0 lb.";
  } else if (loadWeight > MAX_LOAD_WEIGHT_LBS) {
    errors.loadWeight = `Load weight cannot exceed ${MAX_LOAD_WEIGHT_LBS.toLocaleString()} lb.`;
  }

  if (![10, 25, 50].includes(form.checkpointInterval)) {
    errors.checkpointInterval = "Checkpoint interval must be 10, 25 or 50 miles.";
  }

  if (
    origin !== null &&
    destination !== null &&
    form.originMode === "address" &&
    form.destinationMode === "address" &&
    form.originAddress.trim().toLowerCase() === form.destinationAddress.trim().toLowerCase()
  ) {
    errors.destinationAddress = "Origin and destination must be different locations.";
  }

  if (Object.keys(errors).length > 0 || !origin || !destination || !departureIso || loadWeight === null) {
    return { formErrors: errors };
  }

  return {
    request: {
      origin,
      destination,
      departure_time: departureIso,
      load_weight_lbs: loadWeight,
      checkpoint_interval_miles: form.checkpointInterval,
    },
    formErrors: {},
  };
}

/** Map backend DRF field errors onto planner form controls. */
export function mapServerErrors(error: unknown, form: PlannerFormState): Partial<Record<keyof PlannerFormState | "form", string>> {
  const fieldErrors = extractFieldErrors(error);
  const mapped: Partial<Record<keyof PlannerFormState | "form", string>> = {};

  const assign = (apiField: string, formField: keyof PlannerFormState) => {
    const message = fieldErrors[apiField]?.[0];
    if (message) mapped[formField] = message;
  };

  assign("origin", form.originMode === "address" ? "originAddress" : "originLatitude");
  assign("destination", form.destinationMode === "address" ? "destinationAddress" : "destinationLatitude");
  assign("departure_time", "departureLocal");
  assign("load_weight_lbs", "loadWeight");
  assign("checkpoint_interval_miles", "checkpointInterval");
  const formLevel = fieldErrors.non_field_errors?.[0] ?? fieldErrors.detail?.[0];
  if (formLevel) mapped.form = formLevel;
  if (Object.keys(mapped).length === 0 && fieldErrors.destination?.[0]) {
    mapped[form.destinationMode === "address" ? "destinationAddress" : "destinationLatitude"] =
      fieldErrors.destination[0];
  }
  return mapped;
}

/** Convert a departure ISO string back into a local datetime-input value. */
export function isoToLocalInput(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "" : toLocalInputValue(date);
}
