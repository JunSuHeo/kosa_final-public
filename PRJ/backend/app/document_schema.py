"""Page-addressable, immutable PDF analysis shared by chat and planning."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class DocumentModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DocumentPage(DocumentModel):
    page: int = Field(ge=1, le=30)
    text: str = Field(max_length=6000)
    requirements: list[str] = Field(max_length=20)
    visuals: list[str] = Field(max_length=10)
    uncertainties: list[str] = Field(max_length=10)


class DocumentAnalysis(DocumentModel):
    summary: str = Field(min_length=1, max_length=3000)
    pages: list[DocumentPage] = Field(min_length=1, max_length=30)


class DocumentSource(DocumentModel):
    id: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    filename: str = Field(min_length=1, max_length=200)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    provider: str
    model: str
    ai_mode: Literal["live", "mock"]
    prompt_version: Literal["document.v1"]
    analysis: DocumentAnalysis


def page_text(page):
    return "\n".join([page["text"], *page["requirements"], *page["visuals"]])


def evidence_pages(documents):
    return {f"{doc['id']}:{page['page']}": page for doc in documents for page in doc["analysis"]["pages"]}
