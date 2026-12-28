# InvoicePipe

FastAPI ile PDF, metin veya JSON gövdesinden fatura işleyen, tutarları doğrulayan,
onay kuyruğunda yöneten ve SQLite'a kaydeden küçük bir proje.

## Kurulum

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload
```

API dokümantasyonu: `http://127.0.0.1:8000/docs`

## Test

```powershell
.venv\Scripts\python.exe -m pytest -v
```
