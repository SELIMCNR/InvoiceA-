# InvoicePipe

![CI](https://github.com/SELIMCNR/InvoiceA-/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

PDF, metin veya JSON gövdelerinden gelen faturaları doğrulayan, inceleme kuyruğuna yönlendiren,
SQLite'a kaydeden ve CSV olarak dışa aktaran FastAPI servisi.

## Öne çıkan özellikler

- PDF ve düz metin dosyalarından fatura verisi çıkarma
- Pydantic tabanlı JSON istek doğrulama
- Ara toplam, KDV ve genel toplam tutar kontrolü
- `approved`, `needs_review` ve `dead_letter` durum akışı
- İnceleme sonucu onaylama veya reddetme
- Tekil fatura sorgulama, durum filtreleme ve CSV dışa aktarma
- Otomatik OpenAPI/Swagger dokümantasyonu
- Alan bazlı çıkarım güven skorları ve kaynak bilgisi
- Windows ve Linux üzerinde Python 3.11/3.12 CI matrisi

## Mimari

```mermaid
flowchart LR
    Client[API Client] --> API[FastAPI]
    API --> Parser[PDF / Metin Ayrıştırıcı]
    Parser --> Validator[Fatura Doğrulama]
    Validator --> DB[(SQLite)]
    API --> DB
```

## API'yi çalıştırma

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Servis çalıştıktan sonra:

- Swagger UI: `http://127.0.0.1:8000/docs`
- Sağlık kontrolü: `http://127.0.0.1:8000/health`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Docker

```powershell
docker build -t invoicepipe .
docker run --rm -p 8000:8000 invoicepipe
```

## Örnek istek

```powershell
$body = @{
    vendor = "Cinar Tedarik"
    invoice_no = "INV-2026-001"
    issue_date = "2026-12-28"
    subtotal = 1000
    tax = 200
    total = 1200
    currency = "TRY"
} | ConvertTo-Json

Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/invoices/ingest" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

## API uç noktaları

| Metot | Uç nokta | Açıklama |
|---|---|---|
| `GET` | `/health` | Servis sağlık kontrolü |
| `POST` | `/invoices/ingest` | JSON gövdesiyle fatura gönderme |
| `POST` | `/invoices/upload` | PDF veya metin dosyası yükleme |
| `GET` | `/invoices` | Faturaları listeleme; isteğe bağlı durum filtresi |
| `GET` | `/invoices/{id}` | Tek faturayı sorgulama |
| `POST` | `/invoices/{id}/review` | Faturayı onaylama veya reddetme |
| `GET` | `/invoices/export/csv` | Tüm faturaları CSV olarak indirme |

## Test

```powershell
.venv\Scripts\python.exe -m pytest -v
```

## Proje yapısı

```text
app/
  main.py       # FastAPI uç noktaları
  models.py     # Pydantic veri modelleri
  pipeline.py   # Ayrıştırma ve doğrulama akışı
  db.py         # SQLite işlemleri
tests/
  test_invoicepipe.py
.github/workflows/ci.yml
```
