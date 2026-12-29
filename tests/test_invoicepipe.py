from datetime import date

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.pipeline import parse_invoice_text


def test_parse_invoice_text_supports_turkish_and_us_amount_formats():
    turkish = parse_invoice_text(
        "Firma: Örnek Ltd.\n"
        "Fatura No: INV-TR-01\n"
        "Ara Toplam: 1.234,56\n"
        "KDV: 246,91\n"
        "Genel Toplam: 1.481,47\n"
    )
    us = parse_invoice_text(
        "Vendor: Example Inc.\n"
        "Invoice No: INV-US-01\n"
        "Subtotal: 1,234.56\n"
        "Tax: 246.91\n"
        "Total: 1,481.47\n"
    )

    assert turkish.subtotal == 1234.56
    assert turkish.tax == 246.91
    assert turkish.total == 1481.47
    assert us.subtotal == 1234.56
    assert us.tax == 246.91
    assert us.total == 1481.47


def test_ingest_approved_and_needs_review(tmp_path, monkeypatch):
    test_db = tmp_path / "test.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db(test_db)

    client = TestClient(app)

    ok_res = client.post(
        "/invoices/ingest",
        json={
            "vendor": "Çınar Tedarik",
            "invoice_no": "INV-2026-01",
            "issue_date": str(date.today()),
            "subtotal": 1000.0,
            "tax": 200.0,
            "total": 1200.0,
            "currency": "TRY",
        },
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "approved"

    bad_res = client.post(
        "/invoices/ingest",
        json={
            "vendor": "Hatalı A.Ş.",
            "invoice_no": "INV-2026-02",
            "issue_date": str(date.today()),
            "subtotal": 1000.0,
            "tax": 200.0,
            "total": 1500.0,
            "currency": "TRY",
        },
    )
    assert bad_res.status_code == 200
    assert bad_res.json()["status"] == "needs_review"

    inv_id = bad_res.json()["id"]
    rev_res = client.post(
        f"/invoices/{inv_id}/review",
        json={"approve": True, "note": "Kargo bedeli dahil teyit edildi."},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "approved"

    csv_res = client.get("/invoices/export/csv")
    assert csv_res.status_code == 200
    assert "INV-2026-01" in csv_res.text


def test_upload_text_invoice(tmp_path, monkeypatch):
    test_db = tmp_path / "upload.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db(test_db)
    client = TestClient(app)

    text = """Fatura No: INV-2026-10
Tarih: 2026-12-28
Firma: Örnek Ltd.
Ara Toplam: 100
KDV: 20
Genel Toplam: 120
"""
    response = client.post(
        "/invoices/upload",
        files={"file": ("invoice.txt", text.encode("utf-8"), "text/plain")},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "approved"


def test_invalid_pdf_returns_bad_request(tmp_path, monkeypatch):
    test_db = tmp_path / "invalid-pdf.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db(test_db)
    client = TestClient(app)

    response = client.post(
        "/invoices/upload",
        files={"file": ("invoice.pdf", b"not a pdf", "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "PDF dosyası okunamadı."


def test_rejected_review_requires_note():
    client = TestClient(app)
    response = client.post(
        "/invoices/1/review",
        json={"approve": False, "note": "   "},
    )

    assert response.status_code == 422


def test_get_invoice_detail_and_not_found(tmp_path, monkeypatch):
    test_db = tmp_path / "detail.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db(test_db)
    client = TestClient(app)

    create_response = client.post(
        "/invoices/ingest",
        json={
            "vendor": "Detay Tedarik",
            "invoice_no": "INV-2026-99",
            "issue_date": str(date.today()),
            "subtotal": 50,
            "tax": 10,
            "total": 60,
            "currency": "try",
        },
    )
    invoice_id = create_response.json()["id"]

    detail_response = client.get(f"/invoices/{invoice_id}")
    missing_response = client.get("/invoices/999999")

    assert create_response.status_code == 200
    assert detail_response.status_code == 200
    assert detail_response.json()["currency"] == "TRY"
    assert missing_response.status_code == 404


def test_upload_returns_extraction_confidence(tmp_path, monkeypatch):
    test_db = tmp_path / "confidence.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db(test_db)
    client = TestClient(app)

    text = """Firma: Yapay Zeka Yazilim
Fatura No: AI-2026-01
Tarih: 2026-12-28
Ara Toplam: 80
KDV: 20
Genel Toplam: 100
"""
    response = client.post(
        "/invoices/upload",
        files={"file": ("ai-invoice.txt", text.encode("utf-8"), "text/plain")},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["extraction_confidence"] >= 0.75
    assert body["extraction_fields"]["vendor"]["confidence"] >= 0.90
    assert body["extraction_fields"]["total"]["source"] == "label"


def test_missing_upload_fields_have_low_confidence(tmp_path, monkeypatch):
    test_db = tmp_path / "low-confidence.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db(test_db)
    client = TestClient(app)

    response = client.post(
        "/invoices/upload",
        files={"file": ("unknown.txt", b"Bu belge bir fatura icermiyor.", "text/plain")},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["extraction_confidence"] < 0.75
    assert body["extraction_fields"]["total"]["confidence"] < 0.40
