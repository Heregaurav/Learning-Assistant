from pydantic import BaseModel, Field


class CurriculumConceptDraft(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    prerequisites: list[str] = Field(default_factory=list)


class CurriculumTopicDraft(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=3000)
    learningObjectives: list[str] = Field(default_factory=list, max_length=30)
    prerequisites: list[str] = Field(default_factory=list)
    concepts: list[CurriculumConceptDraft] = Field(default_factory=list, max_length=50)
    materials: list[dict] = Field(default_factory=list, max_length=30)


class CurriculumModuleDraft(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    topics: list[CurriculumTopicDraft] = Field(min_length=1, max_length=50)


class CurriculumDraft(BaseModel):
    modules: list[CurriculumModuleDraft] = Field(min_length=1, max_length=30)


class ReflectionResult(BaseModel):
    status: str = Field(pattern="^(approved|needs_revision)$")
    issues: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
