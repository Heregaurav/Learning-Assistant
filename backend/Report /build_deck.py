from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Team_TNT_Agentic_AI_Project.pptx"
SCREENSHOT = Path(__file__).resolve().parent / "curiosity-home.png"

W, H = 13.333, 7.5
BG = "07111F"
PANEL = "0D1C2C"
PANEL_ALT = "102438"
CYAN = "55E4F2"
BLUE = "4B91FF"
MINT = "A4F0D0"
AMBER = "FFCA77"
WHITE = "F4F7FA"
MUTED = "A6B8C9"
DIM = "71879B"
LINE = "254157"


def rgb(value):
    return RGBColor.from_string(value)


def rect(slide, x, y, w, h, fill=PANEL, line=None, radius=False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    shape.line.fill.background() if line is None else None
    if line:
        shape.line.color.rgb = rgb(line)
        shape.line.width = Pt(0.8)
    if radius:
        shape.adjustments[0] = 0.08
    return shape


def text(slide, value, x, y, w, h, size=14, color=WHITE, bold=False,
         font="Aptos", align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP,
         margin=0, italic=False):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    frame.vertical_anchor = valign
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    paragraph.space_before = Pt(0)
    paragraph.space_after = Pt(0)
    run = paragraph.add_run()
    run.text = value
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = rgb(color)
    return shape


def label(slide, value, x, y, w=4.0, color=CYAN):
    text(slide, value.upper(), x, y, w, 0.22, 8.5, color, True)


def header(slide, index, section, time):
    label(slide, f"CURIOSITY  /  {section}", 0.58, 0.30, 7.0)
    text(slide, time, 11.35, 0.28, 1.4, 0.25, 9, MUTED, True, align=PP_ALIGN.RIGHT)
    rect(slide, 0.58, 0.64, 12.17, 0.012, LINE)
    text(slide, f"{index:02d}", 12.28, 7.12, 0.42, 0.18, 8, DIM, True, align=PP_ALIGN.RIGHT)


def title(slide, value, subtitle=None, y=0.87):
    text(slide, value, 0.60, y, 11.9, 0.58, 27, WHITE, True, font="Aptos Display")
    if subtitle:
        text(slide, subtitle, 0.62, y + 0.62, 11.5, 0.34, 11.5, MUTED)


def arrow(slide, x, y, w=0.22, h=0.18, color=CYAN, direction="right"):
    kind = MSO_SHAPE.RIGHT_ARROW if direction == "right" else MSO_SHAPE.DOWN_ARROW
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()
    return shape


def bullet_line(slide, value, x, y, w, color=WHITE, size=12, dot=CYAN):
    rect(slide, x, y + 0.09, 0.07, 0.07, dot)
    text(slide, value, x + 0.18, y, w - 0.18, 0.44, size, color)


def add_notes(slide, value):
    slide.notes_slide.notes_text_frame.text = value


def slide1(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(BG)
    header(slide, 1, "PROJECT INTRODUCTION", "00:45")

    label(slide, "Agentic AI course project  |  Team TNT", 0.65, 0.98, 6.0)
    text(slide, "CURIOSITY", 0.62, 1.34, 6.7, 0.88, 42, WHITE, True, font="Aptos Display")
    text(slide, "Adaptive learning assistant", 0.65, 2.19, 6.5, 0.46, 22, CYAN, True)
    text(slide, "Turn learning material into a feedback loop that remembers what to revisit.",
         0.66, 2.86, 5.6, 0.78, 17, MUTED)

    rect(slide, 7.00, 1.18, 5.68, 2.64, PANEL, LINE, True)
    label(slide, "The gap", 7.35, 1.50, 2.0, AMBER)
    text(slide, "Students get content, but weak spots disappear between sessions.",
         7.35, 1.87, 4.86, 0.72, 17, WHITE, True)
    text(slide, "Static lessons rarely connect assessment evidence to the next useful action.",
         7.35, 2.82, 4.75, 0.58, 11, MUTED)

    label(slide, "Implemented response", 0.66, 4.08, 3.8)
    steps = [
        ("01", "Bring material", "Topic, notes, or document"),
        ("02", "Learn + practice", "Lesson, flashcards, quiz"),
        ("03", "Revisit with evidence", "Targeted revision + retest"),
    ]
    step_x = [0.66, 4.82, 8.98]
    for (number, heading, detail), x in zip(steps, step_x):
        rect(slide, x, 4.43, 3.68, 1.20, PANEL_ALT, LINE, True)
        text(slide, number, x + 0.20, 4.62, 0.42, 0.25, 10, CYAN, True)
        text(slide, heading, x + 0.74, 4.57, 2.76, 0.31, 14, WHITE, True)
        text(slide, detail, x + 0.74, 5.02, 2.72, 0.35, 10.5, MUTED)
    arrow(slide, 4.43, 4.94, 0.22, 0.18)
    arrow(slide, 8.59, 4.94, 0.22, 0.18)

    rect(slide, 0.66, 6.01, 12.02, 0.65, "0A1928", LINE, True)
    text(slide, "STACK", 0.88, 6.22, 0.60, 0.18, 8, CYAN, True)
    text(slide, "React + TypeScript  ·  FastAPI / Python  ·  PostgreSQL  ·  Groq / Gemini / OpenRouter",
         1.66, 6.15, 7.55, 0.25, 10, WHITE, True)
    text(slide, "Agentic relevance: policy selects the next learning action from saved evidence.",
         8.85, 6.14, 3.52, 0.38, 9, MINT, True)

    add_notes(slide, """TIME: 45 seconds. SPEAKING ROLE: project framing and problem statement; assign a named Team TNT presenter.
Introduce Curiosity as a learning assistant, not a general-purpose autonomous agent. The problem is disconnected study content and feedback that does not guide the next session. The implemented response joins generated lessons and quizzes to saved assessment evidence and targeted revision. Briefly name the stack. Be precise: the model generates educational content; Python policy controls progression. Transition: show where each responsibility lives.""")
    return slide


def slide2(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(BG)
    header(slide, 2, "SYSTEM ARCHITECTURE", "01:00")
    title(slide, "One application, explicit learning state", "Request/response AI generation with evidence-driven backend decisions.")

    # Browser and client
    rect(slide, 0.62, 2.15, 2.18, 2.68, PANEL, LINE, True)
    label(slide, "Client", 0.88, 2.42, 1.3)
    text(slide, "Learner\nBrowser", 0.88, 2.82, 1.60, 0.68, 18, WHITE, True)
    rect(slide, 0.87, 3.74, 1.66, 0.62, PANEL_ALT)
    text(slide, "React + TypeScript\nVite SPA / API client", 0.98, 3.82, 1.45, 0.42, 9, MUTED, True)
    text(slide, "REST JSON  ·  SSE stages", 0.83, 4.54, 1.80, 0.22, 8, CYAN, True)

    # Backend modular monolith
    rect(slide, 3.38, 1.88, 5.38, 3.55, "0B1A2A", CYAN, True)
    label(slide, "Backend  /  modular monolith", 3.68, 2.12, 4.3)
    text(slide, "FastAPI orchestration", 3.68, 2.43, 3.7, 0.36, 17, WHITE, True)
    inner = [
        (3.68, "Learning routes", "Context · session save", BLUE),
        (5.33, "Adaptive policy", "Grade · choose next action", CYAN),
        (6.98, "Document + eval", "Parse / OCR · rubric", MINT),
    ]
    for x, head, body, accent in inner:
        rect(slide, x, 3.13, 1.48, 1.28, PANEL_ALT, LINE, True)
        rect(slide, x, 3.13, 1.48, 0.05, accent)
        text(slide, head, x + 0.12, 3.36, 1.25, 0.34, 11, WHITE, True)
        text(slide, body, x + 0.12, 3.83, 1.25, 0.42, 8.6, MUTED)
    text(slide, "Python functions: grade_quiz  ·  build_adaptive_path  ·  generate_lesson / retest",
         3.70, 4.69, 4.72, 0.40, 9, MINT, True)

    # External providers and state store
    rect(slide, 9.40, 1.95, 3.24, 1.37, PANEL, LINE, True)
    label(slide, "Model APIs", 9.68, 2.18, 2.1, CYAN)
    text(slide, "Groq  ·  Gemini  ·  OpenRouter", 9.68, 2.56, 2.68, 0.32, 13, WHITE, True)
    text(slide, "OpenAI-compatible requests", 9.68, 2.94, 2.55, 0.22, 9, MUTED)

    rect(slide, 9.40, 3.72, 3.24, 1.48, PANEL, LINE, True)
    label(slide, "System of record", 9.68, 3.96, 2.4, CYAN)
    text(slide, "PostgreSQL + SQLAlchemy", 9.68, 4.32, 2.72, 0.30, 13, WHITE, True)
    text(slide, "Sessions · learning events · tasks", 9.68, 4.72, 2.65, 0.25, 9, MUTED)

    arrow(slide, 2.92, 3.37, 0.26, 0.22)
    text(slide, "API", 2.88, 3.02, 0.40, 0.20, 8, MUTED, True, align=PP_ALIGN.CENTER)
    arrow(slide, 8.91, 2.47, 0.29, 0.22)
    text(slide, "prompt / JSON", 8.78, 2.12, 0.80, 0.22, 7.5, MUTED, True, align=PP_ALIGN.CENTER)
    arrow(slide, 8.91, 4.24, 0.29, 0.22)
    text(slide, "read / write", 8.79, 4.63, 0.83, 0.20, 7.5, MUTED, True, align=PP_ALIGN.CENTER)

    rect(slide, 0.64, 5.84, 11.98, 0.72, "0A1928", LINE, True)
    text(slide, "End-to-end", 0.88, 6.09, 1.03, 0.19, 8, CYAN, True)
    text(slide, "Input → context/policy → model or fixed function → validation → PostgreSQL → lesson / next action",
         2.00, 6.02, 9.98, 0.31, 11, WHITE, True)
    text(slide, "Document parsing/OCR is an in-app pipeline. No dynamic external-tool registry or provider token streaming.",
         0.88, 6.74, 11.2, 0.21, 8.5, MUTED)

    add_notes(slide, """TIME: 1 minute. SPEAKING ROLE: architecture walkthrough; assign a named Team TNT presenter.
Trace one request from the React client through FastAPI. The backend is a modular monolith, not a set of microservices. It selects fixed domain functions, calls a configured OpenAI-compatible provider when generation is needed, validates structured output, and stores sessions/evidence/tasks in PostgreSQL. Document parsing and optional OCR happen inside the application. The frontend receives JSON or application-stage SSE; model tokens are not streamed. Transition: the adaptive controller is the core decision mechanism.""")
    return slide


def slide3(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(BG)
    header(slide, 3, "AGENTIC AI IMPLEMENTATION", "02:00")
    title(slide, "The agentic part is the persisted feedback loop", "A bounded Python controller observes evidence and selects a fixed next operation.")

    nodes = [
        ("USER\nRESULT", "Quiz answers", BLUE),
        ("CONTROLLER", "Adaptive\npolicy", CYAN),
        ("DECISION", "Weak concept?\nPrerequisite?", AMBER),
        ("FUNCTION", "Grade / revise /\ngenerate retest", MINT),
        ("OBSERVATION", "Score + task\nstate saved", BLUE),
        ("NEXT ACTION", "Revise, retest,\nor advance", CYAN),
        ("LEARNER", "New lesson or\npractice", MINT),
    ]
    start_x, node_w, gap = 0.58, 1.52, 0.32
    for i, (head, detail, accent) in enumerate(nodes):
        x = start_x + i * (node_w + gap)
        rect(slide, x, 2.12, node_w, 1.24, PANEL, LINE, True)
        text(slide, head, x + 0.12, 2.29, node_w - 0.24, 0.25, 8, accent, True, align=PP_ALIGN.CENTER)
        text(slide, detail, x + 0.10, 2.68, node_w - 0.20, 0.45, 10, WHITE, True, align=PP_ALIGN.CENTER)
        if i < len(nodes) - 1:
            arrow(slide, x + node_w + 0.05, 2.65, 0.20, 0.17, CYAN)

    # Control dimensions
    cards = [
        (0.62, "AUTONOMY", "Rules decide topic state and next recommendation. A score >85 can pass; prerequisites also gate availability.", CYAN),
        (3.70, "PLANNING + REASONING", "build_adaptive_path reads coverage, scores, trend, prerequisites and active tasks; revision_task_specs scopes misses.", BLUE),
        (6.78, "TOOLS / ACTIONS", "Fixed Python calls: grade_quiz, generate_lesson, generate_retest_quiz; PostgreSQL reads/writes. No model-selected tools.", MINT),
        (9.86, "MEMORY + FEEDBACK", "learning_events, adaptive_tasks and sessions persist outcomes; a later learner/API action resumes the loop.", AMBER),
    ]
    for x, heading, detail, accent in cards:
        rect(slide, x, 3.78, 2.84, 1.63, PANEL_ALT, LINE, True)
        label(slide, heading, x + 0.18, 4.02, 2.48, accent)
        text(slide, detail, x + 0.18, 4.39, 2.46, 0.79, 10, WHITE)

    rect(slide, 0.64, 5.75, 12.02, 0.84, "201A15", "604726", True)
    text(slide, "BOUNDARY", 0.89, 6.06, 0.85, 0.18, 8, AMBER, True)
    text(slide, "No multi-agent collaboration  ·  no LLM tool-calling  ·  no model-authored plan / reflection loop",
         1.92, 5.99, 10.25, 0.30, 11, WHITE, True)
    text(slide, "The “agent” is a deterministic application workflow around LLM generation, not an autonomous LLM agent.",
         0.90, 6.84, 11.50, 0.21, 9, MUTED, italic=True)

    add_notes(slide, """TIME: 2 minutes. SPEAKING ROLE: adaptive workflow / implementation detail; assign a named Team TNT presenter.
Walk left to right: the learner submits answers; grade_quiz checks the saved answer key; results and question/concept outcomes become learning evidence; the rules identify missed concepts or use a topic fallback; revision content is generated and persisted; after the learner completes revision, a three-question retest is created; the same grading path either marks the task mastered or repeats revision. The loop spans requests and learner actions; it is not an unattended autonomous run.
Explain autonomy precisely: Python code selects among fixed statuses/actions using evidence and prerequisite rules. Reasoning is explicit policy, not hidden model chain-of-thought. Tools are fixed functions and database operations, not dynamic LLM tool calls. No collaborating agents are implemented. Pause at the boundary strip; this distinction is important for evaluation.""")
    return slide


def slide4(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(BG)
    header(slide, 4, "WORKING IMPLEMENTATION + DEMO", "02:00  /  LIVE")
    title(slide, "Show the evidence changing the next action", "Use one classroom topic with a prepared learner account and persisted revision task.")

    rect(slide, 0.62, 1.90, 7.00, 4.18, PANEL, LINE, True)
    if SCREENSHOT.exists():
        slide.shapes.add_picture(str(SCREENSHOT), Inches(0.78), Inches(2.07), width=Inches(6.68), height=Inches(3.76))
    text(slide, "ACTUAL LOCAL FRONTEND  ·  ENTRY SCREEN", 0.84, 5.91, 4.7, 0.16, 8, CYAN, True)

    rect(slide, 7.92, 1.90, 4.74, 4.18, PANEL, LINE, True)
    label(slide, "2-minute demo path", 8.22, 2.18, 3.0)
    demo = [
        ("00:00", "Open published topic + learner path"),
        ("00:25", "Submit quiz; show deterministic score + weak concept"),
        ("00:55", "Open generated revision task; inspect persisted status"),
        ("01:25", "Complete revision; request the three-question retest"),
        ("01:50", "Show task/evidence update and next recommendation"),
    ]
    for i, (stamp, detail) in enumerate(demo):
        y = 2.63 + i * 0.56
        text(slide, stamp, 8.24, y, 0.54, 0.22, 9, CYAN, True)
        text(slide, detail, 8.98, y - 0.02, 3.32, 0.38, 10, WHITE)

    rect(slide, 0.65, 6.32, 12.00, 0.60, "0A1928", LINE, True)
    text(slide, "ENGINEERING", 0.88, 6.54, 0.91, 0.16, 8, CYAN, True)
    text(slide, "Schema validation  ·  deterministic grading  ·  idempotent completion  ·  failed-generation state + retry",
         1.92, 6.47, 10.25, 0.23, 9.5, WHITE, True)

    add_notes(slide, """TIME: 2 minutes including live demonstration. SPEAKING ROLE: demo driver; assign a named Team TNT presenter and a backup operator.
The screenshot is an authentic capture of the local frontend entry screen, not a generated lesson or a claim that the backend ran during deck creation. Before presenting, start the configured backend and database, sign in, and prepare a published topic with an existing learner attempt. Demonstrate the five timestamped actions: open progress, submit answers, inspect targeted revision, complete it, launch the fresh retest, and show updated evidence/next action. Do not spend the demo waiting on model generation; prepare revision content or use a stable test account. If the live environment is unavailable, state that clearly and use the persisted implementation/test path without presenting seeded values as live results.
Engineering challenges addressed in the code include schema validation of model JSON, deterministic quiz grading, idempotent completion, and task failure/retry state. The live backend and provider were not verified in this environment.""")
    return slide


def slide5(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(BG)
    header(slide, 5, "RESULTS + CONTRIBUTIONS", "00:45  /  THEN 03:30 Q&A")
    title(slide, "Implemented, measured, and still bounded", "Evaluation is a small output-quality study, not proof of factuality or learning gain.")

    metrics = [
        (0.65, "4.94 / 5", "Answer relevance", "n = 9  ·  primary judge", CYAN),
        (4.78, "4.78 / 5", "Completeness", "n = 9  ·  primary judge", BLUE),
        (8.91, "4.22 / 5", "Pedagogical quality", "n = 9  ·  primary judge", MINT),
    ]
    for x, value, name, sub, accent in metrics:
        rect(slide, x, 1.88, 3.76, 1.18, PANEL, LINE, True)
        text(slide, value, x + 0.20, 2.10, 1.68, 0.42, 22, accent, True, font="Aptos Display")
        text(slide, name, x + 1.92, 2.11, 1.58, 0.30, 11, WHITE, True)
        text(slide, sub, x + 0.21, 2.67, 3.30, 0.18, 8.5, MUTED)

    rect(slide, 0.65, 3.38, 5.80, 1.42, PANEL_ALT, LINE, True)
    label(slide, "Implementation outcome", 0.92, 3.65, 3.1, CYAN)
    text(slide, "Persisted adaptive cycle: assessment evidence → focused revision → fresh retest → mastery / repeat.",
         0.92, 4.03, 5.16, 0.55, 12, WHITE, True)

    rect(slide, 6.78, 3.38, 5.86, 1.42, PANEL_ALT, LINE, True)
    label(slide, "Team TNT contributions", 7.06, 3.65, 3.4, AMBER)
    text(slide, "[Member name] → [verified contribution]   ·   repeat for each teammate",
         7.06, 4.04, 5.16, 0.45, 11, WHITE, True)
    text(slide, "Individual names / ownership were not supplied in the project materials.",
         7.06, 4.52, 5.12, 0.18, 8, MUTED)

    rect(slide, 0.65, 5.10, 12.00, 1.17, "201A15", "604726", True)
    label(slide, "Limits + next", 0.92, 5.35, 2.0, AMBER)
    text(slide, "9 examples; factual-correctness score unavailable; no human agreement. Expand reference-backed review, human ratings, and adaptive-policy evaluation.",
         2.40, 5.29, 9.83, 0.55, 10.5, WHITE)

    text(slide, "Takeaway: a real evidence-driven adaptive workflow; not a multi-agent or LLM-tool-calling system.",
         0.92, 6.59, 11.3, 0.30, 12, CYAN, True)

    add_notes(slide, """TIME: 45 seconds, then 3 minutes 30 seconds for Q&A (total presentation duration: 10 minutes). SPEAKING ROLE: results, conclusion, and Q&A lead; assign a named Team TNT presenter. Other members should take questions in their verified contribution areas.
Report these means as LLM-judge scores on a five-point rubric over nine examples. The run had 23 successful judge records and one failed call; the dataset is small and difficulty-skewed. Factual correctness had no scorable samples because verified references were absent, and no human ratings/agreement were supplied. Do not say these results prove correctness or learning outcomes. Individual contribution names are intentionally editable because the repository contains no team roster or ownership mapping. Close on the implemented claim: evidence-driven, bounded adaptation around LLM generation. Invite questions.""")
    return slide


def build():
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    prs.core_properties.title = "Curiosity | Agentic AI Course Project — Team TNT"
    prs.core_properties.subject = "Five-slide technical evaluation presentation"
    prs.core_properties.author = "Team TNT"
    slide1(prs)
    slide2(prs)
    slide3(prs)
    slide4(prs)
    slide5(prs)
    prs.save(OUT)
    print(f"Created {OUT}")
    print(f"Slides: {len(prs.slides)}")
    print(f"Screenshot embedded: {SCREENSHOT.exists()}")


if __name__ == "__main__":
    build()