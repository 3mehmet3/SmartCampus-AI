# Günlük

İnsanların ve agent'ların ortak durum defteri. Nasıl kullanılacağı [AGENTS.md](../AGENTS.md)'de yazıyor.

## Durum

Her çalışma oturumunun sonunda güncellenir.

- **Faz:** 1 sürüyor. V1–V12 onaylandı (Mehmet, 2026-12-09).
- **Son commit:** docs commit'i (bu günlüğü ilk kez repoya koyan commit)

| İz | Sahip | Şu an üzerinde çalıştığı | Sıradaki |
|---|---|---|---|
| A (çekirdek, migration, ingest, okuma API'leri) | Mehmet (Claude orkestratör oturumu) | Faz 1 commit 1–2 (ana dalda) | Faz 1 commit 3–8 (ayrı oturum, kendi worktree'si) |
| B (simülatör, metrikler, LLM, dashboard) | Mehmet (Claude orkestratör oturumu, Faz 1 için) | — | `types.py` dondurulunca Faz 1 commit 9–14 (ayrı oturum, kendi worktree'si) |

İzler kişiye bağlı değildir. Biri diğerinin işini alırsa tabloyu günceller.

## Onay bekleyen kararlar

Bu listedeki bir maddeye dayanan kod, madde onaylanmadan yazılmaz. Onaylanan madde "Onaylanan kararlar"a taşınır.

Şu an yok.

## Onaylanan kararlar

| # | Karar | Neden gerekti | Onaylayan |
|---|---|---|---|
| V1 | `by_room` değeri bir parametre sözlüğüdür: `{"KORIDOR": {"vacancy_timeout_min": 3}}` | Requirements'taki `{"KORIDOR": 3}` örneği yalnızca tek parametreli kurala uyuyor; R05 ve R06'nın birden çok parametresi var | Mehmet, 2026-12-09 (sonradan değiştirilebilir) |
| V2 | Oda boşsa fanı R06 kapatır; R01 yalnızca ışığı kapatır | Yoksa ders bitene kadar boş odada fan çalışır | Mehmet, 2026-12-09 |
| V3 | Minimum açma-kapama aralığı R06 parametresidir ve yalnızca fana uygulanır. `devices.min_toggle_interval_s` kolonunu motor okumaz | Menü bu ayarı R06'ya bağlıyor, şema ise cihaza | Mehmet, 2026-12-09 |
| V4 | Ders dışında, son hareketten `after_hours_timeout_min` geçince R07 her şeyi kapatır; doluluk `unknown` olsa bile. Ders sırasında `unknown` mevcut durumu korur | Requirements `unknown` durumunda ne yapılacağını söylemiyor | Mehmet, 2026-12-09 |
| V5 | Hatalı kapatma: içeride en az bir kişi varken bir cihazın kapanması (akıllı ve manuel modda aynı). "Boşken açık dakika" cihaz-dakikadır. Tasarruf % = (manuel Wh − akıllı Wh) / manuel Wh × 100 | Manuel modda "karar" yok; iki modu aynı ölçüyle saymak gerekiyor | Mehmet, 2026-12-09 |
| V6 | Emin değer verene kadar: LED 2,35 W, fan 1,8 W. Oda 10 dk hareketsiz kalınca boş sayılır (ders sırasında 15 dk, koridorda 3 dk), Tstale 120 sn. R05: 300 lux altında aç, 500 üstünde kapat. R06: 26 °C üstünde aç, 23 °C altında kapat, en az 60 sn arayla. R07: 5 dk | Açık soru: güç değerleri, Tvac, Tstale | Mehmet, 2026-12-09 |
| V7 | Ders programı maket config'inde (`smartcore/campus.json`) durur; seed onu `schedules` tablosuna kopyalar | Ders programı API'si kapsam dışı | Mehmet, 2026-12-09 |
| V8 | Kural kodları DB'de de kısadır: `R01`, `R05`, `R06`, `R07`. Öneride `room_code: null` varsayılan değeri değiştirir | Menü ve öneri JSON'u kısa kod kullanıyor | Mehmet, 2026-12-09 |
| V9 | Öneri metnindeki her sayı bağlamda bulunmalıdır; tek istisna önerilen yeni değerdir | Yeni değer doğal olarak bağlamda yok | Mehmet, 2026-12-09 |
| V10 | Doğrulanan öneri önce bekleyen bir `rule_changes` satırı olur; onay `approved_at`'i doldurur. Tabloya `suggestion`, `created_at` ve `rejected_at` eklenir. Yalnızca son değişiklik geri alınabilir | `/rule-changes/{id}/approve`, onaydan önce var olan bir id istiyor | Mehmet, 2026-12-09 |
| V11 | Dashboard'daki karşılaştırma tablosu ve AI öneri bağlamı, backend içinde çevrimdışı koşulan simülasyondan gelir ve "simülasyon" diye etiketlenir. Canlı metriklerde hatalı kapatma `null` olur. LLM cache'i ve günlük bütçe bellekte tutulur | Canlı veride kaç kişi olduğunu (ground truth) bilmiyoruz | Mehmet, 2026-12-09 |
| V12 | Backend, paketteki en yeni `measured_at`'i "şimdi" sayar (simülatör HTTP modunda hızlandırılmış koşabilir). Faz 4 odası SINIF'tır. ESP32 kodu bu repoda `firmware/room_node/` altında durur | Hızlandırılmış demo; INA219 → tek cihaz eşlemesi | Mehmet, 2026-12-09 |

## Kayıtlar

En yeni kayıt en üstte. Her oturum bir kayıt ekler; eski kayıtlar değiştirilmez.

Biçim:

```markdown
### YYYY-MM-DD — <kişi> (<agent varsa adı>)
- **Yapılan:** commit'ler (kısa hash + başlık) ya da commit'lenmemiş değişiklikler
- **Karar:** alınan ya da onaylanan kararlar (V-numarasıyla)
- **Sıradaki:** bir sonraki adım
- **Engel:** birini ya da bir şeyi bekleyen işler
```

### 2026-12-09 — Mehmet (Claude)
- **Yapılan:** Requirements metni `docs/requirements.md` olarak repoya eklendi. Uygulama planı `docs/implementation-plan.md` olarak yazıldı. Bu günlük ve `AGENTS.md` eklendi. Kod yazılmadı.
- **Karar:** Çekirdek `backend/smartcore/`, LLM kodu `backend/advisor/`, simülatör `backend/simulator/` altında olacak (plan §0). V1–V12 onay bekliyor.
- **Sıradaki:** V1–V12 onayı. Sonra İz A, Faz 1 commit 1–2'yi yapar; `types.py` dondurulunca İz B başlar.
- **Engel:** Emin'den güç değerleri (V6). Buse'den manuel mod buton çizelgesi (F1-07).
