import csv
import io
import json
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path("invoicepipe.db")


def get_conn(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | None = None) -> None:
    path = db_path or DB_PATH
    with get_conn(path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vendor TEXT NOT NULL,
                invoice_no TEXT NOT NULL,
                issue_date TEXT NOT NULL,
                subtotal REAL NOT NULL,
                tax REAL NOT NULL,
                total REAL NOT NULL,
                currency TEXT NOT NULL,
                status TEXT NOT NULL,
                issues_json TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 1,
                review_note TEXT,
                extraction_confidence REAL,
                extraction_fields_json TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(invoices)").fetchall()
        }
        if "extraction_confidence" not in columns:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN extraction_confidence REAL"
            )
        if "extraction_fields_json" not in columns:
            conn.execute(
                "ALTER TABLE invoices ADD COLUMN extraction_fields_json TEXT"
            )
        conn.commit()


def insert_invoice(payload: dict[str, Any], db_path: Path | None = None) -> int:
    path = db_path or DB_PATH
    with get_conn(path) as conn:
        cur = conn.execute(
            """
            INSERT INTO invoices (
                vendor, invoice_no, issue_date, subtotal, tax, total,
                currency, status, issues_json, attempts,
                extraction_confidence, extraction_fields_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["vendor"],
                payload["invoice_no"],
                str(payload["issue_date"]),
                payload["subtotal"],
                payload["tax"],
                payload["total"],
                payload["currency"],
                payload["status"],
                json.dumps(payload["issues"], ensure_ascii=False),
                payload["attempts"],
                payload.get("extraction_confidence"),
                json.dumps(
                    payload.get("extraction_fields", {}),
                    ensure_ascii=False,
                    default=str,
                ),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_invoices(status: str | None = None, db_path: Path | None = None) -> list[dict[str, Any]]:
    path = db_path or DB_PATH
    with get_conn(path) as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM invoices WHERE status = ? ORDER BY id DESC", (status,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM invoices ORDER BY id DESC").fetchall()

        result = []
        for r in rows:
            item = dict(r)
            item["issues"] = json.loads(item.pop("issues_json"))
            item["extraction_fields"] = (
                json.loads(item.pop("extraction_fields_json"))
                if item.get("extraction_fields_json")
                else {}
            )
            result.append(item)
        return result


def get_invoice(invoice_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    path = db_path or DB_PATH
    with get_conn(path) as conn:
        row = conn.execute(
            "SELECT * FROM invoices WHERE id = ?",
            (invoice_id,),
        ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["issues"] = json.loads(item.pop("issues_json"))
        item["extraction_fields"] = (
            json.loads(item.pop("extraction_fields_json"))
            if item.get("extraction_fields_json")
            else {}
        )
        return item


def update_review(
    invoice_id: int,
    approve: bool,
    note: str | None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    path = db_path or DB_PATH
    new_status = "approved" if approve else "dead_letter"
    with get_conn(path) as conn:
        cur = conn.execute(
            "UPDATE invoices SET status = ?, review_note = ? WHERE id = ?",
            (new_status, note, invoice_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
        item = dict(row)
        item["issues"] = json.loads(item.pop("issues_json"))
        return item


def export_csv(db_path: Path | None = None) -> str:
    rows = list_invoices(db_path=db_path)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "vendor", "invoice_no", "issue_date", "subtotal", "tax", "total", "currency", "status", "issues"]
    )
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["vendor"],
                r["invoice_no"],
                r["issue_date"],
                r["subtotal"],
                r["tax"],
                r["total"],
                r["currency"],
                r["status"],
                " | ".join(r["issues"]),
            ]
        )
    return buf.getvalue()
