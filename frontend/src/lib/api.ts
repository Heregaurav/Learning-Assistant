import type {
  Classroom,
  ClassroomMember,
  ClassroomAssessment,
  ClassroomCurriculum,
  ClassroomKnowledgeGraph,
  ClassroomLecture,
  ClassroomLectureAnalytics,
  ClassroomMaterial,
  ClassroomProgress,
  ClassroomSubmission,
  ClassroomDraft,
  DocumentLearningRequest,
  DocumentLearningResponse,
  CurriculumModule,
  CurriculumTopic,
  Lesson,
  SavedSession,
  CurriculumAgentJob,
  CurriculumAgentValidationResult,
} from "../types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/+$/, "");
const apiUrl = (path: string) => `${BASE}/${path.replace(/^\/+/, "")}`;
export const CLASSROOM_PROGRESS_UPDATED = "curiosity:classroom-progress-updated";
const notifyProgressUpdated = () => window.dispatchEvent(new Event(CLASSROOM_PROGRESS_UPDATED));
let csrfToken = "";

export const setCsrfToken = (token: string) => {
  csrfToken = token;
};
export const clearCsrfToken = () => {
  csrfToken = "";
};

export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
  ) {
    super(message);
  }
}
export const MSG: Record<string, string> = {
  auth_required: "Sign in with Google to continue.",
  invalid_auth:
    "Google rejected this sign-in token. Check the OAuth client ID and authorized origin.",
  auth_expired: "Your Google sign-in has expired. Please sign in again.",
  auth_not_configured: "Google sign-in is not configured on the backend.",
  invalid_json: "AI returned invalid JSON. Please try again.",
  bad_schema:
    "The generated learning material had an unexpected format. Please try again.",
  empty: "No learning material was generated. Please try again.",
  timeout: "This is taking longer than expected. Retry?",
  llm_failed: "We couldn't generate your lesson.",
  network: "Unable to connect to the server.",
  database_unavailable: "The database is unavailable right now.",
  missing_api_key: "Add the selected provider API key to backend/.env.",
  curriculum_agent_missing_api_key: "Add the dedicated CURRICULUM_AGENT_API_KEY to backend/.env.",
  curriculum_agent_invalid_output: "The curriculum-agent model returned an invalid curriculum structure.",
  retest_limit: "You have used all 3 retests for this topic.",
};

function getApiErrorMessage(detail: unknown, fallback: string): string {
  if (Array.isArray(detail)) {
    const issues = detail.flatMap((issue) => {
      if (typeof issue !== "object" || issue === null) return [];
      const record = issue as { loc?: unknown; msg?: unknown };
      if (typeof record.msg !== "string") return [];
      const location = Array.isArray(record.loc)
        ? record.loc.filter((part): part is string | number => typeof part === "string" || typeof part === "number")
        : [];
      return [`${location.filter((part) => part !== "body").join(".") || "Request"}: ${record.msg}`];
    });
    if (issues.length) return `Invalid request — ${issues.join("; ")}`;
  }
  if (typeof detail === "object" && detail !== null && "message" in detail) {
    const message = (detail as { message?: unknown }).message;
    if (typeof message === "string") return message;
  }
  return fallback;
}

async function req<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = 70000,
): Promise<T> {
  const ctl = new AbortController(),
    t = setTimeout(() => ctl.abort("timeout"), timeoutMs);
  init.signal?.addEventListener("abort", () => ctl.abort("cancelled"));
  try {
    const r = await fetch(apiUrl(path), {
      ...init,
      credentials: "include",
      signal: ctl.signal,
      headers: {
        "Content-Type": "application/json",
        ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      },
    });
    if (!r.ok) {
      const b = await r.json().catch(() => ({}));
      const code = b?.detail?.code ?? `http_${r.status}`;
      const message = getApiErrorMessage(b?.detail, "Request failed.");
      if (r.status === 401 && code === "auth_required") {
        clearCsrfToken();
        window.dispatchEvent(new Event("curiosity:session-expired"));
      }
      throw new ApiError(
        code,
        MSG[code] ?? message,
      );
    }
    return (await r.json()) as T;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if ((e as Error).name === "AbortError")
      throw new ApiError(
        ctl.signal.reason === "timeout" ? "timeout" : "cancelled",
        MSG.timeout,
      );
    throw new ApiError("network", MSG.network);
  } finally {
    clearTimeout(t);
  }
}

export const googleAuth = (credential: string) =>
  req<{
    user: { id: string; name: string; email: string; picture: string; role: "ADMIN" | "FACULTY" | "STUDENT" };
    csrfToken: string;
  }>("/api/auth/google", {
    method: "POST",
    body: JSON.stringify({ credential }),
  }).then((result) => {
    setCsrfToken(result.csrfToken);
    return result;
  });
export const createGuestSession = () =>
  req<{
    user: { id: string; name: string; email: string; picture: string; role: "STUDENT"; isGuest: true };
    csrfToken: string;
  }>("/api/auth/guest", { method: "POST" }).then((result) => {
    setCsrfToken(result.csrfToken);
    return result;
  });
export const getAuthSession = () =>
  req<{
    authenticated: boolean;
    csrfToken?: string;
    user: {
      id: string;
      name: string;
      email: string;
      picture: string;
      role: "ADMIN" | "FACULTY" | "STUDENT";
      isGuest?: boolean;
    } | null;
  }>("/api/auth/session").then((result) => {
    if (result.authenticated && result.csrfToken) setCsrfToken(result.csrfToken);
    else clearCsrfToken();
    return result;
  });
export const getProfile = () =>
  req<{
    id: string;
    name: string;
    email: string;
    picture: string;
    role: "ADMIN" | "FACULTY" | "STUDENT";
    isGuest?: boolean;
    stats: {
      topicsStudied: number;
      sessionsCompleted: number;
      averageScore: number;
      cardsReviewed: number;
      quizzesCompleted: number;
    };
    strong: {
      id: string;
      name: string;
      retestsUsed: number;
      progress: { score: number };
    }[];
    needsReview: {
      id: string;
      name: string;
      retestsUsed: number;
      progress: { score: number };
    }[];
  }>("/api/profile");

export type PlatformUser = {
  id: string;
  name: string;
  email: string;
  role: "ADMIN" | "FACULTY" | "STUDENT";
  createdAt?: string;
};

export const getPlatformUsers = () => req<PlatformUser[]>("/api/admin/users");

export const updatePlatformUserRole = (userId: string, role: PlatformUser["role"]) =>
  req<PlatformUser>(`/api/admin/users/${encodeURIComponent(userId)}/role`, {
    method: "POST",
    body: JSON.stringify({ role }),
  });

export const getClassrooms = () => req<Classroom[]>("/api/classrooms");

export const createClassroom = (payload: ClassroomDraft) =>
  req<Classroom & { joinCode: string }>("/api/classrooms", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateClassroom = (classroomId: string, payload: ClassroomDraft) =>
  req<Classroom>(`/api/classrooms/${encodeURIComponent(classroomId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const deleteClassroom = (classroomId: string) =>
  req<{ deleted: boolean; id: string; undoToken: string; undoSeconds: number }>(`/api/classrooms/${encodeURIComponent(classroomId)}`, {
    method: "DELETE",
  });

export const undoDeleteClassroom = (classroomId: string, undoToken: string) =>
  req<Classroom>(`/api/classrooms/${encodeURIComponent(classroomId)}/undo-delete`, {
    method: "POST",
    body: JSON.stringify({ undoToken }),
  });

export const joinClassroom = (joinCode: string) =>
  req<Classroom>("/api/classrooms/join", {
    method: "POST",
    body: JSON.stringify({ joinCode }),
  });

const classroomPath = (classroomId: string) => `/api/classrooms/${encodeURIComponent(classroomId)}`;

export type ClassroomMembersResponse = {
  classroomId: string;
  members: ClassroomMember[];
  ownerId?: string;
  joinCode?: string;
  memberCount?: number;
};

export const getClassroomMembers = (classroomId: string) =>
  req<ClassroomMembersResponse>(`${classroomPath(classroomId)}/members`);

export const addClassroomMember = (
  classroomId: string,
  payload: { email?: string; userId?: string; role: "STUDENT" | "ASSISTANT" },
) =>
  req<Classroom>(`${classroomPath(classroomId)}/members`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateClassroomMemberRole = (
  classroomId: string,
  userId: string,
  role: "STUDENT" | "ASSISTANT" | "OWNER",
) =>
  req<Classroom>(`${classroomPath(classroomId)}/members/${encodeURIComponent(userId)}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });

export const removeClassroomMember = (classroomId: string, userId: string) =>
  req<{ removed: boolean; userId: string; classroomId: string }>(
    `${classroomPath(classroomId)}/members/${encodeURIComponent(userId)}`,
    {
      method: "DELETE",
    },
  );

export const getClassroomCurriculum = (classroomId: string) =>
  req<ClassroomCurriculum>(`${classroomPath(classroomId)}/curriculum`);

export const createCurriculumModule = (
  classroomId: string,
  payload: { title: string; description?: string; position?: number },
) =>
  req<CurriculumModule>(`${classroomPath(classroomId)}/modules`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const createCurriculumTopic = (
  classroomId: string,
  moduleId: string,
  payload: Omit<CurriculumTopic, "id">,
) =>
  req<CurriculumTopic>(`${classroomPath(classroomId)}/modules/${encodeURIComponent(moduleId)}/topics`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const deleteCurriculumModule = (classroomId: string, moduleId: string) =>
  req<{ deleted: boolean; id: string }>(`${classroomPath(classroomId)}/modules/${encodeURIComponent(moduleId)}`, {
    method: "DELETE",
  });

export const deleteCurriculumTopic = (classroomId: string, topicId: string) =>
  req<{ deleted: boolean; id: string }>(`${classroomPath(classroomId)}/topics/${encodeURIComponent(topicId)}`, {
    method: "DELETE",
  });

export const deletePublishedCurriculumVideo = (classroomId: string, videoId: string) =>
  req<{ deleted: boolean; id: string }>(
    `${classroomPath(classroomId)}/curriculum/videos/${encodeURIComponent(videoId)}`,
    { method: "DELETE" },
  );

export const publishClassroomCurriculum = (classroomId: string) =>
  req<{ status: string; version: number }>(`${classroomPath(classroomId)}/curriculum/publish`, {
    method: "POST",
    body: JSON.stringify({}),
  });

export const getClassroomProgress = (classroomId: string) =>
  req<ClassroomProgress>(`${classroomPath(classroomId)}/progress`);

export const getClassroomTopicSessions = (classroomId: string, topicId: string) =>
  req<import("../types").ClassroomTopicSession[]>(`${classroomPath(classroomId)}/topics/${encodeURIComponent(topicId)}/sessions`);

export const generateAdaptiveRevision = (classroomId: string, taskId: string) =>
  req<import("../types").AdaptiveRevisionTask>(`${classroomPath(classroomId)}/revision-tasks/${encodeURIComponent(taskId)}/generate`, {
    method: "POST",
    body: JSON.stringify({}),
  }).then((result) => {
    notifyProgressUpdated();
    return result;
  });

export const completeAdaptiveRevision = (classroomId: string, taskId: string) =>
  req<import("../types").AdaptiveRevisionTask>(`${classroomPath(classroomId)}/revision-tasks/${encodeURIComponent(taskId)}/complete`, {
    method: "POST",
    body: JSON.stringify({}),
  }).then((result) => {
    notifyProgressUpdated();
    return result;
  });

export const createAdaptiveRetest = (classroomId: string, taskId: string) =>
  req<{ sessionId: string; taskId: string; learningContent: Lesson }>(`${classroomPath(classroomId)}/revision-tasks/${encodeURIComponent(taskId)}/retest`, {
    method: "POST",
    body: JSON.stringify({}),
  }).then((result) => {
    notifyProgressUpdated();
    return result;
  });

export const getClassroomAnalytics = (classroomId: string) =>
  req<{
    enrolledStudents: number;
    studentsWithEvidence: number;
    averageMastery: number | null;
    students: { studentId: string; name: string; attention?: boolean; mastery: { score: number | null; state: string }; coverage: { percent: number; coveredTopics: number; totalTopics: number } }[];
    topics: { topicId: string; title: string; averageMastery: number; evidenceCount: number }[];
  }>(`${classroomPath(classroomId)}/analytics`);

export const getClassroomGraph = (classroomId: string, studentId?: string) =>
  req<ClassroomKnowledgeGraph>(`${classroomPath(classroomId)}/graph${studentId ? `?student_id=${encodeURIComponent(studentId)}` : ""}`);

export type ClassroomPost = {
  id: string;
  kind: "announcement" | "discussion";
  title: string;
  body: string;
  authorId: string;
  replies: { id: string; authorId: string; body: string }[];
};

export const getClassroomStream = (classroomId: string) =>
  req<ClassroomPost[]>(`${classroomPath(classroomId)}/stream`);

export const createClassroomPost = (
  classroomId: string,
  payload: { kind: "announcement" | "discussion"; title: string; body: string },
) =>
  req<ClassroomPost>(`${classroomPath(classroomId)}/stream`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const replyToClassroomPost = (classroomId: string, postId: string, body: string) =>
  req<ClassroomPost["replies"][number]>(`${classroomPath(classroomId)}/stream/${encodeURIComponent(postId)}/replies`, {
    method: "POST",
    body: JSON.stringify({ body }),
  });

export const getClassroomAssessments = (classroomId: string) =>
  req<ClassroomAssessment[]>(`${classroomPath(classroomId)}/classwork`);

export const createClassroomAssessment = (
  classroomId: string,
  payload: Omit<ClassroomAssessment, "id" | "classroomId">,
) =>
  req<ClassroomAssessment>(`${classroomPath(classroomId)}/classwork`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const submitClassroomAssessment = (classroomId: string, assessmentId: string, answer: string) =>
  req<ClassroomSubmission>(`${classroomPath(classroomId)}/classwork/${encodeURIComponent(assessmentId)}/submissions`, {
    method: "POST",
    body: JSON.stringify({ answer }),
  });

export const getClassroomSubmissions = (classroomId: string, assessmentId: string) =>
  req<ClassroomSubmission[]>(`${classroomPath(classroomId)}/classwork/${encodeURIComponent(assessmentId)}/submissions`);

export const gradeClassroomSubmission = (
  classroomId: string,
  assessmentId: string,
  submissionId: string,
  payload: { score: number; feedback: string; release: boolean },
) =>
  req<{ id: string; score: number; released: boolean }>(`${classroomPath(classroomId)}/classwork/${encodeURIComponent(assessmentId)}/submissions/${encodeURIComponent(submissionId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }).then((result) => {
    notifyProgressUpdated();
    return result;
  });

export type AnswerEvaluation = {
  score: number;
  conceptScores: Record<string, number>;
  strengths: string[];
  misconceptions: string[];
  feedback: string;
  recommendedTopics: string[];
};

export const evaluateClassroomSubmission = (classroomId: string, assessmentId: string, submissionId: string) =>
  req<AnswerEvaluation>(`${classroomPath(classroomId)}/classwork/${encodeURIComponent(assessmentId)}/submissions/${encodeURIComponent(submissionId)}/evaluate`, {
    method: "POST",
    body: JSON.stringify({}),
  }).then((result) => {
    notifyProgressUpdated();
    return result;
  });

export const generateCurriculumAgent = (
  classroomId: string,
  payload: { prompt: string; sourceMaterialIds?: string[] },
) =>
  req<CurriculumAgentJob>(`${classroomPath(classroomId)}/curriculum/agent/generate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const generateCurriculumAgentMultipart = async (
  classroomId: string,
  prompt: string,
  files: File[],
) => {
  const form = new FormData();
  form.append("prompt", prompt);
  files.forEach((file) => form.append("files", file));
  const response = await fetch(
    apiUrl(`${classroomPath(classroomId)}/curriculum/agent/generate-multipart`),
    {
      method: "POST",
      credentials: "include",
      headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
      body: form,
    },
  );
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(body?.detail?.code ?? `http_${response.status}`, body?.detail?.message ?? "Request failed.");
  }
  return (await response.json()) as CurriculumAgentJob;
};

export const getCurriculumAgentJob = (classroomId: string, jobId: string) =>
  req<CurriculumAgentJob>(`${classroomPath(classroomId)}/curriculum/agent/jobs/${encodeURIComponent(jobId)}`);

export const deleteCurriculumAgentDraft = (classroomId: string, jobId: string) =>
  req<{ deleted: boolean; id: string }>(
    `${classroomPath(classroomId)}/curriculum/agent/jobs/${encodeURIComponent(jobId)}`,
    { method: "DELETE" },
  );

export const getLatestCurriculumAgentJob = (classroomId: string) =>
  req<CurriculumAgentJob | { status: "not_found" }>(
    `${classroomPath(classroomId)}/curriculum/agent/jobs/latest`,
  );

export const streamCurriculumAgentEvents = (classroomId: string, jobId: string) =>
  new EventSource(
    apiUrl(`${classroomPath(classroomId)}/curriculum/agent/jobs/${encodeURIComponent(jobId)}/events`),
    { withCredentials: true },
  );

export const getCurriculumAgentResults = (classroomId: string, jobId: string) =>
  req<{
    status: string;
    generatedOutput?: CurriculumAgentJob["generatedOutput"];
    validationResult?: CurriculumAgentValidationResult;
    videos: CurriculumAgentJob["videos"];
  }>(`${classroomPath(classroomId)}/curriculum/agent/jobs/${encodeURIComponent(jobId)}/results`);

export const reviewCurriculumAgentJob = (
  classroomId: string,
  jobId: string,
  payload: {
    action: "approve" | "reject" | "request_changes";
    feedback?: string;
    modules?: { title: string; description?: string; topics: Omit<CurriculumTopic, "id">[] }[];
    videoDecisions?: { videoUrl: string; approved: boolean; title?: string }[];
  },
) =>
  req<CurriculumAgentJob>(
    `${classroomPath(classroomId)}/curriculum/agent/jobs/${encodeURIComponent(jobId)}/review`,
    { method: "POST", body: JSON.stringify(payload) },
  );

export const resumeCurriculumAgentJob = (
  classroomId: string,
  jobId: string,
  payload: Parameters<typeof reviewCurriculumAgentJob>[2],
) =>
  req<CurriculumAgentJob>(
    `${classroomPath(classroomId)}/curriculum/agent/jobs/${encodeURIComponent(jobId)}/resume`,
    { method: "POST", body: JSON.stringify(payload) },
  );

export const applyClassroomCurriculumDraft = (
  classroomId: string,
  payload: {
    modules: {
      title: string;
      description?: string;
      topics: Omit<CurriculumTopic, "id">[];
    }[];
  },
) =>
  req<ClassroomCurriculum>(`/api/classrooms/${encodeURIComponent(classroomId)}/curriculum/draft`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const learnDocument = (
  file: File,
  payload: DocumentLearningRequest,
): Promise<DocumentLearningResponse> => {
  const form = new FormData();
  form.append("file", file, file.name);
  form.append("difficulty", payload.difficulty);
  form.append("provider", payload.provider);
  form.append("model", payload.model);
  form.append("instructions", payload.instructions ?? "");

  return fetch(apiUrl("/api/learn/document"), {
    method: "POST",
    credentials: "include",
    body: form,
    headers: {
      ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
    },
  }).then(async (r) => {
    if (!r.ok) {
      const b = await r.json().catch(() => ({}));
      const code = b?.detail?.code ?? `http_${r.status}`;
      if (r.status === 401 && code === "auth_required") {
        clearCsrfToken();
        window.dispatchEvent(new Event("curiosity:session-expired"));
      }
      throw new ApiError(code, MSG[code] ?? b?.detail?.message ?? "Request failed.");
    }
    return (await r.json()) as DocumentLearningResponse;
  });
};

export const learn = (
  content: string,
  difficulty: string,
  provider: string,
  model: string,
  signal: AbortSignal,
) =>
  req<{ sessionId: string; topic: string; learningContent: unknown }>(
    "/api/learn",
    {
      method: "POST",
      body: JSON.stringify({ content, difficulty, provider, model }),
      signal,
    },
  );
export const learnStream = async (
  content: string,
  difficulty: string,
  provider: string,
  model: string,
  signal: AbortSignal,
  onStage: (stage: string) => void,
  classroomContext?: { classroomId: string; curriculumTopicId: string },
) => {
  const response = await fetch(apiUrl("/api/learn/stream"), {
    method: "POST",
    credentials: "include",
    signal,
    headers: {
      "Content-Type": "application/json",
      ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
    },
    body: JSON.stringify({ content, difficulty, provider, model, ...classroomContext }),
  });
  if (!response.ok || !response.body) {
    if (response.status === 401) {
      clearCsrfToken();
      window.dispatchEvent(new Event("curiosity:session-expired"));
    }
    throw new ApiError("network", MSG.network);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const event of events) {
      const line = event.split("\n").find((item) => item.startsWith("data: "));
      if (!line) continue;
      const payload = JSON.parse(line.slice(6));
      if (payload.error) throw new ApiError(payload.error, payload.message);
      if (payload.stage) onStage(payload.stage);
      if (payload.learningContent) return payload;
    }
    if (done) break;
  }
  throw new ApiError("empty", MSG.empty);
};
export const completeSession = (id: string, body: object) =>
  req<{ topicProgress: number }>(`/api/sessions/${id}/complete`, {
    method: "POST",
    body: JSON.stringify(body),
  }).then((result) => {
    notifyProgressUpdated();
    return result;
  });
export const getSessions = () => req<SavedSession[]>("/api/sessions");
export const getSession = (id: string) => req<SavedSession & { learningContent: Lesson }>(`/api/sessions/${id}`);
export const retestTopic = (id: string) =>
  req<{ sessionId: string; topic: string; learningContent: unknown }>(
    `/api/topics/${id}/retest`,
    { method: "POST" },
  );
export const refineSession = (id: string, prompt: string) =>
  req<{ sessionId: string; learningContent: unknown }>(
    `/api/sessions/${id}/refine`,
    { method: "POST", body: JSON.stringify({ prompt }) },
  );

export const logout = () =>
  req<{ status: string }>("/api/auth/logout", { method: "POST" }).finally(() => {
    clearCsrfToken();
  });

export const getClassroomMaterials = (classroomId: string) =>
  req<ClassroomMaterial[]>(`/api/classrooms/${encodeURIComponent(classroomId)}/materials`);

export const uploadClassroomMaterial = (
  classroomId: string,
  title: string,
  description: string,
  file: File,
): Promise<ClassroomMaterial> => {
  const form = new FormData();
  form.append("title", title);
  form.append("description", description);
  form.append("file", file, file.name);

  return fetch(apiUrl(`/api/classrooms/${encodeURIComponent(classroomId)}/materials`), {
    method: "POST",
    credentials: "include",
    body: form,
    headers: {
      ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
    },
  }).then(async (r) => {
    if (!r.ok) {
      const b = await r.json().catch(() => ({}));
      const code = b?.detail?.code ?? `http_${r.status}`;
      if (r.status === 401 && code === "auth_required") {
        clearCsrfToken();
        window.dispatchEvent(new Event("curiosity:session-expired"));
      }
      throw new ApiError(code, MSG[code] ?? b?.detail?.message ?? "Upload failed.");
    }
    return (await r.json()) as ClassroomMaterial;
  });
};

export const updateClassroomMaterial = (
  classroomId: string,
  materialId: string,
  body: { title: string; description?: string },
) =>
  req<ClassroomMaterial>(`/api/classrooms/${encodeURIComponent(classroomId)}/materials/${encodeURIComponent(materialId)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });

export const deleteClassroomMaterial = (classroomId: string, materialId: string) =>
  req<{ deleted: boolean; id: string }>(`/api/classrooms/${encodeURIComponent(classroomId)}/materials/${encodeURIComponent(materialId)}`, {
    method: "DELETE",
  });

export const getMaterialDownloadUrl = (classroomId: string, materialId: string) =>
  apiUrl(`/api/classrooms/${encodeURIComponent(classroomId)}/materials/${encodeURIComponent(materialId)}/download`);

export const getMaterialViewUrl = (classroomId: string, materialId: string) =>
  apiUrl(`/api/classrooms/${encodeURIComponent(classroomId)}/materials/${encodeURIComponent(materialId)}/view`);

export const getClassroomLectures = (classroomId: string) =>
  req<ClassroomLecture[]>(`/api/classrooms/${encodeURIComponent(classroomId)}/lectures`);

export const createClassroomLecture = (
  classroomId: string,
  body: {
    title: string;
    description?: string;
    videoUrl: string;
    durationSeconds?: number;
    completionThreshold?: number;
    position?: number;
  },
) =>
  req<ClassroomLecture>(`/api/classrooms/${encodeURIComponent(classroomId)}/lectures`, {
    method: "POST",
    body: JSON.stringify(body),
  });

export const updateClassroomLecture = (
  classroomId: string,
  lectureId: string,
  body: {
    title?: string;
    description?: string;
    videoUrl?: string;
    durationSeconds?: number;
    completionThreshold?: number;
    position?: number;
  },
) =>
  req<ClassroomLecture>(`/api/classrooms/${encodeURIComponent(classroomId)}/lectures/${encodeURIComponent(lectureId)}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });

export const deleteClassroomLecture = (classroomId: string, lectureId: string) =>
  req<{ deleted: boolean; id: string }>(`/api/classrooms/${encodeURIComponent(classroomId)}/lectures/${encodeURIComponent(lectureId)}`, {
    method: "DELETE",
  });

export const recordLectureProgress = (
  classroomId: string,
  lectureId: string,
  body: { watchedSeconds: number; lastPositionSeconds: number; totalDurationSeconds: number },
) =>
  req<{
    lectureId: string;
    studentId: string;
    watchedSeconds: number;
    lastPositionSeconds: number;
    totalDurationSeconds: number;
    watchPercent: number;
    completed: boolean;
    status: string;
  }>(`/api/classrooms/${encodeURIComponent(classroomId)}/lectures/${encodeURIComponent(lectureId)}/progress`, {
    method: "POST",
    body: JSON.stringify(body),
  }).then((res) => {
    notifyProgressUpdated();
    return res;
  });

export const getClassroomLectureAnalytics = (classroomId: string) =>
  req<ClassroomLectureAnalytics>(`/api/classrooms/${encodeURIComponent(classroomId)}/lectures-analytics`);

export const validateLectureUrl = (classroomId: string, videoUrl: string) =>
  req<{
    platform: string;
    embedUrl: string;
    trackingSupported: boolean;
    videoId: string;
    valid: boolean;
    durationSeconds?: number;
    durationMinutes?: number;
    suggestedTitle?: string;
    message: string;
  }>(`/api/classrooms/${encodeURIComponent(classroomId)}/lectures/validate-url`, {
    method: "POST",
    body: JSON.stringify({ videoUrl }),
  });

