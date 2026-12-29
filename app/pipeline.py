import re
from datetime import date

import fitz

from app.models import (
    ExtractionField,
    ExtractionResult,
    InvoiceInput,
    InvoiceStatus,
)


def extract_text_from_pdf_bytes(data: bytes) -> str:
    doc = fitz.open(stream=data, filetype="pdf")
    parts = [page.get_text("text") for page in doc]
    doc.close()
    return "\n".join(parts).strip()


def _extract_amount(pattern: str, text: str, default: float = 0.0) -> float:
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        return default
    raw = re.sub(r"[^\d.,]", "", match.group(1)).strip()
    if not raw:
        return default

    if "," in raw and "." in raw:
        decimal_separator = "," if raw.rfind(",") > raw.rfind(".") else "."
        grouping_separator = "." if decimal_separator == "," else ","
        raw = raw.replace(grouping_separator, "").replace(decimal_separator, ".")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts[-1]) in {1, 2}:
            raw = "".join(parts[:-1]).replace(".", "") + "." + parts[-1]
        else:
            raw = raw.replace(",", "").replace(".", "")
    elif raw.count(".") == 1:
        whole, fraction = raw.split(".")
        raw = whole + "." + fraction if len(fraction) in {1, 2} else whole + fraction
    elif raw.count(".") > 1:
        raw = raw.replace(".", "")
    try:
        return float(raw)
    except ValueError:
        return default


def parse_invoice_text(text: str, filename: str = "upload.txt") -> InvoiceInput:
    vendor_match = re.search(r"(?:firma|satıcı|vendor)[:\s]+([^\n]+)", text, re.IGNORECASE)
    inv_match = re.search(r"(?:fatura\s*no|invoice\s*no)[:\s]+([A-Z0-9\-]+)", text, re.IGNORECASE)
    date_match = re.search(r"(\d{4}-\d{2}-\d{2})", text)

    subtotal = _extract_amount(r"(?:ara\s*toplam|(?<![A-Za-z])subtotal\b)[:\s]+([\d.,]+)", text)
    tax = _extract_amount(r"(?:kdv|(?<![A-Za-z])(?:vat|tax)\b)[:\s]+([\d.,]+)", text)
    total = _extract_amount(r"(?:genel\s*toplam|(?<![A-Za-z])total\b)[:\s]+([\d.,]+)", text)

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


def analyze_extraction(text: str, filename: str = "upload.txt") -> ExtractionResult:
    parsed = parse_invoice_text(text, filename=filename)
    fields: dict[str, ExtractionField] = {}

    expected_fields = {
        "vendor": parsed.vendor,
        "invoice_no": parsed.invoice_no,
        "issue_date": parsed.issue_date.isoformat(),
        "subtotal": parsed.subtotal,
        "tax": parsed.tax,
        "total": parsed.total,
        "currency": parsed.currency,
    }
    label_patterns = {
        "vendor": r"(?:firma|satıcı|vendor)\s*[:\-]",
        "invoice_no": r"(?:fatura\s*no|invoice\s*no)\s*[:\-]",
        "issue_date": r"(?:tarih|date)\s*[:\-]",
        "subtotal": r"(?:ara\s*toplam|subtotal)\s*[:\-]",
        "tax": r"(?:kdv|vat|tax)\s*[:\-]",
        "total": r"(?:genel\s*toplam|total)\s*[:\-]",
        "currency": r"(TRY|EUR|USD)",
    }

    for name, value in expected_fields.items():
        pattern = label_patterns[name]
        matched = re.search(pattern, text, re.IGNORECASE) is not None
        fallback = name == "issue_date" and re.search(r"\d{4}-\d{2}-\d{2}", text) is not None
        source = "label" if matched else ("date_pattern" if fallback else "fallback")
        confidence = 0.92 if matched or fallback else 0.35

        if name in {"subtotal", "tax", "total"}:
            confidence = 0.88 if matched and value != 0.0 else 0.25

        if name == "vendor" and filename.rsplit(".", 1)[0] == str(value):
            confidence = 0.30

        fields[name] = ExtractionField(
            value=value,
            confidence=confidence,
            source=source,
        )

    overall_confidence = round(
        sum(field.confidence for field in fields.values()) / len(fields),
        2,
    )
    return ExtractionResult(fields=fields, overall_confidence=overall_confidence)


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
    while issues and attempts < max_retries:
        attempts += 1

    if not issues:
        return InvoiceStatus.APPROVED, issues, attempts

    if invoice.total <= 0:
        return InvoiceStatus.DEAD_LETTER, issues, attempts

    return InvoiceStatus.NEEDS_REVIEW, issues, attempts
