import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  Circle,
  CircleDot,
  Clock3,
  FileText,
  Lightbulb,
  LoaderCircle,
  Minus,
  Search,
  ShieldCheck,
  Sparkles,
  UserRoundCheck,
  Wifi,
  WifiOff,
  Wrench,
} from "lucide-react";
import type { CurriculumAgentActivityEvent, CurriculumAgentJob } from "../types";

type ConnectionStatus = "connecting" | "connected" | "reconnecting" | "closed" | "error";

type Props = {
  job: CurriculumAgentJob;
  connectionStatus: ConnectionStatus;
};

type ActivityStatus = CurriculumAgentActivityEvent["status"] | "pending" | "skipped";
type TimelineStep = Omit<CurriculumAgentActivityEvent, "status"> & {
  status: ActivityStatus;
  firstSequence: number;
};

function getRunStatus(job: CurriculumAgentJob) {
  if (job.status === "review_required") return "Waiting";
  if (job.status === "failed") return "Failed";
  if (job.status === "published" || job.status === "completed") return "Completed";
  if (job.status === "rejected") return "Rejected";
  if (job.status === "publishing" || job.status === "changes_requested") return "Working";
  if (job.status === "queued") return "Queued";
  return "Working";
}

function getActivityStatus(
  step: Pick<TimelineStep, "stepId" | "status"> | Pick<CurriculumAgentActivityEvent, "stepId" | "status">,
  job: CurriculumAgentJob,
): ActivityStatus {
  if (
    step.status === "completed" &&
    step.stepId.startsWith("video_validation_") &&
    job.validationResult?.video?.status === "skipped"
  ) {
    return "skipped";
  }
  return step.status;
}

function getActivityStatusLabel(status: ActivityStatus) {
  if (status === "running" || status === "publishing") return "Working";
  if (status === "waiting_approval") return "Waiting";
  if (status === "completed") return "Completed";
  if (status === "failed") return "Failed";
  if (status === "rejected") return "Rejected";
  if (status === "skipped") return "Skipped";
  if (status === "queued" || status === "pending") return "Pending";
  return "Working";
}

function ActivityTypeIcon({ stepId }: { stepId: string }) {
  const id = stepId.toLowerCase();
  if (id.includes("source_documents") || id.includes("material")) return <FileText size={14} aria-hidden="true" />;
  if (id.includes("youtube") || id.includes("video")) return <Search size={14} aria-hidden="true" />;
  if (id.includes("validation")) return <ShieldCheck size={14} aria-hidden="true" />;
  if (id.includes("planning") || id.includes("objective")) return <Lightbulb size={14} aria-hidden="true" />;
  if (id.includes("faculty_review") || id.includes("approval")) return <UserRoundCheck size={14} aria-hidden="true" />;
  if (id.includes("curriculum")) return <Sparkles size={14} aria-hidden="true" />;
  return <Wrench size={14} aria-hidden="true" />;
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

function getValidationOutcome(step: TimelineStep, status: ActivityStatus) {
  if (status !== "completed" && status !== "skipped") return null;
  if (step.stepId.startsWith("content_validation_")) {
    if (typeof step.details?.passed !== "boolean") return null;
    return step.details.passed
      ? { label: "Passed", tone: "success" as const }
      : { label: "Needs attention", tone: "warning" as const };
  }
  if (step.stepId.startsWith("video_validation_")) {
    const count = typeof step.details?.video_count === "number" ? step.details.video_count : null;
    if (status === "skipped") return { label: "Optional · skipped", tone: "neutral" as const };
    if (count === null) return null;
    return count > 0
      ? { label: `${count} available`, tone: "success" as const }
      : { label: "Optional · no matches", tone: "neutral" as const };
  }
  return null;
}

function StepStatusIcon({ status }: { status: ActivityStatus }) {
  if (status === "waiting_approval") return <CircleDot size={14} aria-hidden="true" />;
  if (status === "completed") return <Check size={14} aria-hidden="true" />;
  if (status === "failed" || status === "rejected") {
    return <AlertTriangle size={14} aria-hidden="true" />;
  }
  if (status === "running" || status === "publishing") {
    return <LoaderCircle size={14} className="animate-spin" aria-hidden="true" />;
  }
  if (status === "skipped") return <Minus size={13} aria-hidden="true" />;
  return <Circle size={12} aria-hidden="true" />;
}

export default function AgentActivityPanel({ job, connectionStatus }: Props) {
  const [expanded, setExpanded] = useState(true);
  const [expandedSteps, setExpandedSteps] = useState<Set<string>>(() => new Set());
  const events = job.activityEvents ?? [];

  const { timeline, finalEvent } = useMemo(() => {
    const uniqueEvents = new Map<number, CurriculumAgentActivityEvent>();
    for (const event of events) uniqueEvents.set(event.sequence, event);
    const orderedEvents = [...uniqueEvents.values()].sort((left, right) => left.sequence - right.sequence);
    const executionEvents = orderedEvents.filter((event) =>
      ["execution_completed", "execution_failed", "execution_rejected"].includes(event.eventType),
    );
    const steps = new Map<string, TimelineStep>();
    for (const event of orderedEvents) {
      if (!event.eventType.startsWith("step_") &&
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
        details: { ...existing?.details, ...(event.details ?? {}) },
        firstSequence: existing?.firstSequence ?? event.sequence,
      });
    }
    return {
      timeline: [...steps.values()].sort((left, right) => left.firstSequence - right.firstSequence),
      finalEvent: executionEvents[executionEvents.length - 1] ?? null,
    };
  }, [events]);

  const isActive = ["queued", "running", "publishing", "changes_requested"].includes(job.status);
  const currentStep = [...timeline].reverse().find(
    (step) => step.status === "running" || step.status === "waiting_approval" || step.status === "publishing",
  );
  const searchSteps = timeline.filter((step) => step.stepId.startsWith("youtube_search_"));
  const searchTotal = searchSteps.find((step) => typeof step.details?.module_count === "number")
    ?.details.module_count;
  const latestSearchByModule = new Map<number, TimelineStep>();
  for (const step of searchSteps) {
    const moduleNumber = step.details?.module_number;
    if (typeof moduleNumber === "number") latestSearchByModule.set(moduleNumber, step);
  }
  const settledSearches = [...latestSearchByModule.values()].filter(
    (step) => ["completed", "failed", "skipped"].includes(getActivityStatus(step, job)),
  ).length;
  const connectionLabel = {
    connecting: "Connecting to live updates",
    connected: "Live updates connected",
    reconnecting: "Connection interrupted — reconnecting",
    closed: isActive ? "Live updates stopped" : "Run history saved",
    error: "Live activity unavailable",
  }[connectionStatus];
  const finalDetailEntries = finalEvent
    ? Object.entries({
        ...finalEvent.details,
        ...(job.status === "failed" && job.errorDetails
          ? { error_message: job.errorDetails.message }
          : {}),
      })
        .map(([key, value]) => [humanizeKey(key), formatDetailValue(value)] as const)
        .filter((entry): entry is readonly [string, string] => entry[1] !== null)
    : [];
  const finalDetailsOpen = finalEvent
    ? expandedSteps.has(`final-${finalEvent.sequence}`)
    : false;

  const toggleStep = (stepId: string) => {
    setExpandedSteps((current) => {
      const next = new Set(current);
      if (next.has(stepId)) next.delete(stepId);
      else next.add(stepId);
      return next;
    });
  };

  return (
    <section className="overflow-hidden rounded-2xl border border-white/10 bg-[#111] shadow-lg" aria-label="Curiosity AI activity">
      <header className="flex items-start justify-between gap-4 bg-white/[0.025] px-4 py-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h3 className="inline-flex items-center gap-2 font-semibold text-[#f2efe8]">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-primary/20 bg-primary/10 text-primary">
                <Sparkles size={14} aria-hidden="true" />
              </span>
              Curiosity agent
            </h3>
            <span className="rounded-full border border-white/10 bg-black/20 px-2.5 py-1 text-xs text-primary/90">
              <span
                className={`mr-1.5 inline-block h-1.5 w-1.5 rounded-full ${
                  isActive && connectionStatus === "connected" ? "bg-emerald-400" : "bg-primary/60"
                }`}
                aria-hidden="true"
              />
              {getRunStatus(job)}
            </span>
          </div>
          <p className="mt-2 flex items-center gap-1.5 text-xs text-primary/55" role="status" aria-live="polite">
            {connectionStatus === "connected" ? <Wifi size={13} aria-hidden="true" /> : <WifiOff size={13} aria-hidden="true" />}
            {connectionLabel}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setExpanded((value) => !value)}
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1.5 text-xs text-primary/80 transition-colors hover:bg-white/5"
          aria-expanded={expanded}
        >
          {expanded ? "Collapse" : "Activity"}
          {expanded ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
        </button>
      </header>

      {expanded && (
        <div className="border-t border-white/[0.07] px-3 py-3 sm:px-4">
          {typeof searchTotal === "number" && searchTotal > 0 && (
            <p className="mb-2 flex items-center gap-2 px-2 text-xs text-primary/65" role="status" aria-live="polite">
              <span className="inline-flex items-center gap-2">
                  <Search size={13} aria-hidden="true" />
                Video searches
              </span>
              <span>{settledSearches} of {searchTotal} modules checked</span>
              {currentStep?.stepId.startsWith("youtube_search_") && (
                <span className="truncate text-primary/45">{currentStep.message}</span>
              )}
            </p>
          )}

          {timeline.length === 0 ? (
            <p className={`px-2 py-3 text-sm ${job.status === "failed" ? "text-red-200" : "text-primary/65"}`} role={job.status === "failed" ? "alert" : undefined}>
              {job.status === "queued"
                ? "The agent is queued and waiting to start."
                : isActive
                  ? "Waiting for the first live activity update."
                  : job.status === "failed"
                    ? job.errorDetails?.message ?? "The agent run failed."
                    : "No activity details were recorded for this run."}
            </p>
          ) : (
            <ol className="relative grid gap-0.5">
              <span className="absolute bottom-4 left-[18px] top-4 w-px bg-white/10" aria-hidden="true" />
              {timeline.map((step) => {
                const isDetailsOpen = expandedSteps.has(step.stepId);
                const detailEntries = Object.entries(step.details ?? {})
                  .map(([key, value]) => [humanizeKey(key), formatDetailValue(value)] as const)
                  .filter((entry): entry is readonly [string, string] => entry[1] !== null);
                const duration = formatDuration(step.durationMs);
                const activityStatus = getActivityStatus(step, job);
                const validationOutcome = getValidationOutcome(step, activityStatus);
                const isCurrent = step.stepId === currentStep?.stepId;
                const iconTone = activityStatus === "failed" || activityStatus === "rejected"
                  ? "text-red-300"
                  : activityStatus === "waiting_approval"
                    ? "text-amber-200"
                    : activityStatus === "completed"
                      ? "text-primary/55"
                      : activityStatus === "skipped"
                        ? "text-primary/40"
                        : "text-primary";
                return (
                  <li
                    key={step.stepId}
                    className={`relative rounded-lg py-2 pl-9 pr-2 transition-colors ${isCurrent ? "bg-white/[0.035]" : ""}`}
                  >
                    <span className="absolute left-[7px] top-2 flex h-6 w-6 items-center justify-center rounded-md bg-[#111] text-primary/65">
                      <ActivityTypeIcon stepId={step.stepId} />
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                        <span className={`text-sm ${isCurrent ? "font-medium text-[#f2efe8]" : "text-primary/75"}`}>
                          {step.stepName}
                        </span>
                        <span className={`inline-flex items-center gap-1 text-[10px] ${iconTone}`}>
                          <StepStatusIcon status={activityStatus} />
                          {getActivityStatusLabel(activityStatus)}
                        </span>
                        {duration && (
                          <span className="inline-flex items-center gap-1 text-[10px] text-primary/40">
                            <Clock3 size={10} aria-hidden="true" /> {duration}
                          </span>
                        )}
                        {validationOutcome && (
                          <span className={`text-[10px] ${
                            validationOutcome.tone === "success"
                              ? "text-emerald-200/75"
                              : validationOutcome.tone === "warning"
                                ? "text-amber-100/80"
                                : "text-primary/55"
                          }`}>
                            {validationOutcome.label}
                          </span>
                        )}
                      </div>
                      <p className={`mt-0.5 text-xs leading-relaxed ${isCurrent ? "text-primary/75" : "text-primary/55"}`}>
                        {step.message}
                      </p>
                      {detailEntries.length > 0 && (
                        <button
                          type="button"
                          onClick={() => toggleStep(step.stepId)}
                          className="mt-1 text-[11px] text-primary/55 underline decoration-primary/25 underline-offset-2 hover:text-primary/85"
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
                  </li>
                );
              })}
              {finalEvent && (() => {
                const status = getActivityStatus(finalEvent, job);
                const finalTitle = status === "completed"
                  ? job.status === "published" ? "Curriculum published" : "Generation complete"
                  : status === "failed"
                    ? "Generation failed"
                    : "Draft rejected";
                return (
                  <li key={`final-${finalEvent.sequence}`} className="relative rounded-lg py-2 pl-9 pr-2">
                    <span className={`absolute left-[7px] top-2 flex h-6 w-6 items-center justify-center rounded-md bg-[#111] ${status === "completed" ? "text-primary/65" : "text-red-300"}`}>
                      <StepStatusIcon status={status} />
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-x-2">
                        <span className="text-sm font-medium text-[#f2efe8]">{finalTitle}</span>
                        <span className="text-[10px] text-primary/45">{getActivityStatusLabel(status)}</span>
                        {formatDuration(finalEvent.durationMs) && (
                          <span className="inline-flex items-center gap-1 text-[10px] text-primary/40">
                            <Clock3 size={10} aria-hidden="true" /> {formatDuration(finalEvent.durationMs)}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-xs leading-relaxed text-primary/65">{finalEvent.message}</p>
                      {finalDetailEntries.length > 0 && (
                        <button
                          type="button"
                          onClick={() => toggleStep(`final-${finalEvent.sequence}`)}
                          className="mt-1 text-[11px] text-primary/55 underline decoration-primary/25 underline-offset-2 hover:text-primary/85"
                          aria-expanded={finalDetailsOpen}
                        >
                          {finalDetailsOpen ? "Hide details" : "Details"}
                        </button>
                      )}
                      {finalDetailsOpen && finalDetailEntries.length > 0 && (
                        <dl className="mt-2 grid gap-1 border-l border-primary/20 pl-3 text-xs sm:grid-cols-2">
                          {finalDetailEntries.map(([label, value]) => (
                            <div key={label} className="flex gap-2">
                              <dt className="text-primary/55">{label}:</dt>
                              <dd className="text-[#d7d1b5]">{value}</dd>
                            </div>
                          ))}
                        </dl>
                      )}
                    </div>
                  </li>
                );
              })()}
            </ol>
          )}
          {job.status === "failed" && timeline.length > 0 && (
            <p role="alert" className="mt-2 rounded-lg border border-red-400/20 bg-red-950/20 px-3 py-2 text-sm text-red-100/90">
              {job.errorDetails?.message ?? finalEvent?.message ?? "The agent run failed."}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
