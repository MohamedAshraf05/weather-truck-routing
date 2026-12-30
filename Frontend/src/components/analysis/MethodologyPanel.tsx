import type { ReactNode } from "react";
import {
  BookOpenCheck,
  CircleCheck,
  ClipboardList,
  Database,
  Gauge,
  Layers3,
  Scale,
  Truck,
} from "lucide-react";
import {
  LOAD_RULE_REFERENCES,
  RECOMMENDATION_PRIORITY_REFERENCES,
  RISK_RULE_REFERENCES,
} from "@/constants/riskRules";
import { RISK_META } from "@/constants/risk";
import type { TripDetail } from "@/types/api";
import { formatShortDateTime, titleCase } from "@/utils/format";

interface MethodologyPanelProps {
  trip: TripDetail;
}

function AccordionSection({
  icon,
  title,
  subtitle,
  defaultOpen = false,
  children,
}: {
  icon: ReactNode;
  title: string;
  subtitle?: string;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  return (
    <details open={defaultOpen} className="group border-b border-[#e4eeeb] last:border-b-0">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-5 py-3.5 transition hover:bg-[#f8fbfa] [&::-webkit-details-marker]:hidden">
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-700">
            {icon}
          </span>
          <span className="min-w-0">
            <span className="block text-sm font-bold text-ink-950">{title}</span>
            {subtitle ? <span className="block text-[11px] text-muted">{subtitle}</span> : null}
          </span>
        </span>
        <span className="grid size-7 shrink-0 place-items-center rounded-lg border border-[#dbe7e3] text-muted transition group-open:rotate-180">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
            <path d="M2.5 4.5 6 8l3.5-3.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      </summary>
      <div className="px-5 pb-5">{children}</div>
    </details>
  );
}

export function MethodologyPanel({ trip }: MethodologyPanelProps) {
  const metadata = trip.analysis_metadata;
  const providers = trip.providers;
  const weatherMeta = metadata.weather;
  const heatmapMeta = metadata.heatmap;

  return (
    <section className="card overflow-hidden" aria-label="Methodology and data provenance">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e4eeeb] bg-gradient-to-r from-[#f5faf8] to-white px-5 py-4">
        <div className="flex items-center gap-2.5">
          <span className="grid size-9 place-items-center rounded-xl bg-ink-900 text-white">
            <BookOpenCheck size={17} />
          </span>
          <div>
            <p className="eyebrow">Transparency</p>
            <h2 className="section-title mt-0.5">Methodology &amp; data provenance</h2>
          </div>
        </div>
        <span className="rounded-full bg-white px-2.5 py-1 text-[11px] font-bold text-[#42625e] ring-1 ring-[#d6e7e2]">
          Methodology v{trip.methodology_version}
        </span>
      </div>

      <AccordionSection
        icon={<Gauge size={16} />}
        title="Risk thresholds & load rules"
        subtitle="Exact bands used by the backend risk engine for wind, rain and snow"
        defaultOpen
      >
        <div className="space-y-4">
          <div className="scroll-thin overflow-x-auto rounded-2xl border border-[#e2ece9]">
            <table className="w-full min-w-[620px] border-collapse text-left text-xs">
              <thead>
                <tr className="bg-[#f6faf9] text-[10px] font-bold tracking-[0.06em] text-muted uppercase">
                  <th className="px-3 py-2.5">Condition</th>
                  {RISK_RULE_REFERENCES[0].bands.map((band) => (
                    <th key={band.key} className="px-3 py-2.5">
                      <span className="inline-flex items-center gap-1.5">
                        <span
                          className="size-2 rounded-full"
                          style={{ backgroundColor: RISK_META[band.key].color }}
                        />
                        {RISK_META[band.key].name}
                      </span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#edf3f1]">
                {RISK_RULE_REFERENCES.map((rule) => (
                  <tr key={rule.condition} className="bg-white">
                    <th scope="row" className="px-3 py-2.5 font-bold text-ink-900">
                      {rule.condition}
                      <span className="ml-1 text-[10px] font-medium text-muted">({rule.unit})</span>
                    </th>
                    {rule.bands.map((band) => (
                      <td key={band.key} className="px-3 py-2.5 font-semibold text-[#3e5a56] tabular-nums">
                        {band.label}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="rounded-2xl border border-[#e2ece9] bg-[#f8fbfa] p-3.5">
              <p className="flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
                <Truck size={12} /> Load-adjusted wind rules
              </p>
              <ul className="mt-2 space-y-2">
                {LOAD_RULE_REFERENCES.map((rule) => (
                  <li key={rule} className="flex items-start gap-2 text-xs leading-relaxed text-[#3e5a56]">
                    <CircleCheck size={13} className="mt-0.5 shrink-0 text-brand-600" />
                    {rule}
                  </li>
                ))}
              </ul>
              <p className="mt-2.5 border-t border-dashed border-[#dfeae6] pt-2 text-[11px] leading-relaxed text-muted">
                Checkpoints on this trip with a load rule applied:{" "}
                <span className="font-bold text-ink-900">
                  {weatherMeta?.load_rule_adjusted_checkpoints ??
                    trip.routes.reduce(
                      (sum, route) => sum + route.risk_summary.load_rule_adjusted_checkpoints,
                      0,
                    )}
                </span>
                .
              </p>
            </div>

            <div className="rounded-2xl border border-[#e2ece9] bg-[#f8fbfa] p-3.5">
              <p className="flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
                <Scale size={12} /> Recommendation priority
              </p>
              <ol className="mt-2 space-y-2">
                {RECOMMENDATION_PRIORITY_REFERENCES.map((rule, index) => (
                  <li key={rule} className="flex items-start gap-2 text-xs leading-relaxed text-[#3e5a56]">
                    <span className="grid size-4 shrink-0 place-items-center rounded-full bg-ink-900 text-[9px] font-extrabold text-white">
                      {index + 1}
                    </span>
                    {rule}
                  </li>
                ))}
              </ol>
              <p className="mt-2.5 border-t border-dashed border-[#dfeae6] pt-2 text-[11px] leading-relaxed text-muted">
                Routes touching No Travel risk are ineligible. Ties fall back to deterministic
                ordering by earlier alternative.
              </p>
            </div>
          </div>
        </div>
      </AccordionSection>

      <AccordionSection
        icon={<ClipboardList size={16} />}
        title="Documented assumptions"
        subtitle={`${trip.assumptions.length} methodology decisions surfaced by the API`}
      >
        <div className="grid gap-2.5 lg:grid-cols-2">
          {trip.assumptions.map((assumption) => (
            <article key={assumption.id} className="rounded-2xl border border-[#e2ece9] bg-[#fbfdfc] p-3.5">
              <p className="flex items-center gap-2 text-xs font-bold text-ink-950">
                <span className="grid size-5 place-items-center rounded-md bg-brand-100 text-[10px] font-extrabold text-brand-700">
                  {assumption.id}
                </span>
                {assumption.title}
              </p>
              <p className="mt-1.5 text-[11px] leading-relaxed text-[#4b6461]">{assumption.decision}</p>
            </article>
          ))}
        </div>
      </AccordionSection>

      <AccordionSection
        icon={<Database size={16} />}
        title="Providers & analysis metadata"
        subtitle="What the backend actually used for this trip"
      >
        <div className="grid gap-3 lg:grid-cols-2">
          <dl className="rounded-2xl border border-[#e2ece9] bg-[#fbfdfc] p-3.5 text-xs">
            <p className="mb-2 flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
              <Layers3 size={12} /> Providers
            </p>
            {[
              ["Routing", providers.routing ?? "—"],
              ["Routing profile", providers.routing_profile ?? "—"],
              ["Geocoding", providers.geocoding ?? "—"],
              ["Weather", providers.weather ?? "—"],
            ].map(([label, value]) => (
              <div
                key={label}
                className="flex items-center justify-between gap-3 border-b border-dashed border-[#e7efec] py-1.5 last:border-0"
              >
                <dt className="text-muted">{label}</dt>
                <dd className="text-right font-semibold text-ink-900">{value}</dd>
              </div>
            ))}
          </dl>

          <dl className="rounded-2xl border border-[#e2ece9] bg-[#fbfdfc] p-3.5 text-xs">
            <p className="mb-2 flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
              <Database size={12} /> Analysis
            </p>
            {[
              [
                "Alternatives",
                `${metadata.alternatives_returned ?? trip.routes.length} returned of ${
                  metadata.alternatives_requested ?? "—"
                } requested`,
              ],
              ["Total checkpoints", String(metadata.total_checkpoints ?? "—")],
              [
                "Forecast horizon",
                weatherMeta ? `${weatherMeta.forecast_horizon_days} days` : "—",
              ],
              [
                "Missing weather checkpoints",
                weatherMeta ? String(weatherMeta.checkpoints_with_missing_weather) : "—",
              ],
              [
                "Heatmap",
                heatmapMeta
                  ? heatmapMeta.status
                    ? `${titleCase(heatmapMeta.status)}${
                        heatmapMeta.cell_count ? ` · ${heatmapMeta.cell_count} cells` : ""
                      }${
                        heatmapMeta.forecast_horizon_hours
                          ? ` · ${heatmapMeta.forecast_horizon_hours} h`
                          : ""
                      }`
                    : "Available"
                  : "—",
              ],
              ["Trip created", formatShortDateTime(trip.created_at)],
            ].map(([label, value]) => (
              <div
                key={label}
                className="flex items-center justify-between gap-3 border-b border-dashed border-[#e7efec] py-1.5 last:border-0"
              >
                <dt className="text-muted">{label}</dt>
                <dd className="text-right font-semibold text-ink-900">{value}</dd>
              </div>
            ))}
          </dl>
        </div>

        {metadata.provider_limitations && metadata.provider_limitations.length > 0 ? (
          <div className="mt-3 rounded-2xl border border-[#f3dfb9] bg-[#fffaf0] p-3.5">
            <p className="text-[10px] font-bold tracking-[0.1em] text-[#7d5712] uppercase">
              Provider limitations noted
            </p>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11px] leading-relaxed text-[#6f5119]">
              {metadata.provider_limitations.map((limitation) => (
                <li key={limitation}>{limitation}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {heatmapMeta?.message ? (
          <p className="mt-3 rounded-2xl border border-[#e2ece9] bg-[#fbfdfc] px-3.5 py-3 text-[11px] leading-relaxed text-muted">
            <span className="font-bold text-ink-800">Heatmap note:</span> {heatmapMeta.message}
          </p>
        ) : null}
      </AccordionSection>
    </section>
  );
}
