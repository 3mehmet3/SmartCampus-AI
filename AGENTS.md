# Agent kuralları

Bu repoda iki kişi (Mehmet ve Harun) ve onların agent'ları aynı anda çalışıyor. Bu kurallar herkes için geçerli.

## Başlamadan önce

1. `git pull` yap.
2. [docs/journal.md](docs/journal.md)'yi oku: Durum tablosu kimin hangi izde olduğunu ve neyin üzerinde çalıştığını söyler; Kayıtlar son oturumda ne olduğunu söyler.
3. Kaynaklar ve öncelikleri:
   - [docs/requirements.md](docs/requirements.md): ne yapılacak. Tek doğruluk kaynağı.
   - [docs/implementation-plan.md](docs/implementation-plan.md): nasıl, hangi dosyada, hangi sırayla.
   - [docs/architecture.md](docs/architecture.md): arka plan. Requirements ile çelişirse requirements kazanır; "Kapsam dışı" listesindekiler yapılmaz.
4. Günlükteki "Onay bekleyen kararlar" listesindeki bir maddeye dayanan kodu, madde onaylanmadan yazma.

## Çalışırken

- Yalnızca kendi izinin dosyalarına dokun (plan §3). İki izin ortak dosyaları ve sırası plan §4'te. Başka izin dosyasına dokunman gerekiyorsa önce günlüğe yaz ve o kişiye sor.
- `backend/smartcore/types.py` dondurulmuştur. Değişiklik iki kişinin onayıyla, tek başına bir commit olarak yapılır.
- `smartcore`, `advisor` ve `simulator` paketleri `app`, `sqlalchemy` ya da `fastapi` import etmez (plan §0).
- Commit'ler plan §6'daki sırayı izler. Başlık: `feat:`, `test:`, `docs:`, `build:` ya da `chore:`, kapsam yok, İngilizce, küçük harf. Her `feat` commit'i kendi testini içerir.
- Her commit'te `ruff check` sıfır uyarı verir ve `python -m pytest tests/unit` veritabanı olmadan geçer (`backend/` içinden).
- Testler gerçek LLM'e gitmez; mock kullanılır.
- `.env` commit edilmez.

## Yorum bütçesi

- Docstring ve yorum en azda tutulur. Fonksiyonun ne yaptığı isminden anlaşılmıyorsa tek satır yazılır.
- Ölçümler, gerekçeler ve tarihçe commit mesajına gider, koda değil.
- Emek düzeltmeye ve onun testine harcanır.

## Bitirirken (her oturumun sonunda)

1. `docs/journal.md` → Kayıtlar'ın en üstüne, dosyadaki biçimde bir kayıt ekle. Eski kayıtları değiştirme.
2. Durum tablosunu güncelle: faz, son commit, kimin neyin üzerinde olduğu, sıradaki iş.
3. Onaylanan bir karar varsa onu "Onay bekleyen"den "Onaylanan"a taşı ve kimin onayladığını yaz.
4. Günlük değişikliği, oturumun son commit'ine girer.
