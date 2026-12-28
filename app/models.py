from datetime import date
from enum import Enum

from pydantic import BaseModel, Field, model_validator


class InvoiceStatus(str, Enum):
    APPROVED = "approved"
    NEEDS_REVIEW = "needs_review"
    DEAD_LETTER = "dead_letter"


class ExtractionField(BaseModel):
    value: str | float | int | None
    confidence: float = Field(ge=0, le=1)
    source: str


class ExtractionResult(BaseModel):
    fields: dict[str, ExtractionField]
    overall_confidence: float = Field(ge=0, le=1)


class InvoiceInput(BaseModel):
    vendor: str = Field(..., min_length=2, max_length=120)
    invoice_no: str = Field(..., min_length=2, max_length=60)
    issue_date: date
    subtotal: float = Field(..., ge=0)
    tax: float = Field(..., ge=0)
    total: float = Field(..., ge=0)
    currency: str = Field(default="TRY", min_length=3, max_length=3)
    raw_text: str = Field(default="")

    @model_validator(mode="before")
    @classmethod
    def normalize_currency(cls, data):
        if isinstance(data, dict) and "currency" in data:
            data = dict(data)
            data["currency"] = str(data["currency"]).upper()
        return data


class InvoiceRecord(InvoiceInput):
    id: int
    status: InvoiceStatus
    issues: list[str] = Field(default_factory=list)
    attempts: int = 1


class ReviewDecision(BaseModel):
    approve: bool
    note: str | None = None

    @model_validator(mode="after")
    def validate_note(self) -> "ReviewDecision":
        if not self.approve and (not self.note or not self.note.strip()):
            raise ValueError("Reddedilen fatura için kısa bir not zorunludur.")
        return self
