from contextlib import asynccontextmanager
from typing import Literal

import fitz
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse

from app.db import (
    export_csv,
    get_invoice,
    init_db,
    insert_invoice,
    list_invoices,
    update_review,
)
from app.models import InvoiceInput, ReviewDecision
from app.pipeline import extract_text_from_pdf_bytes, parse_invoice_text, validate_and_route


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="InvoicePipe API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/invoices/ingest")
def ingest_invoice(payload: InvoiceInput) -> dict:
    status, issues, attempts = validate_and_route(payload)
    record = payload.model_dump()
    record["status"] = status.value
    record["issues"] = issues
    record["attempts"] = attempts
    invoice_id = insert_invoice(record)
    return {"id": invoice_id, "status": status.value, "issues": issues, "attempts": attempts}


@app.post("/invoices/upload")
async def upload_invoice(file: UploadFile = File(...)) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Boş dosya yüklenemez.")

    filename = file.filename or "document.txt"
    try:
        if filename.lower().endswith(".pdf"):
            text = extract_text_from_pdf_bytes(content)
        else:
            text = content.decode("utf-8", errors="replace")
    except fitz.FileDataError as exc:
        raise HTTPException(status_code=400, detail="PDF dosyası okunamadı.") from exc

    parsed = parse_invoice_text(text, filename=filename)
    status, issues, attempts = validate_and_route(parsed)
    record = parsed.model_dump()
    record["status"] = status.value
    record["issues"] = issues
    record["attempts"] = attempts
    invoice_id = insert_invoice(record)
    return {"id": invoice_id, "status": status.value, "issues": issues, "attempts": attempts}


@app.get("/invoices")
def get_invoices(
    status: Literal["approved", "needs_review", "dead_letter"] | None = None,
) -> list[dict]:
    return list_invoices(status=status)


@app.get("/invoices/{invoice_id}")
def get_invoice_detail(invoice_id: int) -> dict:
    invoice = get_invoice(invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Fatura bulunamadı.")
    return invoice


@app.post("/invoices/{invoice_id}/review")
def review_invoice(invoice_id: int, decision: ReviewDecision) -> dict:
    updated = update_review(invoice_id, decision.approve, decision.note)
    if not updated:
        raise HTTPException(status_code=404, detail="Fatura bulunamadı.")
    return updated


@app.get("/invoices/export/csv", response_class=PlainTextResponse)
def download_csv() -> str:
    return export_csv()
