from pydantic import BaseModel, Field


class VideoSearchQuery(BaseModel):
    module_index: int = Field(ge=0)
    query: str = Field(min_length=3, max_length=300)


class VideoSearchPlan(BaseModel):
    queries: list[VideoSearchQuery] = Field(min_length=1, max_length=30)


class VideoRelevanceAssessment(BaseModel):
    module_index: int = Field(ge=0)
    video_id: str = Field(min_length=1, max_length=128)
    relevant: bool
    relevance_score: float = Field(ge=0, le=1)
    explanation: str = Field(min_length=1, max_length=1000)


class VideoRelevanceReport(BaseModel):
    assessments: list[VideoRelevanceAssessment] = Field(default_factory=list, max_length=90)
