"""Pydantic request/response models for the API layer."""

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from backend.sources.models import JurisdictionCode, Slug


class ScopeFields(BaseModel):
    """The legal scope a client can set. A state named in the query wins over ``jurisdiction``."""

    jurisdiction: Optional[JurisdictionCode] = Field(
        None,
        description='Default jurisdiction code when the query names no state, e.g. "us-wi", '
        'or "us-wi-madison" to include that city\'s municipal code',
    )
    as_of: Optional[date] = Field(None, description="Answer with the law in force on this date")
    agency: Optional[Slug] = Field(
        None,
        description="The agency whose own policies apply; defaults to the agency the caller is "
        "authenticated as. Its limited-access documents need that authentication.",
    )


class ChatRequest(ScopeFields):
    """Request body for the /chat endpoint."""

    query: str = Field(..., min_length=1, max_length=2000, description="The user's question")
    session_id: Optional[str] = Field(None, description="Optional session identifier")


class SourceInfo(BaseModel):
    """A single source citation."""

    title: str
    source_file: str
    context_header: str = ""
    relevance: str = ""
    source_type: str = ""
    document: str = ""
    score: float = 0.0
    chunk_id: str = ""
    statute_numbers: str = ""
    case_citations: str = ""
    start_page: int = 0
    end_page: int = 0
    # The provision's citation and publisher link, when the query cites it.
    citation: str = ""
    publisher_url: str = ""

    @field_validator(
        "context_header", "relevance", "source_file", "source_type",
        "document", "chunk_id", "statute_numbers", "case_citations",
        "citation", "publisher_url",
        mode="before",
    )
    @classmethod
    def coerce_none_to_empty(cls, v: object) -> str:
        """Accept None gracefully and convert to empty string."""
        return v if v is not None else ""


class ResponseFlags(BaseModel):
    """Boolean flags about response quality and safety."""

    LOW_CONFIDENCE: bool = False
    OUTDATED_POSSIBLE: bool = False
    JURISDICTION_NOTE: bool = False
    USE_OF_FORCE_CAUTION: bool = False


class PassageCitation(BaseModel):
    chunk_id: str
    quote: str


class AnswerParagraph(BaseModel):
    text: str
    citations: list[PassageCitation]


class ScopeInfo(BaseModel):
    """The scope an answer was retrieved in, or the choice the user must make."""

    jurisdictions: list[str] = []
    as_of: Optional[date] = None
    # True when the answer describes the law on a past date.
    historical: bool = False
    agency: Optional[str] = None
    # The city or county whose municipal code applies, e.g. "us-wi-madison".
    locality: Optional[str] = None
    # The agency the caller is authenticated as, whose limited-access documents apply.
    authorized_agency: Optional[str] = None
    notes: list[str] = []
    # Indexed states to choose from when the query and request name none.
    jurisdiction_options: list[str] = []


class ProvisionInfo(BaseModel):
    """A provision an exact citation resolved to."""

    # As the publisher cites it, e.g. "Wis. Stat. § 346.63(1)".
    citation: str
    # The stable ID from the provision contract, e.g. "us-wi:statutes:346.63".
    provision_id: str
    # The section's caption, e.g. "346.63 Operating under influence of intoxicant or other drug."
    heading: str
    jurisdiction: str
    # The date the text was resolved as in force on.
    as_of: date
    # A deep link to the pinpoint on the publisher's site, when it has one.
    publisher_url: Optional[str] = None


class ChatResponse(BaseModel):
    """Response body for the /chat endpoint."""

    answer: str
    sources: list[SourceInfo] = []
    answer_paragraphs: list[AnswerParagraph] = []
    evidence_status: Literal["supported", "partial", "insufficient"] | None = None
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    flags: ResponseFlags = ResponseFlags()
    disclaimer: str
    scope: Optional[ScopeInfo] = None
    # Set when the answer is a cited provision's verbatim text, looked up
    # without a query embedding or an answer model.
    provision: Optional[ProvisionInfo] = None


class SearchRequest(ScopeFields):
    """Request body for the /search endpoint (retrieval only, no LLM)."""

    query: str = Field(..., min_length=1, max_length=2000)
    n_results: int = Field(10, ge=1, le=50)


class SearchResult(BaseModel):
    """A single search result."""

    id: str
    document: str
    metadata: dict
    score: float


class SearchResponse(BaseModel):
    """Response body for the /search endpoint."""

    results: list[SearchResult]
    enhanced_query: dict
    scope: ScopeInfo


class HealthResponse(BaseModel):
    """Response body for the /health endpoint."""

    status: str = "ok"
    collection_count: int = 0
