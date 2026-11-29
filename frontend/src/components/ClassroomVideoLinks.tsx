import { Trash2 } from "lucide-react";
import type { ClassroomLecture } from "../types";

type ClassroomVideoLink = Pick<ClassroomLecture, "id" | "title" | "videoUrl"> & {
  description?: string;
  sourceType?: ClassroomLecture["sourceType"];
  generationJobId?: string;
  recordType?: "lecture" | "reference";
};

type Props = {
  lectures: ClassroomVideoLink[];
  title: string;
  canDelete?: boolean;
  onDelete?: (video: ClassroomVideoLink) => void;
};

export default function ClassroomVideoLinks({ lectures, title, canDelete = false, onDelete }: Props) {
  const generatedLectures = lectures.filter(
    (lecture) => lecture.sourceType === "AI_RECOMMENDED" || Boolean(lecture.generationJobId),
  );
  if (generatedLectures.length === 0) return null;

  return (
    <section className="mt-4 border border-primary/20 bg-black/20 p-4" aria-label={title}>
      <h3 className="text-sm font-semibold text-[#f2efe8]">{title}</h3>
      <ul className="mt-3 grid gap-2">
        {generatedLectures.map((lecture) => (
          <li key={lecture.id} className="flex items-start justify-between gap-3 border-l-2 border-primary/35 pl-3">
            <div className="min-w-0">
              <a
                href={lecture.videoUrl}
                target="_blank"
                rel="noreferrer"
                className="text-sm text-primary underline underline-offset-2"
              >
                {lecture.title || lecture.videoUrl}
              </a>
              <span className="ml-2 text-[10px] uppercase tracking-wide text-primary/65">
                AI recommended
              </span>
              {lecture.description && (
                <p className="mt-1 text-xs leading-relaxed text-[#d7d1b5]">{lecture.description}</p>
              )}
            </div>
            {canDelete && onDelete && (
              <button
                type="button"
                onClick={() => onDelete(lecture)}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-red-400/40 px-2 py-1.5 text-xs text-red-200 hover:bg-red-950/40"
                aria-label={`Delete video ${lecture.title || lecture.videoUrl}`}
                title="Delete video"
              >
                <Trash2 size={13} aria-hidden="true" />
                Delete
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
