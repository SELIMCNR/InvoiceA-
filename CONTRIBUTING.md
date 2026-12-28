# Katkı Rehberi

## Geliştirme

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -v
```

## Değişiklik hazırlama

1. Yeni bir branch oluşturun.
2. Küçük ve odaklı değişiklikler yapın.
3. Değişikliği kapsayan test ekleyin.
4. Yerel testleri çalıştırın.
5. Açık ve anlaşılır bir Pull Request açın.

## Kod beklentileri

- Pydantic modellerini API girişlerini doğrulamak için kullanın.
- Veritabanı işlemlerini `app/db.py` içinde tutun.
- İş akışı mantığını `app/pipeline.py` içinde tutun.
- Yeni davranışlar için odaklı pytest testleri ekleyin.
