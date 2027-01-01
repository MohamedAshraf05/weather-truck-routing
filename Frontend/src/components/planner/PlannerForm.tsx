import { useId, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  AlertCircle,
  ArrowRight,
  ChevronDown,
  Crosshair,
  LocateFixed,
  MapPin,
  Play,
  Route as RouteIcon,
  Sparkles,
  Truck,
  Weight,
} from "lucide-react";
import {
  CHECKPOINT_INTERVALS,
  DEFAULT_FORECAST_DAYS,
  DEFAULT_LOAD_WEIGHT_LBS,
  SAMPLE_TRIPS,
} from "@/constants/trip";
import { createTrip } from "@/services/tripsService";
import { useHealthContext } from "@/state/HealthContext";
import type { TripDetail } from "@/types/api";
import { describeError } from "@/utils/errors";
import {
  buildTripRequest,
  createInitialFormState,
  defaultDepartureLocal,
  mapServerErrors,
  type PlannerFormState,
  type LocationMode,
} from "@/utils/planner";
import { Spinner } from "@/components/ui/Spinner";

type FormErrors = Partial<Record<keyof PlannerFormState | "form", string>>;

interface PlannerFormProps {
  initialForm?: PlannerFormState;
  onCreated: (trip: TripDetail) => void;
  compact?: boolean;
}

interface FieldProps {
  label: string;
  htmlFor: string;
  error?: string;
  hint?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}

function Field({ label, htmlFor, error, hint, action, children, className = "" }: FieldProps) {
  return (
    <div className={className}>
      <div className="mb-1 flex items-center justify-between gap-2">
        <label htmlFor={htmlFor} className="field-label !mb-0">
          {label}
        </label>
        {action}
      </div>
      {children}
      {error ? (
        <p id={`${htmlFor}-error`} role="alert" className="mt-1 flex items-start gap-1 text-[11px] font-medium text-[#b02a36]">
          <AlertCircle size={12} className="mt-0.5 shrink-0" />
          {error}
        </p>
      ) : hint ? (
        <p className="mt-1 text-[11px] text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

function ModeToggle({
  mode,
  onChange,
  label,
}: {
  mode: LocationMode;
  onChange: (mode: LocationMode) => void;
  label: string;
}) {
  return (
    <div className="inline-flex items-center rounded-lg bg-[#eef4f2] p-0.5 text-[10px] font-bold">
      {(["address", "coordinates"] as const).map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={mode === option}
          onClick={() => onChange(option)}
          className={`rounded-md px-1.5 py-0.5 transition ${
            mode === option ? "bg-white text-ink-900 shadow-sm" : "text-[#6a817d] hover:text-ink-900"
          }`}
        >
          {option === "address" ? "Address" : "Coords"}
          <span className="sr-only"> for {label}</span>
        </button>
      ))}
    </div>
  );
}

export function PlannerForm({ initialForm, onCreated, compact = false }: PlannerFormProps) {
  const formId = useId();
  const formRef = useRef<HTMLFormElement | null>(null);
  const { health } = useHealthContext();
  const [form, setForm] = useState<PlannerFormState>(() => initialForm ?? createInitialFormState());
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const missingKeys = useMemo(() => {
    if (!health) return [];
    const missing: string[] = [];
    if (!health.configured.routing_api_key) missing.push("routing");
    if (!health.configured.geocoding_api_key) missing.push("geocoding");
    if (!health.configured.weather_api_key) missing.push("weather");
    return missing;
  }, [health]);

  const update = <K extends keyof PlannerFormState>(key: K, value: PlannerFormState[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
    setErrors((current) => {
      if (!current[key as keyof PlannerFormState] && !current.form) return current;
      const next = { ...current };
      delete next[key as keyof PlannerFormState];
      delete next.form;
      return next;
    });
    if (submitError) setSubmitError(null);
  };

  const applySample = (sample: (typeof SAMPLE_TRIPS)[number]) => {
    setForm((current) => ({
      ...current,
      originMode: "address",
      originAddress: sample.origin,
      originLabel: "",
      destinationMode: "address",
      destinationAddress: sample.destination,
      destinationLabel: "",
      departureLocal:
        new Date(current.departureLocal || 0).getTime() > Date.now()
          ? current.departureLocal
          : defaultDepartureLocal(),
    }));
    setErrors({});
    setSubmitError(null);
  };

  const id = (name: string) => `${formId}-${name}`;

  /** Move keyboard focus to the first invalid control after a failed submit. */
  const focusFirstError = (nextErrors: FormErrors) => {
    const fieldToInput: Array<[keyof PlannerFormState, string]> = [
      ["originAddress", id("origin")],
      ["originLatitude", id("origin-latitude")],
      ["originLongitude", id("origin-longitude")],
      ["destinationAddress", id("destination")],
      ["destinationLatitude", id("destination-latitude")],
      ["destinationLongitude", id("destination-longitude")],
      ["departureLocal", id("departure")],
      ["loadWeight", id("load")],
    ];
    const match = fieldToInput.find(([field]) => nextErrors[field]);
    if (!match) return;
    window.requestAnimationFrame(() => {
      const input = formRef.current?.querySelector<HTMLElement>(`#${CSS.escape(match[1])}`);
      if (!input) return;
      input.focus({ preventScroll: true });
      input.scrollIntoView({ block: "center", behavior: "smooth" });
    });
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitting) return;
    const validation = buildTripRequest(form);
    if (!validation.request) {
      setErrors(validation.formErrors);
      setSubmitError("Please fix the highlighted fields before analyzing.");
      focusFirstError(validation.formErrors);
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    setErrors({});
    try {
      const trip = await createTrip(validation.request);
      onCreated(trip);
    } catch (cause: unknown) {
      const mapped = mapServerErrors(cause, form);
      if (Object.keys(mapped).length > 0) {
        setErrors(mapped);
        setSubmitError(mapped.form ?? "The backend rejected some trip inputs. Review the highlighted fields.");
        focusFirstError(mapped);
      } else {
        setSubmitError(describeError(cause));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const forecastDays = health?.forecast_days ?? DEFAULT_FORECAST_DAYS;

  return (
    <form ref={formRef} onSubmit={handleSubmit} noValidate className={compact ? "" : "card overflow-hidden"}>
      {!compact ? (
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e4eeeb] bg-gradient-to-r from-[#f3faf8] via-white to-[#fdf7f2] px-5 py-4">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-brand-700 text-white shadow-[0_8px_20px_-10px_rgba(10,107,98,0.8)]">
              <RouteIcon size={20} />
            </span>
            <div>
              <h2 className="text-[15px] font-extrabold tracking-tight text-ink-950">
                Plan a weather-aware trip
              </h2>
              <p className="text-xs text-muted">
                Compare up to three routes using real forecast weather and your load profile.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-muted">
            <Sparkles size={13} className="text-brand-600" />
            Priority: severe miles → high miles → avg risk → travel time
          </div>
        </div>
      ) : null}

      <div className={compact ? "p-4" : "p-5"}>
        <datalist id="spotter-sample-locations">
          {SAMPLE_TRIPS.flatMap((trip) => [trip.origin, trip.destination]).map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>

        <div className="grid gap-4 xl:grid-cols-12">
          {/* Origin */}
          <div className="xl:col-span-3">
            <Field
              label="Origin"
              htmlFor={form.originMode === "address" ? id("origin") : id("origin-latitude")}
              error={errors.originAddress ?? errors.originLatitude}
              action={
                <ModeToggle
                  mode={form.originMode}
                  label="origin"
                  onChange={(mode) => update("originMode", mode)}
                />
              }
            >
              {form.originMode === "address" ? (
                <div className="relative">
                  <LocateFixed
                    size={16}
                    className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-brand-600"
                  />
                  <input
                    id={id("origin")}
                    name="origin"
                    list="spotter-sample-locations"
                    className="field-input field-input-with-icon"
                    placeholder="Start city or address"
                    value={form.originAddress}
                    maxLength={300}
                    aria-invalid={Boolean(errors.originAddress)}
                    aria-describedby={errors.originAddress ? `${id("origin")}-error` : undefined}
                    onChange={(event) => update("originAddress", event.target.value)}
                    autoComplete="off"
                  />
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-2">
                  <input
                    id={id("origin-latitude")}
                    name="originLatitude"
                    inputMode="decimal"
                    className="field-input"
                    placeholder="Latitude"
                    value={form.originLatitude}
                    aria-label="Origin latitude"
                    aria-invalid={Boolean(errors.originLatitude)}
                    aria-describedby={errors.originLatitude ? `${id("origin-latitude")}-error` : undefined}
                    onChange={(event) => update("originLatitude", event.target.value)}
                  />
                  <input
                    id={id("origin-longitude")}
                    name="originLongitude"
                    inputMode="decimal"
                    className="field-input"
                    placeholder="Longitude"
                    value={form.originLongitude}
                    aria-label="Origin longitude"
                    aria-invalid={Boolean(errors.originLongitude)}
                    onChange={(event) => update("originLongitude", event.target.value)}
                  />
                  {errors.originLongitude ? (
                    <p className="col-span-2 text-[11px] font-medium text-[#b02a36]">
                      {errors.originLongitude}
                    </p>
                  ) : null}
                </div>
              )}
            </Field>
          </div>

          {/* Destination */}
          <div className="xl:col-span-3">
            <Field
              label="Destination"
              htmlFor={form.destinationMode === "address" ? id("destination") : id("destination-latitude")}
              error={errors.destinationAddress ?? errors.destinationLatitude}
              action={
                <ModeToggle
                  mode={form.destinationMode}
                  label="destination"
                  onChange={(mode) => update("destinationMode", mode)}
                />
              }
            >
              {form.destinationMode === "address" ? (
                <div className="relative">
                  <MapPin
                    size={16}
                    className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-[#d2683f]"
                  />
                  <input
                    id={id("destination")}
                    name="destination"
                    list="spotter-sample-locations"
                    className="field-input field-input-with-icon"
                    placeholder="End city or address"
                    value={form.destinationAddress}
                    maxLength={300}
                    aria-invalid={Boolean(errors.destinationAddress)}
                    aria-describedby={
                      errors.destinationAddress ? `${id("destination")}-error` : undefined
                    }
                    onChange={(event) => update("destinationAddress", event.target.value)}
                    autoComplete="off"
                  />
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-2">
                  <input
                    id={id("destination-latitude")}
                    name="destinationLatitude"
                    inputMode="decimal"
                    className="field-input"
                    placeholder="Latitude"
                    value={form.destinationLatitude}
                    aria-label="Destination latitude"
                    aria-invalid={Boolean(errors.destinationLatitude)}
                    onChange={(event) => update("destinationLatitude", event.target.value)}
                  />
                  <input
                    id={id("destination-longitude")}
                    name="destinationLongitude"
                    inputMode="decimal"
                    className="field-input"
                    placeholder="Longitude"
                    value={form.destinationLongitude}
                    aria-label="Destination longitude"
                    aria-invalid={Boolean(errors.destinationLongitude)}
                    onChange={(event) => update("destinationLongitude", event.target.value)}
                  />
                  {errors.destinationLongitude ? (
                    <p className="col-span-2 text-[11px] font-medium text-[#b02a36]">
                      {errors.destinationLongitude}
                    </p>
                  ) : null}
                </div>
              )}
            </Field>
          </div>

          {/* Departure */}
          <div className="xl:col-span-2">
            <Field
              label="Departure"
              htmlFor={id("departure")}
              error={errors.departureLocal}
              hint={`Local time · within ${forecastDays} days`}
            >
              <input
                id={id("departure")}
                name="departure"
                type="datetime-local"
                className="field-input !px-2.5"
                value={form.departureLocal}
                aria-invalid={Boolean(errors.departureLocal)}
                aria-describedby={errors.departureLocal ? `${id("departure")}-error` : undefined}
                onChange={(event) => update("departureLocal", event.target.value)}
              />
            </Field>
          </div>

          {/* Load */}
          <div className="xl:col-span-2">
            <Field
              label="Load weight"
              htmlFor={id("load")}
              error={errors.loadWeight}
              hint="Pounds · adjusts wind rules"
            >
              <div className="relative">
                <Weight
                  size={15}
                  className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted"
                />
                <input
                  id={id("load")}
                  name="loadWeight"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  step={100}
                  className="field-input field-input-with-icon !pr-9"
                  value={form.loadWeight}
                  aria-invalid={Boolean(errors.loadWeight)}
                  aria-describedby={errors.loadWeight ? `${id("load")}-error` : undefined}
                  onChange={(event) => update("loadWeight", event.target.value)}
                />
                <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-[11px] font-semibold text-muted">
                  lb
                </span>
              </div>
            </Field>
          </div>

          {/* Submit */}
          <div className="flex items-end xl:col-span-2">
            <button type="submit" className="btn btn-primary h-[2.7rem] w-full" disabled={submitting}>
              {submitting ? (
                <>
                  <Spinner size={16} />
                  Analyzing…
                </>
              ) : (
                <>
                  <Play size={15} fill="currentColor" />
                  Analyze route
                </>
              )}
            </button>
          </div>
        </div>

        {/* Advanced row: checkpoint interval + samples */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-dashed border-[#e0ebe7] pt-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex items-center gap-1.5 text-xs font-bold text-ink-800">
              <Truck size={14} className="text-brand-600" />
              Checkpoints every
            </span>
            <div className="segment" role="group" aria-label="Checkpoint interval">
              {CHECKPOINT_INTERVALS.map((interval) => (
                <button
                  key={interval}
                  type="button"
                  aria-pressed={form.checkpointInterval === interval}
                  onClick={() => update("checkpointInterval", interval)}
                >
                  {interval} mi
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setShowAdvanced((value) => !value)}
              aria-expanded={showAdvanced}
              className="inline-flex items-center gap-1 rounded-lg px-1.5 py-1 text-xs font-semibold text-muted transition hover:text-ink-900"
            >
              <ChevronDown
                size={14}
                className={`transition-transform ${showAdvanced ? "rotate-180" : ""}`}
              />
              {showAdvanced ? "Hide options" : "More options"}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-semibold text-muted">Try:</span>
            {SAMPLE_TRIPS.map((sample) => (
              <button
                key={`${sample.origin}-${sample.destination}`}
                type="button"
                className="chip !py-1 !text-[11px]"
                onClick={() => applySample(sample)}
                disabled={submitting}
              >
                {sample.origin.split(",")[0]}
                <ArrowRight size={11} className="text-brand-600" />
                {sample.destination.split(",")[0]}
              </button>
            ))}
          </div>
        </div>

        {showAdvanced ? (
          <div className="animate-rise mt-4 grid gap-4 rounded-2xl border border-[#e0ebe7] bg-[#f8fbfa] p-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <p className="text-[11px] leading-relaxed text-muted">
                <span className="font-bold text-ink-800">Coordinate mode</span> sends exact
                latitude / longitude points (WGS84) to the backend instead of geocoding an address —
                useful for terminals, depots or rural junctions. Optional labels are stored with
                the trip itinerary.
              </p>
            </div>
            {form.originMode === "coordinates" ? (
              <Field label="Origin label (optional)" htmlFor={id("origin-label")}>
                <input
                  id={id("origin-label")}
                  className="field-input"
                  placeholder="e.g. Denver depot"
                  value={form.originLabel}
                  maxLength={255}
                  onChange={(event) => update("originLabel", event.target.value)}
                />
              </Field>
            ) : null}
            {form.destinationMode === "coordinates" ? (
              <Field label="Destination label (optional)" htmlFor={id("destination-label")}>
                <input
                  id={id("destination-label")}
                  className="field-input"
                  placeholder="e.g. Kansas City yard"
                  value={form.destinationLabel}
                  maxLength={255}
                  onChange={(event) => update("destinationLabel", event.target.value)}
                />
              </Field>
            ) : null}
            <div className="sm:col-span-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
              <span>
                Default load profile is {DEFAULT_LOAD_WEIGHT_LBS.toLocaleString()} lb. Heavier loads
                trigger stricter wind thresholds at 30,000 lb and 40,000 lb.
              </span>
              <button
                type="button"
                className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:text-brand-600"
                onClick={() => update("loadWeight", String(DEFAULT_LOAD_WEIGHT_LBS))}
              >
                <Crosshair size={12} />
                Reset to {DEFAULT_LOAD_WEIGHT_LBS.toLocaleString()} lb
              </button>
            </div>
          </div>
        ) : null}

        {missingKeys.length > 0 ? (
          <div className="mt-4 flex items-start gap-2 rounded-xl border border-[#f3dfb9] bg-[#fffaf0] px-3 py-2.5 text-xs leading-relaxed text-[#7d5712]">
            <AlertCircle size={14} className="mt-0.5 shrink-0" />
            <span>
              The backend reports missing configuration for{" "}
              <span className="font-semibold">{missingKeys.join(", ")}</span>. Trip analysis needs
              those providers configured in the backend environment before live requests can
              succeed.
            </span>
          </div>
        ) : null}

        {submitError ? (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2 rounded-xl border border-[#f3cdd0] bg-[#fff5f5] px-3.5 py-3 text-sm text-[#8a2530]"
          >
            <AlertCircle size={16} className="mt-0.5 shrink-0" />
            <div>
              <p className="font-bold">Analysis could not be completed</p>
              <p className="mt-0.5 text-[13px] leading-relaxed">{submitError}</p>
            </div>
          </div>
        ) : null}

        {errors.checkpointInterval ? (
          <p className="mt-2 text-[11px] font-medium text-[#b02a36]">{errors.checkpointInterval}</p>
        ) : null}
      </div>
    </form>
  );
}
