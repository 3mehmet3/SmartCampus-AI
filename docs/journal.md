# Günlük

İnsanların ve agent'ların ortak durum defteri. Nasıl kullanılacağı [AGENTS.md](../AGENTS.md)'de yazıyor.

## Durum

Her çalışma oturumunun sonunda güncellenir.

- **Faz:** 1 sürüyor. V1–V12 onaylandı (Mehmet, 2026-12-09), V13 onaylandı (Harun, 2026-12-09). V14 onay bekliyor.
- **Son commit (main):** `6ac0f37 docs: journal entry for phase 1 kickoff and open v13`
- **Şu an çalışan:** Harun (Claude), dal `harun/phase1`. Bu oturumdaki bütün commit'ler bu dala gider; main'e birleştirme Harun'un onayıyla.

| İz | Sahip | Şu an üzerinde çalıştığı | Sıradaki |
|---|---|---|---|
| A (çekirdek, migration, ingest, okuma API'leri) | Harun (Claude, bu oturumda) | Faz 1 commit 4–8, dal `harun/phase1`. Commit 3 Mehmet'in yerel `claude/phase1-lane-a-b686dc` dalında (`70dcc38`), push edilmedi; bu oturumda dokunulmuyor | Commit 4, 5, 6, 8, 7 |
| B (simülatör, metrikler, LLM, dashboard) | Harun (Claude, bu oturumda) | Faz 1 commit 10, 13, 12, dal `harun/phase1`. Commit 9 Mehmet'in yerel `claude/phase1-lane-b-299121` dalında (`95e3cd7`), push edilmedi; bu oturumda dokunulmuyor | Commit 10, 13, 12 |

İzler kişiye bağlı değildir. Biri diğerinin işini alırsa tabloyu günceller.

## Onay bekleyen kararlar

Bu listedeki bir maddeye dayanan kod, madde onaylanmadan yazılmaz. Onaylanan madde "Onaylanan kararlar"a taşınır.

| # | Karar | Neden gerekti |
|---|---|---|
| V14 | Emin'e daha önce gönderilen ESP32 formatı (ayrı GET /commands, PWM, backend zaman damgası, 4 oda) requirements F3-03/F4 ile çelişiyor (desired_state ingest cevabında, PWM kapsam dışı, NTP, tek oda SINIF). Faz 4 öncesi Emin'e requirements'a uygun format iletilecek. Ayrıca Emin'den bilgi: fanlar 2 adet (AMFI, LAB); şu an yalnızca 1 INA219 çalışıyor; LED/fan güç değerleri henüz gelmedi, V6 değerleri kullanılıyor. | Emin'e giden format requirements'tan farklı; Faz 4 öncesi düzeltilmeli |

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
| V13 | Öneri (İz A): oda boşken R06 fanı sıcaklığa bakmadan kapatır. `temperature_c` `None` iken R06 yalnızca oda doluyken susar | Plan §2.2 "sıcaklık `None` ise R06 sessiz kalır" diyor, V2 "oda boşsa fanı R06 kapatır" diyor; ikisi boş oda + sıcaklık yok durumunda çelişiyor | Harun, 2026-12-09 |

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

### 2026-12-09 — Mehmet (Claude, Faz 1 orkestratör oturumu)
- **Yapılan:** `93561b4 docs: requirements, plan, journal and agent rules`, `21b7555 test: move db fixtures to integration conftest so unit tests run without postgres` (unit testler Docker kapalıyken geçti; tam takım PostgreSQL 16 ile 10/10), `a51edf3 feat: freeze shared core types and signatures`. İz A ve İz B ayrı Claude oturumlarında, kendi worktree'lerinde başlatıldı, sonra durduruldu: A dalında commit 3 (`70dcc38`), B dalında commit 9 (`95e3cd7`) var; ikisi de yerel, push edilmedi, main'e birleştirilmedi.
- **Karar:** V1–V12 onaylandı (Mehmet; V1 "sonradan değiştirilebilir" notuyla). Plandan sapmalar, hepsi Mehmet onaylı: (1) dokümanlar plan §6'daki commit 1'den önce ayrı bir `docs:` commit'iyle girdi, ayrı worktree'ler okuyabilsin diye; (2) DeviceSpec…Campus, RuleChange ve StaleChange dahil bütün tipler `smartcore/types.py`'de; §2.2 fonksiyonları kendi modüllerinde `NotImplementedError` gövdeli (`menu.py` ve `rule_changes.py` dahil); (3) commit 2'ye `tests/unit/test_types.py` eklendi, çünkü her `feat` commit'i test içerir.
- **Sıradaki:** V13 onayı. İz A: commit 4–8. İz B: commit 10, A main'e girince rebase ve 11–14. Sonra iki dal kullanıcı onayıyla main'e birleştirilir ve tam takım koşulur.
- **Engel:** V13 (İz A `engine.py`). Emin'den güç değerleri (V6). Buse'den manuel mod buton çizelgesi (F1-07).

### 2026-12-09 — Mehmet (Claude)
- **Yapılan:** Requirements metni `docs/requirements.md` olarak repoya eklendi. Uygulama planı `docs/implementation-plan.md` olarak yazıldı. Bu günlük ve `AGENTS.md` eklendi. Kod yazılmadı.
- **Karar:** Çekirdek `backend/smartcore/`, LLM kodu `backend/advisor/`, simülatör `backend/simulator/` altında olacak (plan §0). V1–V12 onay bekliyor.
- **Sıradaki:** V1–V12 onayı. Sonra İz A, Faz 1 commit 1–2'yi yapar; `types.py` dondurulunca İz B başlar.
- **Engel:** Emin'den güç değerleri (V6). Buse'den manuel mod buton çizelgesi (F1-07).
