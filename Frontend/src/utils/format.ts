/** Human-friendly formatting helpers for API values. */

const DATE_TIME_FORMAT = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

const SHORT_TIME_FORMAT = new Intl.DateTimeFormat(undefined, {
  hour: "numeric",
  minute: "2-digit",
});

const SHORT_DATE_TIME_FORMAT = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

const DAY_FORMAT = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
});

export function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDateTime(value: string | null | undefined): string {
  const date = parseDate(value);
  return date ? DATE_TIME_FORMAT.format(date) : "—";
}

export function formatShortDateTime(value: string | null | undefined): string {
  const date = parseDate(value);
  return date ? SHORT_DATE_TIME_FORMAT.format(date) : "—";
}

export function formatTime(value: string | null | undefined): string {
  const date = parseDate(value);
  return date ? SHORT_TIME_FORMAT.format(date) : "—";
}

export function formatDay(value: string | null | undefined): string {
  const date = parseDate(value);
  return date ? DAY_FORMAT.format(date) : "—";
}

export function formatMiles(miles: number, fractionDigits = 0): string {
  if (!Number.isFinite(miles)) return "—";
  return `${miles.toLocaleString(undefined, {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  })} mi`;
}

export function formatCompactNumber(value: number, fractionDigits = 1): string {
  if (!Number.isFinite(value)) return "—";
  return value.toLocaleString(undefined, { maximumFractionDigits: fractionDigits });
}

export function formatDurationFromMinutes(minutes: number): string {
  if (!Number.isFinite(minutes) || minutes < 0) return "—";
  const totalMinutes = Math.round(minutes);
  const hours = Math.floor(totalMinutes / 60);
  const rest = totalMinutes % 60;
  if (hours === 0) return `${rest} min`;
  return `${hours} h ${rest.toString().padStart(2, "0")} min`;
}

export function formatDurationFromSeconds(seconds: number): string {
  return formatDurationFromMinutes(seconds / 60);
}

export function formatRiskScore(score: number): string {
  if (!Number.isFinite(score)) return "—";
  return score.toFixed(2);
}

export function formatWind(mph: number | null | undefined): string {
  return mph === null || mph === undefined ? "—" : `${formatCompactNumber(mph, 0)} mph`;
}

export function formatRain(inchesPerHour: number | null | undefined): string {
  return inchesPerHour === null || inchesPerHour === undefined
    ? "—"
    : `${inchesPerHour.toFixed(2)} in/h`;
}

export function formatSnow(inchesPerHour: number | null | undefined): string {
  return inchesPerHour === null || inchesPerHour === undefined
    ? "—"
    : `${inchesPerHour.toFixed(2)} in/h`;
}

export function formatPercent(value: number, total: number): string {
  if (!Number.isFinite(value) || !Number.isFinite(total) || total <= 0) return "0%";
  return `${Math.round((value / total) * 100)}%`;
}

export function formatHourOffset(hour: number): string {
  if (hour === 0) return "Now";
  if (hour === 24) return "+24 h";
  return `+${hour} h`;
}

export function formatDelta(value: number, unit: string, digits = 0): string {
  if (!Number.isFinite(value) || Math.abs(value) < 0.005) return `±0 ${unit}`;
  const sign = value > 0 ? "+" : "−";
  const abs = Math.abs(value);
  const formatted =
    digits === 0
      ? Math.round(abs).toLocaleString()
      : abs.toLocaleString(undefined, { maximumFractionDigits: digits });
  return `${sign}${formatted} ${unit}`;
}

export function titleCase(value: string): string {
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
