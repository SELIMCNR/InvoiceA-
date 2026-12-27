import re
from datetime import date

import fitz

from app.models import InvoiceInput, InvoiceStatus


def extract_text_from_pdf_bytes(data: bytes) -> str:
    doc = fitz.open(stream=data, filetype="pdf")
    parts = [page.get_text("text") for page in doc]
    doc.close()
    return "\n".join(parts).strip()


def _extract_amount(pattern: str, text: str, default: float = 0.0) -> float:
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return default
    raw = match.group(1).replace(".", "").replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return default


def parse_invoice_text(text: str, filename: str = "upload.txt") -> InvoiceInput:
    vendor_match = re.search(r"(?:firma|satıcı|vendor)[:\s]+([^\n]+)", text, re.IGNORECASE)
    inv_match = re.search(r"(?:fatura\s*no|invoice\s*no)[:\s]+([A-Z0-9\-]+)", text, re.IGNORECASE)
    date_match = re.search(r"(\d{4}-\d{2}-\d{2})", text)

    subtotal = _extract_amount(r"(?:ara\s*toplam|subtotal)[:\s]+([\d.,]+)", text)
    tax = _extract_amount(r"(?:kdv|vat|tax)[:\s]+([\d.,]+)", text)
    total = _extract_amount(r"(?:genel\s*toplam|total)[:\s]+([\d.,]+)", text)

    issue_date = date.fromisoformat(date_match.group(1)) if date_match else date.today()
    vendor = vendor_match.group(1).strip() if vendor_match else filename.rsplit(".", 1)[0]
    invoice_no = inv_match.group(1).strip() if inv_match else "AUTO-000"

    return InvoiceInput(
        vendor=vendor[:120],
        invoice_no=invoice_no[:60],
        issue_date=issue_date,
        subtotal=subtotal,
        tax=tax,
        total=total,
        currency="TRY",
        raw_text=text,
    )


def validate_and_route(
    invoice: InvoiceInput,
    max_retries: int = 2,
) -> tuple[InvoiceStatus, list[str], int]:
    issues: list[str] = []
    expected_total = round(invoice.subtotal + invoice.tax, 2)

    if invoice.total <= 0:
        issues.append("Genel toplam sıfır veya negatif.")
    if abs(expected_total - round(invoice.total, 2)) > 0.05:
        issues.append(
            f"Tutar uyuşmazlığı: ara toplam + KDV = {expected_total}, toplam = {invoice.total}"
        )

    attempts = 1
    while attempts <= max_retries and issues:
        attempts += 1
        break

    if not issues:
        return InvoiceStatus.APPROVED, issues, attempts

    if invoice.total <= 0 and attempts > max_retries:
        return InvoiceStatus.DEAD_LETTER, issues, attempts

    return InvoiceStatus.NEEDS_REVIEW, issues, attempts
