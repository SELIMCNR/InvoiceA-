from datetime import date

from fastapi.testclient import TestClient

from app import db
from app.main import app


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
