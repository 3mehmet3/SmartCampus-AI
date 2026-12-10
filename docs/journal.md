# Günlük

İnsanların ve agent'ların ortak durum defteri. Nasıl kullanılacağı [AGENTS.md](../AGENTS.md)'de yazıyor.

## Durum

Her çalışma oturumunun sonunda güncellenir.

- **Faz:** 1 bitti (dört kabul kriteri işaretlendi), 2'nin commit'leri bitti (gerçek LLM ile `story` koşusu yapılmadı). V1–V12 onaylandı (Mehmet, 2026-12-09), V13, V15 ve V16 onaylandı (Harun, 2026-12-09). V14 onay bekliyor.
- **Son commit (main):** `4be6773 feat: single page dashboard`. Ayrı dal kullanılmıyor; Mehmet ve Harun sırayla doğrudan main'de çalışıyor.
- **Faz 1 durumu:** commit 1–14 main'de. Faz 1 bitti.
- **Faz 2 durumu:** commit 1–11 ve V16 düzeltmesi main'de. `python -m simulator story` ve `revert <id>` çalışıyor; anahtarsız koşu "Öneri üretilemedi (disabled)" ile biter.

| İz | Sahip | Şu an üzerinde çalıştığı | Sıradaki |
|---|---|---|---|
| A (çekirdek, migration, ingest, okuma API'leri) | Harun | Boşta. Faz 2 commit 8–10 main'de | Faz 3 commit 1–6 Mehmet'te |
| B (simülatör, metrikler, LLM, dashboard) | Harun | Boşta. Faz 3 commit 8 ve 9 main'de (§2.5 şekillerine karşı) | Faz 3 commit 7 (`services/advisor.py`, `api/v1/advisor.py`, `main.py`'ye advisor router satırı) Mehmet'in 1–6'sı main'e girince |
| Faz 3 commit 1–6 (İz A'nın Faz 3 kısmı) | Mehmet | Boşta (Faz 1 oturum 3 bitti) | Faz 3 commit 1–6 (migration, seed, ayarlar, DB'den snapshot ve karar kaydı, ingest, okuma API'leri); onaylandı |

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
| V13 | Oda boşken R06 fanı sıcaklığa bakmadan kapatır. `temperature_c` `None` iken R06 yalnızca oda doluyken susar | Plan §2.2 "sıcaklık `None` ise R06 sessiz kalır" diyor, V2 "oda boşsa fanı R06 kapatır" diyor; ikisi boş oda + sıcaklık yok durumunda çelişiyor | Harun, 2026-12-09 |
| V15 | R07, hiç hareket kaydedilmemişse (`last_motion_at` `None`) `after_hours_timeout_min` süresini dolmuş sayar ve ders dışında cihazları kapatır | V4 "son hareketten geçince" diyor; hiç hareket olmayan durumu söylemiyor | Harun, 2026-12-09 |
| V16 | Öneri rationale ve expected_effect metnindeki sayılar yalnızca metrik değerleri (rooms ve total), kuralların mevcut parametre değerleri ve proposed_value ile karşılaştırılır. Menü sınırları, tarih/saat, seed ve step_s bu kümeye girmez. Kanıt kontrolü değişmez. | Bağlamın tamamı kullanılınca menü sınırları (30, 600 gibi) her metinde "bağlamda var" sayılıyordu; "%30 tasarruf" reddedilmiyordu | Harun, 2026-12-09 |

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

### 2026-12-10 — Harun (Claude, Faz 3 commit 8–9)
- **Yapılan:** `2a22347 feat: simulator http mode`, `4be6773 feat: single page dashboard`. `ruff check` temiz, unit testler 96/96. Commit 7, Mehmet'in 1–6'sına (model, migration, ayarlar, DB servisleri) bağlı olduğu için atlandı; 8 ve 9, Harun'un onayıyla plan §4'teki gibi §2.5 şekillerine karşı önce yazıldı. `python -m simulator http [--url] [--scenario] [--seed] [--speed]`: her adımda tüm odaların sensörleri tek pakette §6.3 gövdesiyle gider (PIR 1/0, lux, sıcaklık, mode 1 = akıllı; `measured_at` UTC, `Z`), anahtar `INGEST_API_KEY` ortam değişkeninden; cevaptaki `desired_state` uygulanır. `app/static/index.html`: 4 alanlı plan, son 20 karar ve "Neden?", "Öneri iste", Onayla/Reddet kartları, uygulanan değişiklikler için Geri al, karşılaştırma tablosu; 3 sn'de bir yenilenir. Sahte bir API'ye karşı tarayıcıda denendi.
- **Karar:** Yeni V kararı yok. Mehmet için notlar: (1) dashboard `/` altında `app/static`'ten servis edilmeli (commit 6'daki static mount); (2) simülatör `INGEST_API_KEY` ortam değişkenini okuyor, ayarlardaki `ingest_api_key` ile aynı isim olmalı, `.env.example`'a eklenmesi commit 3'te; (3) dashboard `GET /rule-changes?status=all` ve her karar satırında `id` bekliyor (§2.5). Plandan sapmalar: dashboard'a plan dışı "Geri al" butonu (F2-07'deki revert için) ve `test_http.py`, `test_dashboard.py` (plan §5'te bu iki commit için test yok).
- **Sıradaki:** Faz 3 commit 7, Mehmet'in 1–6'sı main'e girince. Ardından uçtan uca deneme: `docker compose up`, `python -m simulator http`, dashboard.
- **Engel:** Faz 3 commit 1–6 (Mehmet), Emin'den güç değerleri (V6), Buse'den buton çizelgesi (F1-07), V14.

### 2026-12-10 — Harun (Claude, Faz 2 commit 8–10)
- **Yapılan:** `c4d09f8 docs: journal, harun on phase 2 commit 8 locally`, `3387cd1 feat: suggestion context from metrics and params`, `d61f15c feat: before/after comparison table`, `555d1df feat: story command with approve prompt and revert`. `ruff check` temiz, unit testler 91/91. `simulator/context.py`: `suggestion_context(metrics, rules)` ve `decision_record(decision, evaluated_at, decision_id)`. `simulator/story.py`: `before_after` (manuel, akıllı önce, akıllı sonra; `compare`), `comparison_table`, `story` (e/h onayı), `revert_change`; durum `runs/rules.json` ve `runs/rule_changes.json`'da. `__main__.py`'ye `story` ve `revert <id>` eklendi; manuel çizelge yükleme `manual_chart`'a taşındı (Mehmet'in uyarısı aynen kaldı). Anahtarsız demo koşusu: tablo (manuel 54,45 Wh, akıllı 18,11 Wh, %66,7) ve "Öneri üretilemedi (disabled)".
- **Karar:** Yeni V kararı yok. Faz 3 bölüşümü onaylandı (Harun): Mehmet commit 1–6, Harun 7–9. Plandan sapmalar: `test_story.py`'de plan dışı testler (`test_before_after_table_has_three_columns_and_savings`, `test_same_seed_same_table`, `test_story_rejected_suggestion_keeps_params`, `test_cli_revert_unknown_change`) ve `test_context.py`'de `test_decision_record_from_offline_decision`. Testteki öneri `lecture_vacancy_timeout_min`'i değiştirir: ders dışında R07 (5 dk) R01'in boşluk süresinden önce tetiklendiği için `vacancy_timeout_min` değişikliği sayıları oynatmıyor. `tests/fakes.py`'deki `record_from` artık `decision_record`'un aynısı; birleştirilmedi.
- **Sıradaki:** Faz 3 commit 7, Mehmet'in commit 1–6'sı main'e girince. Commit 8 ve 9'un önceden yazılması Harun'un kararını bekliyor.
- **Engel:** Faz 3 commit 1–6 (Mehmet), Emin'den güç değerleri (V6), Buse'den buton çizelgesi (F1-07), V14.

### 2026-12-10 — Mehmet (Claude, Faz 1 oturum 3)
- **Yapılan:** `64fb907 feat: simulator cli with smart and manual modes`. `python -m simulator run --mode smart|manual [--scenario] [--seed] [--out] [--chart]`; varsayılanlar `simulator/scenarios/demo.json`, seed 42, `runs/<senaryo>-<mode>-<seed>`, senaryonun yanındaki `<ad>.manual.json`. Alt komutlar argparse subparser'ıyla; giriş noktası `main(argv) -> int`, Harun `story` ve `revert`'i yanına ekleyebilir. Çizelge yer tutucuysa stderr'e uyarı yazılır. `ruff check` temiz, unit testler 83/83. Demo, CLI ile seed 42, iki kez koşuldu; `metrics.json`, `decisions.jsonl` ve `ground_truth.csv` iki koşuda bayt bayt aynı: akıllı 18,11 Wh, hatalı kapatma 1 (AMFI-LED-1, R01, 10:14:50), boşken açık 40,7 dk, 22 açma-kapama; manuel 54,45 Wh, hatalı kapatma 0, boşken açık 757,0 dk, 11 açma-kapama; tasarruf %66,7 (`compare`). Manuel koşu "demo.manual.json is a placeholder chart" uyarısı verdi; manuel sayılar ve tasarruf yer tutucu çizelgeye göre. Faz 1 kabul kriterleri işaretlendi: (1) `test_smart_and_manual_write_metrics_json` ve demo koşusu, (2) `test_same_seed_same_metrics`, `test_cli_same_args_same_metrics_json` ve demo çıktılarının karşılaştırılması, (3) plan §5'teki 14 çekirdek testi (`test_occupancy.py`, `test_engine.py`), (4) `test_demo_scenario_produces_false_off` ve demo koşusu (AMFI 1). Not: `ruff format --check .` bu oturumdan önce de `advisor/client.py` ve ilk alembic migration'ında başarısızdı; kapsam dışı olduğu için dokunulmadı.
- **Karar:** Yeni V kararı yok. CLI ayrıntıları commit mesajında. Mehmet Faz 3 commit 1–6'yı (İz A'nın Faz 3 dosyaları) alıyor; Harun Faz 2 commit 8–10 ve Faz 3 İz B (commit 7–9) ile devam ediyor. Bölüşüm Harun'un onayını bekliyor.
- **Sıradaki:** Harun: Faz 2 commit 8–10. Mehmet: Harun onaylarsa Faz 3 commit 1–6.
- **Engel:** Emin'den güç değerleri (V6), Buse'den buton çizelgesi (F1-07; manuel sonuçlar yer tutucuya göre), V14.

### 2026-12-10 — Mehmet (Claude, Faz 1 oturum 2)
- **Yapılan:** `e8d103b feat: offline simulator with ground truth`. `simulator.offline.run(scenario, mode, seed, out=None, *, campus, rules, chart)` → `RunResult(report, steps, decisions)`; `out` verilirse `metrics.json`, `ground_truth.csv`, `decisions.jsonl` yazılır. `ruff check` temiz, unit testler 79/79. Demo, seed 42 (manuel çizelge yer tutucu): akıllı 18,11 Wh, hatalı kapatma 1 (AMFI 10:14:50), boşken açık 40,7 dk; manuel 54,45 Wh, hatalı kapatma 0, boşken açık 757,0 dk; tasarruf %66,7.
- **Karar:** Yeni V kararı yok. Ayrıntılar commit mesajında: oda modeline giden `light_on` bir önceki adımın durumudur (iki modda da); manuel mod çizelge ister, doluluk ve motor çalışmaz ama sensör çekimleri aynı kalır; bastırılmış karar, aynı cihazda bir önceki adımda aynı (aksiyon, suppressed_by) bastırılmışsa kaydedilmez. Plandaki `test_smart_and_manual_write_metrics_json` CLI bayraklarıyla ilgili olduğu için commit 14'e bırakıldı.
- **Sıradaki:** Oturum 3: Faz 1 commit 14 (`simulator/__main__.py`), demo koşusu, Faz 1 kapanışı. Harun Faz 2 commit 8'e başlayabilir.
- **Engel:** Emin'den güç değerleri (V6), Buse'den buton çizelgesi (F1-07; manuel sonuçlar yer tutucuya göre), V14.

### 2026-12-10 — Mehmet (Claude, Faz 1 oturum 1)
- **Yapılan:** `592e7f9 chore: ignore simulation runs`, `e0fda50 feat: metrics and savings from step records`. `ruff check` temiz, unit testler 72/72. Yerel dallardaki eski `70dcc38` ve `95e3cd7` bu clone'da yoktu; ikisi main üzerinde baştan yazıldı, eskileri kullanılmayacak.
- **Karar:** Yeni V kararı yok. Metrik ayrıntıları (V5'in uygulanışı, commit mesajında): her odanın ilk adımı başlangıç kabul edilir ve açma-kapama saymaz; ground truth'u eksik adımı olan odada ve toplamda `false_off_count` `null` olur; toplamlar yuvarlamadan önce toplanır; tasarruf % raporlardaki yuvarlanmış toplam Wh'den hesaplanır, manuel Wh 0 ise `null` olur. Faz 1 kalanı üç oturuma bölündü: (1) commit 3 ve 9, (2) commit 11, (3) commit 14 ve kapanış.
- **Sıradaki:** Oturum 2: Faz 1 commit 11 (`simulator/offline.py`).
- **Engel:** Emin'den güç değerleri (V6), Buse'den buton çizelgesi (F1-07), V14.

### 2026-12-09 — Harun (Claude, Faz 2)
- **Yapılan:** Dal `harun/phase2`. `ea8f2cf docs: journal, harun on phase 2 and drop proposal prefix from v13`, `2ce9076 feat: parameter menu with dependent bounds`, `39df4a7 feat: rule change approve, reject and revert`, `ec751ff build: httpx as runtime dependency, tzdata, package discovery`, `077ef29 feat: openrouter client with fallback, timeout, cache and budget`, `982d0db feat: suggestion and explanation validators with number grounding`, `26646bb feat: turkish template explanations`, `8a90391 feat: explanation and suggestion services`, `9501a3d docs: llm variables in env example`, `2798258 feat: ground suggestion text in metrics and params only`. Her commit'te `ruff check` temiz, unit testler geçti (son durumda 64/64); testler ağa ve gerçek LLM'e gitmez. main'e birleştirilmedi.
- **Karar:** V16 onaylandı (Harun). V13'ün başındaki "Öneri (İz A):" öneki kaldırıldı. Plandan sapmalar, hepsi Harun onaylı: (1) Faz 2 commit 8, 9, 10 simülatöre bağlı olduğu için yapılmadı; sıra 1–7, 11. (2) Commit 3'ün başlığı plandaki gibi kaldı ama `tzdata` Faz 1'de (`4ed4482`) eklenmişti; bu commit yalnızca httpx'i taşıdı ve package discovery ekledi. (3) `OpenRouterClient` imzası plandaki gibi; transport parametresi olmadığından testler `httpx.AsyncClient`'ı `MockTransport` ile monkeypatch'ler. (4) `LLMClient` Protocol'ünde model alanı yok; `LLMCallRecord.requested_model` istemcinin `model` özniteliğinden okunur. (5) Plan §5'te commit 6 için test adı yok; `tests/unit/test_templates.py` eklendi. Commit 7'ye plan dışı `test_suggestions_split_accepted_and_rejected` eklendi. (6) `tests/fakes.py`, `ScriptedLLM`'in yanında örnek öneri bağlamını (`sample_context`) ve `record_from` yardımcısını tutar. (7) Kanıt kontrolü, atıf yapılan metriğin değeriyle birebir eşleşme ister (yalnızca bağlamda bulunmak yetmez). (8) V16: öneri metnindeki sayılar yalnızca metrik değerleri, mevcut parametreler ve proposed_value ile karşılaştırılır; daha önce menü sınırları (30, 600) her metinde geçiyordu.
- **Sıradaki:** `harun/phase2`'nin main'e birleştirilmesi (Harun'un onayıyla). Mehmet Faz 1 commit 3, 9, 11, 14'ü bitirince Faz 2 commit 8–10 (bağlam, önce/sonra tablosu, story komutu).
- **Engel:** Faz 2 commit 8–10, Faz 1 simülatörü (commit 9, 11, 14) için Mehmet'i bekliyor. Kalan zayıflık: öneri metnindeki bir sayı tesadüfen bir parametre değerine eşitse (örneğin 10) yine geçer. Emin'den güç değerleri (V6), Buse'den buton çizelgesi (F1-07), V14.

### 2026-12-09 — Harun (Claude)
- **Yapılan:** `497e405 docs: journal, harun on phase 1, approve v13 and open v14`, `4ed4482 build: tzdata for zoneinfo on windows`, `4652218 feat: model config for four rooms and loader`, `ae636a1 feat: per-room rule parameters`, `d946a46 feat: occupancy state machine`, `deffe5a test: core imports no db or http modules`, `4319c84 feat: rule engine with R01 R05 R06 R07`, `7e257c4 feat: scenario format and seeded room model`, `320b613 feat: demo scenario with corridor, still students and sunny lab`, `af7a724 feat: manual mode button chart playback`. Her commit'te `ruff check` temiz, unit testler geçti (son durumda 38/38). `harun/phase1` Harun'un onayıyla main'e fast-forward ile birleştirildi.
- **Karar:** V13 ve V15 onaylandı (Harun). V14 kaydedildi, ona dayanan kod yazılmadı. Plandan sapmalar, hepsi Harun onaylı: (1) Commit sırası 4, 5, 6, 8, 7, 10, 13, 12. Commit 3 ve 9 Mehmet'in yerel dallarında kaldığı için atlandı, 11 ve 14 yapılmadı. (2) `ZoneInfo("Europe/Istanbul")` Windows'ta sistem tz verisi olmadan çalışmadığı için `tzdata`, commit 4'ten önce ayrı bir `build:` commit'iyle eklendi. Faz 2 commit 3'te geriye yalnızca httpx ve package discovery kalıyor. (3) Plan §5'te commit 10, 12 ve 13 için test adı olmadığından `tests/unit/test_scenario.py` ve `tests/unit/test_manual.py` eklendi. (4) Senaryo biçimine `lamp_lux` alanı eklendi (varsayılan 150): ışık açıkken ölçülen lux'e eklenen sabit katkı. R05 aralığı 200 lux olduğundan katkı bunun altında tutuldu, yoksa lamba R05'i salındırır (plan §3, İz B'nin senaryo biçimini genişletmesine izin veriyor). (5) `demo.manual.json` yer tutucudur ve `"placeholder": true` ile işaretlidir (plan risk 1).
- **Sıradaki:** Mehmet: commit 3 ve 9'u main üzerine rebase edip push etmek, sonra commit 11 (`test_demo_scenario_produces_false_off` ile demo senaryosunun gerçekten hatalı kapatma ürettiğini doğrulamak) ve commit 14. Ardından Faz 2.
- **Engel:** Emin'den güç değerleri (V6 değerleri kullanılıyor). Buse'den manuel mod buton çizelgesi (F1-07). V14: Faz 4 öncesi Emin'e requirements'a uygun ESP32 formatı iletilmeli.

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
