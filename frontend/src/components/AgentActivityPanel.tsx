import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  Circle,
  CircleDot,
  Clock3,
  LoaderCircle,
  Search,
  Wifi,
  WifiOff,
} from "lucide-react";
import type { CurriculumAgentActivityEvent, CurriculumAgentJob } from "../types";

type ConnectionStatus = "connecting" | "connected" | "reconnecting" | "closed" | "error";

type Props = {
  job: CurriculumAgentJob;
  connectionStatus: ConnectionStatus;
};

type TimelineStep = CurriculumAgentActivityEvent & { firstSequence: number };

function getRunStatus(job: CurriculumAgentJob) {
  if (job.status === "review_required") return "Waiting for faculty review";
  if (job.status === "failed") return "Failed";
  if (job.status === "published" || job.status === "completed") return "Completed";
  if (job.status === "rejected") return "Rejected";
  if (job.status === "publishing") return "Publishing approved curriculum";
  if (job.status === "changes_requested") return "Updating the draft";
  if (job.status === "queued") return "Queued";
  return "Working";
}

function formatDetailValue(value: unknown): string | null {
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    const items = value.filter(
      (item): item is string | number => typeof item === "string" || typeof item === "number",
    );
    return items.length ? items.join(", ") : null;
  }
  return null;
}

function humanizeKey(key: string) {
  return key.replace(/_/g, " ").replace(/\w\S*/g, (word: string) => word[0].toUpperCase() + word.slice(1));
}

function formatDuration(durationMs?: number | null) {
  if (durationMs == null) return null;
  if (durationMs < 1000) return `${durationMs} ms`;
  return `${(durationMs / 1000).toFixed(1)} s`;
}

function getValidationOutcome(step: TimelineStep) {
  if (step.status !== "completed") return null;
  if (step.stepId.startsWith("content_validation_")) {
    return step.details?.passed === false
      ? { label: "Needs attention", tone: "warning" as const }
      : { label: "Passed", tone: "success" as const };
  }
  if (step.stepId.startsWith("video_validation_")) {
    const count = typeof step.details?.video_count === "number" ? step.details.video_count : 0;
    return count > 0
      ? { label: `${count} available`, tone: "success" as const }
      : { label: "Optional · no matches", tone: "neutral" as const };
  }
  return null;
}

type ExecutionOutcome = "waiting" | "completed" | "failed" | "rejected";

function getExecutionOutcome(step: TimelineStep, job: CurriculumAgentJob): ExecutionOutcome | null {
  if (step.stepId !== "execution" || step.status !== "running") return null;
  if (job.status === "review_required") return "waiting";
  if (job.status === "completed" || job.status === "published") return "completed";
  if (job.status === "failed") return "failed";
  if (job.status === "rejected") return "rejected";
  return null;
}

function StepStatusIcon({ step, executionOutcome }: { step: TimelineStep; executionOutcome: ExecutionOutcome | null }) {
  if (executionOutcome === "waiting") return <CircleDot size={14} aria-hidden="true" />;
  if (executionOutcome === "completed") return <Check size={14} aria-hidden="true" />;
  if (executionOutcome === "failed" || executionOutcome === "rejected") {
    return <AlertTriangle size={14} aria-hidden="true" />;
  }
  if (step.status === "completed" && step.stepId.startsWith("content_validation_") &&
    step.details?.passed === false) {
    return <AlertTriangle size={14} aria-hidden="true" />;
  }
  if (step.status === "completed") return <Check size={14} aria-hidden="true" />;
  if (step.status === "failed" || step.status === "rejected") return <AlertTriangle size={14} aria-hidden="true" />;
  if (step.status === "waiting_approval") return <CircleDot size={14} aria-hidden="true" />;
  if (step.status === "running" || step.status === "publishing") {
    return <LoaderCircle size={14} className="animate-spin" aria-hidden="true" />;
  }
  return <Circle size={12} aria-hidden="true" />;
}

export default function AgentActivityPanel({ job, connectionStatus }: Props) {
  const [expanded, setExpanded] = useState(true);
  const [expandedSteps, setExpandedSteps] = useState<Set<string>>(() => new Set());
  const events = job.activityEvents ?? [];

  const timeline = useMemo(() => {
    const steps = new Map<string, TimelineStep>();
    for (const event of events) {
      if (!event.eventType.startsWith("step_") && !event.eventType.startsWith("execution_") &&
        event.eventType !== "approval_required" && event.eventType !== "approval_submitted") continue;
      const waitingReview = event.eventType === "approval_submitted"
        ? [...steps.entries()].reverse().find(([, step]) =>
          step.stepName === "Faculty review" && step.status === "waiting_approval",
        )
        : undefined;
      const stepId = waitingReview?.[0] ?? event.stepId;
      const existing = steps.get(stepId);
      steps.set(stepId, {
        ...event,
        stepId,
        firstSequence: existing?.firstSequence ?? event.sequence,
      });
    }
    return [...steps.values()].sort((left, right) => left.firstSequence - right.firstSequence);
  }, [events]);

  const isActive = ["queued", "running", "publishing", "changes_requested"].includes(job.status);
  const currentStep = [...timeline].reverse().find(
    (step) => step.status === "running" || step.status === "waiting_approval" || step.status === "publishing",
  );
  const searchSteps = timeline.filter((step) => step.stepId.startsWith("youtube_search_"));
  const searchTotal = searchSteps.find((step) => typeof step.details?.module_count === "number")
    ?.details.module_count;
  const settledSearches = searchSteps.filter(
    (step) => step.status === "completed" || step.status === "failed",
  ).length;
  const activeSearch = searchSteps.find((step) => step.status === "running");
  const connectionLabel = {
    connecting: "Connecting to live updates",
    connected: "Live updates connected",
    reconnecting: "Connection interrupted — reconnecting",
    closed: job.status === "review_required" ? "Ready for your review" : "Live updates stopped",
    error: "Live activity unavailable",
  }[connectionStatus];

  const toggleStep = (stepId: string) => {
    setExpandedSteps((current) => {
      const next = new Set(current);
      if (next.has(stepId)) next.delete(stepId);
      else next.add(stepId);
      return next;
    });
  };

  return (
    <section className="mt-4 overflow-hidden rounded-xl border border-primary/25 bg-black/30" aria-label="Curiosity AI activity">
      <header className="flex items-start justify-between gap-4 px-4 py-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h3 className="font-semibold text-[#f2efe8]">Curiosity AI</h3>
            <span className="text-sm text-primary/90">{getRunStatus(job)}</span>
          </div>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-primary/60" role="status" aria-live="polite">
            {connectionStatus === "connected" ? <Wifi size={13} aria-hidden="true" /> : <WifiOff size={13} aria-hidden="true" />}
            {connectionLabel}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setExpanded((value) => !value)}
          className="inline-flex shrink-0 items-center gap-1 rounded-md border border-primary/25 px-2 py-1 text-xs text-primary/80 hover:bg-primary/10"
          aria-expanded={expanded}
        >
          {expanded ? "Collapse" : "Activity"}
          {expanded ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
        </button>
      </header>

      {expanded && (
        <div className="border-t border-primary/15 px-4 py-4">
          {currentStep && (isActive || job.status === "review_required") && (
            <div className="mb-4 border-l-2 border-primary/60 pl-3">
              <p className="text-[10px] uppercase tracking-[0.16em] text-primary/65">Current activity</p>
              <p className="mt-1 font-medium text-[#f2efe8]">{currentStep.stepName}</p>
              <p className="mt-1 text-sm text-primary/75">{currentStep.message}</p>
            </div>
          )}
          {typeof searchTotal === "number" && searchTotal > 0 && (
            <div className="mb-4 rounded-lg border border-primary/20 bg-primary/5 p-3" role="status" aria-live="polite">
              <div className="flex items-center justify-between gap-3 text-xs">
                <span className="inline-flex items-center gap-2 font-medium text-[#f2efe8]">
                  <Search size={13} aria-hidden="true" />
                  Searching module videos
                </span>
                <span className="shrink-0 text-primary/70">
                  {activeSearch
                    ? `Module ${String(activeSearch.details?.module_number ?? "")} of ${searchTotal}`
                    : `${settledSearches} of ${searchTotal} modules checked`}
                </span>
              </div>
              <div
                className="mt-2 h-1.5 overflow-hidden rounded-full bg-primary/15"
                role="progressbar"
                aria-label="Module video search progress"
                aria-valuemin={0}
                aria-valuemax={searchTotal}
                aria-valuenow={settledSearches}
              >
                <div
                  className="h-full rounded-full bg-primary transition-[width]"
                  style={{ width: `${Math.min(100, (settledSearches / searchTotal) * 100)}%` }}
                />
              </div>
              {activeSearch && <p className="mt-2 text-xs text-primary/65">{activeSearch.message}</p>}
            </div>
          )}
          {job.status === "failed" && (
            <p role="alert" className="mb-4 rounded-lg border border-red-400/30 bg-red-950/25 p-3 text-sm text-red-100">
              The generation failed. Review the activity shown above and try again when ready.
            </p>
          )}
          {job.status === "review_required" && (
            <p className="mb-4 rounded-lg border border-primary/25 bg-primary/5 p-3 text-sm text-primary/90">
              The draft is ready. Review it below and approve, reject, or request changes.
            </p>
          )}

          {timeline.length === 0 ? (
            <p className="text-sm text-primary/65">
              {job.status === "queued"
                ? "The agent is starting…"
                : job.status === "review_required"
                  ? "The draft is ready for your review."
                  : isActive
                    ? "Waiting for live activity…"
                    : "No live activity in this session."}
            </p>
          ) : (
            <ol className="grid gap-1">
              {timeline.map((step) => {
                const isDetailsOpen = expandedSteps.has(step.stepId);
                const detailEntries = Object.entries(step.details ?? {})
                  .map(([key, value]) => [humanizeKey(key), formatDetailValue(value)] as const)
                  .filter((entry): entry is readonly [string, string] => entry[1] !== null);
                const duration = formatDuration(step.durationMs);
                const validationOutcome = getValidationOutcome(step);
                const executionOutcome = getExecutionOutcome(step, job);
                const executionOutcomeLabel = executionOutcome === "waiting"
                  ? "Awaiting faculty review"
                  : executionOutcome === "completed"
                    ? "Completed"
                    : executionOutcome === "failed"
                      ? "Failed"
                      : executionOutcome === "rejected"
                        ? "Rejected"
                        : null;
                return (
                  <li key={step.stepId} className="rounded-lg border border-transparent px-2 py-2 transition-colors hover:border-primary/10">
                    <div className="flex items-start gap-2">
                      <span className={`mt-0.5 ${step.status === "failed" || executionOutcome === "failed" || executionOutcome === "rejected" || validationOutcome?.tone === "warning" ? "text-amber-300" : step.status === "completed" || executionOutcome === "completed" ? "text-primary/65" : "text-primary"}`}>
                        <StepStatusIcon step={step} executionOutcome={executionOutcome} />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span className={`text-sm ${!executionOutcome && (step.status === "running" || step.status === "waiting_approval") ? "font-medium text-[#f2efe8]" : "text-primary/75"}`}>
                            {step.stepName}
                          </span>
                          {executionOutcomeLabel && (
                            <span className="rounded-full border border-primary/20 px-2 py-0.5 text-[10px] text-primary/70">
                              {executionOutcomeLabel}
                            </span>
                          )}
                          {validationOutcome && (
                            <span className={`rounded-full border px-2 py-0.5 text-[10px] ${
                              validationOutcome.tone === "success"
                                ? "border-emerald-300/20 text-emerald-200"
                                : validationOutcome.tone === "warning"
                                  ? "border-amber-300/20 text-amber-100"
                                  : "border-primary/20 text-primary/65"
                            }`}>
                              {validationOutcome.label}
                            </span>
                          )}
                          {duration && (
                            <span className="inline-flex items-center gap-1 text-[10px] text-primary/50">
                              <Clock3 size={11} aria-hidden="true" /> {duration}
                            </span>
                          )}
                        </div>
                        <p className="mt-0.5 text-xs text-primary/60">
                          {executionOutcome === "waiting"
                            ? "Generation is complete; the draft is waiting for faculty review."
                            : executionOutcome === "completed"
                              ? job.status === "published" ? "Curriculum was published." : "Curriculum generation is complete."
                              : executionOutcome === "failed"
                                ? "Curriculum generation failed."
                                : executionOutcome === "rejected"
                                  ? "The curriculum draft was rejected."
                                  : step.message}
                        </p>
                        {detailEntries.length > 0 && (
                          <button
                            type="button"
                            onClick={() => toggleStep(step.stepId)}
                            className="mt-1 text-[11px] text-primary/65 underline decoration-primary/30 underline-offset-2 hover:text-primary"
                            aria-expanded={isDetailsOpen}
                          >
                            {isDetailsOpen ? "Hide details" : "Details"}
                          </button>
                        )}
                        {isDetailsOpen && detailEntries.length > 0 && (
                          <dl className="mt-2 grid gap-1 border-l border-primary/20 pl-3 text-xs sm:grid-cols-2">
                            {detailEntries.map(([label, value]) => (
                              <div key={label} className="flex gap-2">
                                <dt className="text-primary/55">{label}:</dt>
                                <dd className="text-[#d7d1b5]">{value}</dd>
                              </div>
                            ))}
                          </dl>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </section>
  );
}
