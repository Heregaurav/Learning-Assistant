export type Lesson = {
  topic: string;
  explanation: {
    overview: string;
    sections: { title: string; content: string; examples: string[] }[];
    keyTakeaways: string[];
    commonMistakes: string[];
  };
  flashcards: { id: string; question: string; answer: string }[];
  quiz: {
    id: string;
    question: string;
    options: string[];
    correctAnswer: string;
    explanation: string;
    conceptIds?: string[];
  }[];
  blocks: ContentBlock[];
};
export type ContentBlock =
  | { kind: "card"; title: string; body: string }
  | { kind: "checklist"; title: string; items: string[] }
  | { kind: "chart"; title: string; labels: string[]; values: number[] };
export type DocumentMetadata = {
  title: string;
  filename: string;
  extension: string;
  mime_type: string;
  word_count: number;
  page_count?: number | null;
  warnings: string[];
};
export type DocumentUpload = {
  file: File;
  filename: string;
  size: number;
  type: string;
};
export type DocumentLearningRequest = {
  difficulty: "beginner" | "intermediate" | "advanced";
  provider: "groq" | "gemini" | "openrouter";
  model: string;
  instructions?: string;
};
export type DocumentLearningResponse = {
  sessionId: string;
  topic: string;
  learningContent: Lesson;
  document?: DocumentMetadata;
};
export type SavedSession = {
  id: string;
  topic: string;
  source?: "topic" | "document";
  document?: DocumentMetadata;
  learningContent: Lesson;
  answers?: Record<string, string>;
  evaluation: { completed: boolean; score?: number };
  createdAt: string;
};
export type ClassroomTopicSession = {
  id: string;
  topic: string;
  search: string;
  difficulty: string;
  createdAt: string;
  evaluation: { completed: boolean; score?: number };
};

export type Role = "ADMIN" | "FACULTY" | "STUDENT";

export type ClassroomDraft = {
  name: string;
  subject: string;
  section: string;
  semester: string;
  description?: string;
};

export type ClassroomMember = {
  userId: string;
  name: string;
  email?: string;
  picture?: string;
  role: "OWNER" | "ASSISTANT" | "STUDENT" | string;
  userRole?: string;
  joinedAt?: string;
  createdAt?: string;
  status?: string;
};

export type Classroom = {
  id: string;
  name: string;
  subject: string;
  section: string;
  semester: string;
  description: string;
  joinCode?: string;
  ownerId?: string;
  ownerName?: string;
  status?: string;
  memberCount?: number;
  createdAt?: string;
  curriculum?: { modules: unknown[] };
  members?: ClassroomMember[];
};

export type CurriculumConcept = {
  name: string;
  description: string;
  prerequisites: string[];
};

export type CurriculumMaterial = {
  kind: "note" | "link";
  title: string;
  content?: string;
  url?: string;
};

export type CurriculumTopic = {
  id: string;
  title: string;
  description: string;
  learningObjectives: string[];
  prerequisites: string[];
  concepts: CurriculumConcept[];
  materials: CurriculumMaterial[];
};

export type CurriculumModule = {
  id: string;
  title: string;
  description: string;
  position: number;
  topics: CurriculumTopic[];
};

export type ClassroomCurriculum = {
  classroom: Classroom;
  modules: CurriculumModule[];
  publishedVideos?: {
    id: string;
    title: string;
    description?: string;
    videoUrl: string;
    moduleId?: string | null;
  }[];
  status?: "draft" | "published";
  version?: number;
};

export type CurriculumAgentVideo = {
  id?: string;
  moduleId: string | null;
  videoId?: string;
  videoUrl: string;
  title: string;
  channelName?: string;
  thumbnailUrl?: string;
  duration?: string;
  description?: string;
  validationStatus: string;
  approvalStatus: "pending" | "approved" | "rejected";
  publicationStatus: "draft" | "published";
};

export type CurriculumAgentValidationResult = {
  curriculum?: Record<string, unknown>;
  video?: {
    status?: string;
    issues?: string[];
    warnings?: string[];
  };
};

export type CurriculumAgentActivityEvent = {
  executionId: string;
  classroomId: string;
  userId: string;
  sequence: number;
  eventType:
    | "execution_queued"
    | "execution_started"
    | "step_started"
    | "step_completed"
    | "step_failed"
    | "approval_required"
    | "approval_submitted"
    | "execution_completed"
    | "execution_failed"
    | "execution_rejected";
  stepId: string;
  stepName: string;
  status: "queued" | "running" | "completed" | "failed" | "waiting_approval" | "publishing" | "rejected";
  message: string;
  details: Record<string, unknown>;
  timestamp: string;
  durationMs?: number | null;
};

export type CurriculumAgentJob = {
  id: string;
  classroomId: string;
  status: "queued" | "running" | "review_required" | "changes_requested" | "publishing" | "published" | "completed" | "rejected" | "failed";
  currentStage: string;
  inputMetadata: Record<string, unknown>;
  executionPlan: { step: string; status: string }[];
  generatedOutput?: {
    curriculum: { modules: { title: string; description?: string; topics: Omit<CurriculumTopic, "id">[] }[] };
    videos: Record<string, unknown>[];
    reflection: Record<string, unknown>;
  };
  validationResult?: CurriculumAgentValidationResult;
  errorDetails?: { code: string; message: string };
  activityEvents?: CurriculumAgentActivityEvent[];
  videos: CurriculumAgentVideo[];
};

export type AdaptivePathItem = {
  topicId: string;
  moduleId: string;
  title: string;
  status: "locked" | "available" | "revision_needed" | "practice" | "completed";
  mastery: {
    score: number | null;
    state: string;
    confidence: string;
    evidenceCount: number;
    evidenceIds: string[];
  };
  reason: string;
  nextAction: string;
};

export type AdaptiveRevisionTask = {
  id: string;
  topicId: string;
  moduleId?: string;
  conceptIds: string[];
  weakQuestionTexts: string[];
  mappingStatus: "mapped" | "insufficient";
  status: "pending" | "ready" | "failed" | "revision_complete" | "generating_retest" | "retest_available" | "mastered";
  generationStatus: "pending" | "generating" | "ready" | "failed" | "complete";
  generationError?: string;
  lastRetestScore?: number;
  revisionContent?: Pick<Lesson, "topic" | "explanation" | "flashcards" | "blocks">;
};

export type ClassroomProgress = {
  mastery: { score: number | null; state: string };
  coverage: { coveredTopics: number; totalTopics: number; percent: number };
  learningPath: {
    items: AdaptivePathItem[];
    recommendation: AdaptivePathItem | null;
    progress: { completed: number; total: number; percent: number };
    revisionTasks: AdaptiveRevisionTask[];
    curriculumComplete: boolean;
  };
  revisionTasks: AdaptiveRevisionTask[];
  revisionHistory?: AdaptiveRevisionTask[];
  modules: {
    id: string;
    title: string;
    topics: {
      id: string;
      title: string;
      coverage: string;
      mastery: AdaptivePathItem["mastery"];
      concepts: { name: string; mastery: AdaptivePathItem["mastery"] }[];
      evidence: { id: string; activityType: string; masteryScore?: number; evaluationStatus: string }[];
    }[];
    mastery: { score: number | null; state: string };
    coverage: { covered: number; total: number };
  }[];
  recommendations: { kind: string; topicId: string; title: string }[];
};

export type ClassroomAssessment = {
  id: string;
  classroomId: string;
  title: string;
  kind: "assignment" | "quiz" | "test" | "practice" | "curiosity";
  instructions: string;
  topicId?: string | null;
  conceptIds: string[];
  dueAt?: string | null;
  maxMarks: number;
  rubric: string;
  expectedAnswer: string;
  published: boolean;
};

export type ClassroomSubmission = {
  id: string;
  classroomId: string;
  assessmentId: string;
  studentId: string;
  studentName?: string;
  answer?: string;
  status: string;
  evaluationStatus: string;
  score?: number;
  feedback?: string;
  released?: boolean;
  aiEvaluation?: {
    score: number;
    conceptScores: Record<string, number>;
    strengths: string[];
    misconceptions: string[];
    feedback: string;
    recommendedTopics: string[];
  };
};

export type KnowledgeGraphNode = {
  id: string;
  curriculumId: string;
  label: string;
  kind: "topic" | "concept";
  moduleId: string;
  moduleName: string;
  started: boolean;
  completed: boolean;
  mastered: boolean;
  mastery: {
    score: number | null;
    state: string;
    confidence: string;
    evidenceCount: number;
    evidenceIds: string[];
  };
  coverage: string;
};

export type KnowledgeGraphEdge = {
  source: string;
  target: string;
  kind: string;
};

export type ClassroomKnowledgeGraph = {
  studentId: string;
  nodes: KnowledgeGraphNode[];
  edges: KnowledgeGraphEdge[];
};

export type ClassroomMaterial = {
  id: string;
  classroomId: string;
  title: string;
  description: string;
  filename: string;
  fileType: string;
  fileSize: number;
  uploadedBy?: string;
  uploadedByName?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ClassroomLecture = {
  id: string;
  classroomId: string;
  title: string;
  description: string;
  videoUrl: string;
  platform: "youtube" | "gdrive" | "direct" | "vimeo" | "other";
  embedUrl: string;
  durationSeconds: number;
  completionThreshold: number;
  position: number;
  trackingSupported: boolean;
  sourceType?: "FACULTY_UPLOADED" | "FACULTY_EXTERNAL" | "AI_RECOMMENDED";
  moduleId?: string;
  generationJobId?: string;
  createdBy?: string;
  createdAt?: string;
  updatedAt?: string;
  progress?: {
    watchedSeconds: number;
    lastPositionSeconds: number;
    watchPercent: number;
    completed: boolean;
    status: "not_started" | "in_progress" | "completed";
  };
};

export type LectureStudentProgress = {
  studentId: string;
  studentName: string;
  watchPercent: number;
  watchedSeconds: number;
  status: "not_started" | "in_progress" | "completed";
};

export type ClassroomLectureAnalyticsItem = {
  lectureId: string;
  title: string;
  durationSeconds: number;
  completionThreshold: number;
  platform: string;
  trackingSupported: boolean;
  totalEnrolled: number;
  completedCount: number;
  inProgressCount: number;
  notStartedCount: number;
  averageWatchPercent: number;
  students: LectureStudentProgress[];
};

export type ClassroomLectureAnalytics = {
  classroomId: string;
  totalStudents: number;
  lectures: ClassroomLectureAnalyticsItem[];
};

