from typing import Literal

from pydantic import BaseModel, Field

CriterionName = Literal["accuracy", "depth", "examples", "structure", "clarity", "relevance"]


class Criterion(BaseModel):
    score: int = Field(ge=0, le=2, description="0 = missing or wrong, 1 = partial, 2 = full")
    evidence: str = Field(
        description="Exact quote from the candidate's answer (up to 200 characters) that supports the score; empty string if the answer has nothing relevant"
    )
    comment: str = Field(description="One sentence that explains the score")


class TechnicalReview(BaseModel):
    accuracy: Criterion = Field(description="Are the stated facts correct?")
    depth: Criterion = Field(description="Does the answer go beyond a definition: mechanisms, trade-offs, limits?")
    examples: Criterion = Field(description="Does the answer give a concrete example or practical case?")
    factual_errors: list[str] = Field(description="Wrong statements found in the answer; empty list if none")


class CommunicationReview(BaseModel):
    structure: Criterion = Field(description="Is the answer organised: claim, explanation, example or situation, action, result?")
    clarity: Criterion = Field(description="Is the answer easy to follow and free of filler?")
    relevance: Criterion = Field(description="Does the answer address the question that was asked?")


class Improvement(BaseModel):
    criterion: CriterionName = Field(description="Rubric criterion this advice improves")
    advice: str = Field(description="One concrete action the candidate can take")


class Feedback(BaseModel):
    summary: str = Field(description="Two sentences: overall impression and the main thing to fix")
    strengths: list[str] = Field(description="What the candidate did well, tied to the answer")
    improvements: list[Improvement] = Field(description="Advice for criteria that scored below 2")
    model_answer_outline: list[str] = Field(description="Key points a strong answer to this question contains")


class Verdict(BaseModel):
    decision: Literal["APPROVE", "REVISE"]
    comments: list[str] = Field(description="Specific changes the feedback writer must make")


class SoloResult(BaseModel):
    technical: TechnicalReview
    communication: CommunicationReview
    feedback: Feedback


class HumanDecision(BaseModel):
    decision: Literal["approve", "reject"] = Field(description="approve = publish the feedback, reject = do not publish it")
    comment: str = Field(default="", description="Optional note from the human reviewer")
