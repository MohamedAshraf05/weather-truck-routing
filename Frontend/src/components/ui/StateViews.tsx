import type { ReactNode } from "react";
import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";
import { Spinner } from "@/components/ui/Spinner";

interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  compact?: boolean;
}

export function ErrorState({
  title = "Something went wrong",
  message,
  onRetry,
  retryLabel = "Try again",
  compact = false,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={`flex flex-col items-center justify-center rounded-2xl border border-[#f3cdd0] bg-[#fff7f7] text-center ${
        compact ? "gap-2 px-4 py-5" : "gap-3 px-6 py-10"
      }`}
    >
      <span className="grid size-10 place-items-center rounded-full bg-[#fde7e9] text-[#b02a36]">
        <AlertTriangle size={18} />
      </span>
      <div>
        <p className="text-sm font-bold text-[#7c1f2a]">{title}</p>
        <p className="mx-auto mt-1 max-w-xl text-sm text-[#8a4048]">{message}</p>
      </div>
      {onRetry ? (
        <button type="button" className="btn btn-secondary !py-2 !text-xs" onClick={onRetry}>
          <RefreshCw size={14} />
          {retryLabel}
        </button>
      ) : null}
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description: string;
  icon?: ReactNode;
  action?: ReactNode;
}

export function EmptyState({ title, description, icon, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-[#c9dcd6] bg-[#f8fbfa] px-6 py-12 text-center">
      <span className="grid size-12 place-items-center rounded-2xl bg-brand-100 text-brand-700">
        {icon ?? <Inbox size={22} />}
      </span>
      <div>
        <p className="text-base font-bold text-ink-950">{title}</p>
        <p className="mx-auto mt-1 max-w-md text-sm text-muted">{description}</p>
      </div>
      {action}
    </div>
  );
}

export function AnalysisLoadingState({ label = "Analyzing corridor…" }: { label?: string }) {
  return (
    <div className="card overflow-hidden p-0" aria-live="polite">
      <div className="flex flex-wrap items-center gap-3 border-b border-[#e3ece9] bg-[#f6fbf9] px-5 py-4">
        <span className="grid size-9 place-items-center rounded-xl bg-brand-100 text-brand-700">
          <Spinner size={18} />
        </span>
        <div>
          <p className="text-sm font-bold text-ink-950">{label}</p>
          <p className="text-xs text-muted">
            Resolving locations, fetching forecast weather and scoring every checkpoint.
          </p>
        </div>
      </div>
      <div className="grid gap-4 p-5 lg:grid-cols-[360px_minmax(0,1fr)]">
        <div className="space-y-3">
          <div className="skeleton h-28 w-full" />
          <div className="skeleton h-36 w-full" />
          <div className="skeleton h-36 w-full" />
        </div>
        <div className="space-y-4">
          <div className="skeleton h-[420px] w-full !rounded-2xl" />
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="skeleton h-20 w-full" />
            <div className="skeleton h-20 w-full" />
            <div className="skeleton h-20 w-full" />
          </div>
        </div>
      </div>
    </div>
  );
}
