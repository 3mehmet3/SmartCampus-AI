# SmartCampus AI — Yazılım Gereksinimleri (16 Aralık)

9 Ara 2026 · @mehmet

## Amaç ve kapsam

Yazılım, 16 Aralık sunumunda tek bir uçtan uca hikâye gösterecek: kural motoru maketi yönetir, AI kural ayarı önerir, insan onaylar, tasarruf ölçülür. İş dört faza bölündü ve her faz kendi başına sunulabilir bir sonuç bırakır. Hangi fazda durulursa durulsun, gösterilecek bir şey vardır.

Varsayımlar:

- Sunum 16 Aralık 2026. Final mi ara sunum mu olduğu teyit bekliyor.
- Yazılım ekibi iki kişi: Mehmet Karakaş ve Harun Başkan.
- Donanım verisi hafta sonuna kadar garanti değil. Bu yüzden Faz 1–2 donanıma ve veritabanına bağlı değil.
- 18 Kasım itibarıyla şunlar hazır: 12 tablolu PostgreSQL şeması, Alembic migration, idempotent seed, 10 otomatik test ve /api/v1/health. Bunlar Faz 3'te kullanılır.

| Faz | Tarih | Mehmet | Harun | Burada durulursa gösterilen |
|---|---|---|---|---|
| 1. Saf çekirdek ve çevrimdışı simülasyon | 9–10 Aralık | Doluluk, kural motoru | Simülatör, metrikler | Akıllı ve manuel karşılaştırma (simülasyon) |
| 2. AI döngüsü | 11–12 Aralık | Öneri menüsü, önce/sonra düzeneği | OpenRouter, doğrulayıcı, açıklama, öneri | Öneri, onay ve ölçülen etki (komut satırı) |
| 3. Backend'e bağlama | 13–14 Aralık | Migration, ingest, API'ler | Dashboard, simülatörün HTTP modu | Aynı hikâye canlı web arayüzünde |
| 4. Gerçek oda (opsiyonel) | 14–15 Aralık | ESP32 HTTP kısmı (Emin ile) | — | Bir maket odasında gerçek veri |

15 Aralık prova ve demo videosu yedeği için ayrılmıştır.

## Temel ilkeler

Cihazı her zaman kural motoru açıp kapatır. AI yalnızca açıklar ve kural ayarı önerir, değişikliği insan onaylar.

1. **Deterministik karar:** Her cihaz kararı kural motorundan çıkar ve girdileriyle birlikte kaydedilir. LLM hiçbir cihaza komut göndermez.
2. **İnsan onaylı AI:** AI yalnızca izinli kural parametrelerini, izinli aralıklarda değiştirmeyi önerebilir. Öneri onaylanmadan hiçbir şey değişmez ve her değişiklik geri alınabilir.
3. **Saf çekirdek:** Doluluk ve kural motoru veritabanına, HTTP'ye ve saate dokunmaz. Zaman dışarıdan parametre olarak verilir. Simülatör ve backend aynı çekirdeği import eder, Faz 3'te çekirdek yeniden yazılmaz.
4. **LLM'siz çalışma:** API anahtarı yoksa ya da LLM cevap vermezse sistem çalışmaya devam eder. Açıklama sabit Türkçe şablonla gelir, öneri "üretilemedi" olarak döner.
5. **Uydurma sayıya izin yok:** LLM cevabındaki her sayı, kendisine verilen bağlamda birebir bulunmalıdır. Aksi halde cevap reddedilir.
6. **Ölçülen ve tahmini enerji ayrı:** INA219'dan gelen değer measured, anma gücü × açık kalma süresi estimated olarak etiketlenir. İkisi hiçbir tabloda karıştırılmaz.

## Faz 1: Saf çekirdek ve çevrimdışı simülasyon (9–10 Aralık)

Faz 1 bitince, akıllı ve manuel mod aynı senaryoda koşulup karşılaştırılabilir: tasarruf yüzdesi ve hatalı kapatma sayısı, veritabanı ve donanım olmadan.

| ID | Gereksinim | Sorumlu |
|---|---|---|
| F1-01 | Maket konfigürasyonu: 4 alan (AMFI, SINIF, LAB, KORIDOR), her alanda 1 LED, amfi ve labda 1'er fan, her alanda PIR, ışık ve sıcaklık sensörü. Tek bir config dosyasında tutulur, Faz 3'teki seed de bu dosyayı okur. Anma güçleri Emin'den alınır (raporda toplam LED 9,4 W, toplam fan 3,6 W). | Mehmet |
| F1-02 | Doluluk durum makinesi: occupied, vacant, unknown. Tek hareket olayı odayı occupied yapar. Tvac süresince hareket yoksa oda vacant olur, Tvac ders sırasında daha uzundur. Tstale süresince veri gelmezse durum unknown olur. Fonksiyon saftır: önceki durum, olaylar, zaman ve parametreler girer, yeni durum çıkar. | Mehmet |
| F1-03 | Kural motoru: R01 (boşsa ışığı kapat), R05 (lux histerezisi ile ışık), R06 (sıcaklık histerezisi ile fan), R07 (ders dışında hepsini kapat). Kuralların önceliği vardır. Manuel override, minimum açma-kapama aralığı ve mod anahtarı dikkate alınır; mod manuel ise karar üretilmez. Girdi oda snapshot'ı, çıktı karar listesidir: cihaz, aksiyon, kural kodu, girdiler, o anki parametreler. | Mehmet |
| F1-04 | Oda bazlı parametreler: Kural parametreleri varsayılan değer ve oda bazlı değer taşır, örneğin `{"vacancy_timeout_min": 10, "by_room": {"KORIDOR": 3}}`. Kural motoru önce odanın değerine bakar. | Mehmet |
| F1-05 | Simülatör: Sabit zaman adımı (örneğin 10 sn) ve hızlandırılmış zaman. Senaryo dosyası şunları tanımlar: kişi giriş-çıkışları, hareketsiz oturma süreleri, gün ışığı profili, sıcaklık profili. Rastgelelik seed'lidir; aynı seed aynı sonucu verir. | Harun |
| F1-06 | Ground truth: Simülatör her adımda her odada gerçekte kaç kişi olduğunu bir dosyaya yazar. Hatalı kapatma bu dosyadan sayılır. | Harun |
| F1-07 | Manuel mod: Buse'nin hazırlayacağı buton çizelgesi aynı senaryo üzerinde oynatılır. | Harun |
| F1-08 | Metrikler (oda başına ve toplam): Wh (estimated), boşken açık kalınan dakika, hatalı kapatma sayısı, açma-kapama sayısı. Tasarruf, raporun 3.3 formülüyle hesaplanır. Hatalı kapatma: ground truth'ta odada en az bir kişi varken verilen turn_off kararı. | Harun |
| F1-09 | Senaryo içeriği: En az şu üç durumu içerir: koridorda boşken yanan ışık, amfide uzun süre hareketsiz oturan öğrenciler, öğleden sonra güneş alan lab. | Harun |

Kabul kriterleri:

- [x] `--mode smart` ve `--mode manual` ile aynı senaryo ve aynı seed çalışır, iki metrik JSON dosyası üretilir.
- [x] Aynı komut iki kez çalıştırıldığında aynı sayılar çıkar.
- [x] Çekirdek birim testleri geçer: durum geçişleri, unknown durumu, histerezis, override ve manuel mod.
- [x] Metrik JSON'unda hatalı kapatma sayısı sıfırdan farklı en az bir oda vardır, yani senaryo bu durumu gerçekten üretiyordur.

## Faz 2: AI döngüsü (11–12 Aralık)

Faz 2 bitince tek bir komutla projenin bütün hikâyesi oynatılabilir: simülasyon koşar, AI ayar önerir, insan onaylar, senaryo yeni ayarla tekrar koşar ve iki sonuç yan yana gösterilir.

| ID | Gereksinim | Sorumlu |
|---|---|---|
| F2-01 | Öneri menüsü: AI'ın değiştirebileceği parametrelerin ve aralıklarının listesi (aşağıdaki tablo). Menüde olmayan bir parametre önerilemez. | Mehmet |
| F2-02 | Öneri bağlamı: LLM'e F1-08 metrikleri, mevcut parametre değerleri ve menü JSON olarak verilir. Ham sensör verisi verilmez. | Mehmet |
| F2-03 | Öneri çıktısı (JSON): `suggestions[]` listesi. Her öğe şunları içerir: rule_code, room_code, param, current_value, proposed_value, rationale (Türkçe), evidence[] (her biri metric, room_code, value), expected_effect. | Harun |
| F2-04 | Öneri doğrulama: Kural ve parametre menüde olmalı, proposed_value izinli aralıkta olmalı, current_value gerçek değerle aynı olmalı, evidence içindeki her sayı bağlamda birebir bulunmalı. Bunlardan biri tutmazsa o öneri reddedilir ve nedeniyle loglanır. | Harun |
| F2-05 | Karar açıklaması: Bir karar kaydı (kural, parametreler, girdiler) Türkçe summary, reasons[] ve data_gaps[] alanlarına çevrilir. Bağlamda olmayan bir sayı geçerse cevap reddedilir ve şablon cevap döner. | Harun |
| F2-06 | OpenRouter istemcisi: Model environment variable'dan seçilir, yedek model listesi tanımlanır. Zaman aşımı, bağlam hash'iyle cache ve günlük istek bütçesi vardır. Anahtar yoksa ya da bütçe bittiyse şablon cevap döner. | Harun |
| F2-07 | Onay akışı: İnsan her öneriyi onaylar ya da reddeder. Onaylanan öneri parametreyi değiştirir ve versiyonu bir artırır. Eski değer saklanır, tek komutla geri alınabilir. | Mehmet |
| F2-08 | Önce/sonra düzeneği: Aynı senaryo ve aynı seed, önce eski sonra yeni parametrelerle koşulur. Sonuç tablosu şunları yan yana verir: Wh, tasarruf yüzdesi, hatalı kapatma sayısı, boşken açık kalınan dakika. | Mehmet |
| F2-09 | Arayüz: Bu fazda komut satırı yeterli: öneriler ekrana basılır, e/h ile onaylanır ya da reddedilir. | Mehmet |

İzinli parametreler (başlangıç değerleri, ekip netleştirecek):

| Kural | Parametre | İzinli aralık |
|---|---|---|
| R01 | vacancy_timeout_min | 3–30 dk |
| R01 | lecture_vacancy_timeout_min | 10–40 dk |
| R05 | lux_on_below | 100–600 lux |
| R05 | lux_off_above | lux_on_below + 100 ile 900 lux arası |
| R06 | fan_on_above_c | 22–32 °C |
| R06 | fan_off_below_c | fan_on_above_c − 5 ile fan_on_above_c − 1 arası |
| R06 | min_toggle_interval_s | 0–600 sn |
| R07 | after_hours_timeout_min | 1–30 dk |

Kabul kriterleri:

- [x] Tek komut şu döngüyü çalıştırır: koşu, öneri, onay, ikinci koşu, karşılaştırma tablosu. Test: `test_story_runs_full_loop_with_scripted_llm` (`python -m simulator story` komutunun çağırdığı `story()`). Yalnızca sahte LLM ile doğrulandı; gerçek LLM denemesinden sonra kesinleşecek.
- [x] Mock LLM ile yazılan testler şunları reddeder: aralık dışı değer, menüde olmayan parametre, bağlamda olmayan sayı. Testler: `test_suggestions_split_accepted_and_rejected` (sahte LLM, aralık dışı), `test_rejects_out_of_range`, `test_rejects_param_not_in_menu`, `test_rejects_evidence_value_not_in_context`, `test_rejects_number_in_rationale` (LLM çıktısı biçimindeki JSON doğrudan doğrulayıcıya verilir), `test_explanation_with_unknown_number_falls_back_to_template` (sahte LLM, açıklamada bağlamda olmayan sayı).
- [x] API anahtarı yokken açıklama şablonla gelir, öneri "üretilemedi" olarak döner ve program çökmez. Testler: `test_no_key_explanation_is_template`, `test_no_key_suggestions_unavailable`, `test_story_without_key_completes`.
- [x] Onaylanan bir öneri geri alındığında parametre eski değerine döner. Testler: `test_revert_restores_old_params`, `test_story_runs_full_loop_with_scripted_llm` (story durumu üzerinden `revert`).

Ücretsiz modelde dakikada 20, günde 50 istek sınırı var. Geliştirme sırasında testler mock LLM ile koşulur, gerçek model sadece elle denemede kullanılır.

## Faz 3: Veritabanı ve backend'e bağlama (13–14 Aralık)

Faz 3, Faz 1–2'deki çekirdeği değiştirmeden Kasım'da kurulan veritabanı ve FastAPI iskeletine bağlar. Aynı hikâye bu kez canlı bir web arayüzünde gösterilir.

| ID | Gereksinim | Sorumlu |
|---|---|---|
| F3-01 | Migration: devices.device_type ve automation_rules.target_type listelerine fan eklenir. sensors.sensor_type listesine mode eklenir (1 = akıllı, 0 = manuel). Yeni rule_changes tablosu: rule_id, old_params, new_params, llm_interaction_id, approved_at, reverted_at. Mevcut 10 test geçmeye devam eder. | Mehmet |
| F3-02 | Seed: F1-01 config dosyasından üretilir ve idempotent kalır. Eski örnek veri (B-201…, klima) kaldırılır. | Mehmet |
| F3-03 | POST /api/v1/ingest/readings: architecture.md §6.3 sözleşmesine uyar, X-Device-Key ister. Tekrar eden okumayı yoksayar. Bilinmeyen sensor_code paketin tamamını değil sadece o satırı reddeder. Kural motoru her istekte senkron çalışır ve cevap, odanın cihazlarının desired_state değerlerini de içerir. | Mehmet |
| F3-04 | Karar kaydı: Her karar automation_decisions tablosuna inputs, rule_params ve engine_version ile yazılır. | Mehmet |
| F3-05 | Okuma API'leri: oda durumları (doluluk ve cihazlar), son N karar, oda metrikleri, akıllı ve manuel karşılaştırma. | Mehmet |
| F3-06 | AI endpoint'leri: POST /api/v1/llm/explain/{decision_id}, POST /api/v1/llm/suggestions, POST /api/v1/rule-changes/{id}/approve, POST /api/v1/rule-changes/{id}/revert. Her LLM çağrısı llm_interactions tablosuna loglanır. | Harun |
| F3-07 | Simülatör HTTP modu: Simülatör, ESP32'nin göndereceği JSON'un aynısını ingest endpoint'ine gönderir. | Harun |
| F3-08 | Dashboard (tek HTML sayfası): Maketin kuşbakışı planında 4 alan; her alanda doluluk ve ışık/fan durumu. Son kararlar listesi ve her kararda "Neden?" butonu. Öneri kartlarında Onayla ve Reddet butonları. Karşılaştırma tablosu. Sayfa birkaç saniyede bir kendini yeniler. | Harun |

Kabul kriterleri:

- [x] `docker compose up` ve simülatörün HTTP modu çalıştırıldığında dashboard'da bir oda boşalınca ışığı kapanır. Elle doğrulandı (Mehmet, 2026-12-11): `docker compose up -d --build`, konteynerde `alembic upgrade head` ve seed, `simulator http --speed 600`; koşu sırasında KORIDOR ve AMFI boşalınca LED'ler R01 ile söndü, dashboard bunu gösterdi.
- [x] Dashboard'dan onaylanan bir öneri rule_changes tablosunda bir satır oluşturur ve sonraki kararlar yeni parametreyle verilir.
- [x] Mevcut testlere ek olarak ingest ve onay akışı için entegrasyon testleri geçer.

## Faz 4: Gerçek oda (opsiyonel, 14–15 Aralık)

Faz 4 tek bir maket odasını simülatörün yerine gerçek veriyle çalıştırır. Emin'in donanımı hazır olmazsa atlanır ve sunumda "donanım entegrasyonu final aşamasında" denir.

| ID | Gereksinim | Sorumlu |
|---|---|---|
| F4-01 | ESP32 bir odanın PIR, ışık, sıcaklık ve mod anahtarı okumalarını F3-03'teki JSON ile gönderir. Saat NTP ile eşitlenir. | Emin, HTTP kısmı yazılımdan biri |
| F4-02 | Akıllı modda ESP32, cevaptaki desired_state değerlerini MOSFET çıkışlarına uygular. Manuel modda butonlara göre çalışır ve cihaz durumlarını raporlar. | Emin |
| F4-03 | INA219 çalışıyorsa enerji measured, çalışmıyorsa estimated olarak kaydedilir. | Mehmet |

Kabul kriteri:

- [ ] Gerçek odada hareket kesildikten sonra, Tvac dolunca LED söner ve karar dashboard'da görünür.

## Fonksiyonel olmayan gereksinimler

- Ortam: Python 3.12. Veritabanı testleri SQLite ile değil, PostgreSQL 16 ile koşulur.
- Test hızı: Çekirdek testleri veritabanı ve ağ olmadan çalışır.
- LLM testleri: Testler gerçek modele değil mock LLM'e gider, günlük kota testlerde harcanmaz.
- Kod stili: ruff sıfır uyarı.
- Gizli bilgiler: .env asla commit edilmez, API anahtarı loglarda maskelenir.
- Zaman: Kayıtlar UTC, ders programı Europe/Istanbul. Çekirdek fonksiyonlar zamanı parametre olarak alır.
- Demo güvenliği: Backend laptopta kendi hotspot'u üzerinden çalışır. Demonun tamamı 15 Aralık'ta videoya kaydedilir.
- Dürüstlük: Simülasyondan gelen sonuçlar sunumda "simülasyon", tahmini enerji "tahmini" diye etiketlenir. Senaryonun israf durumlarını içerecek şekilde kurgulandığı açıkça söylenir.

## Kapsam dışı

Architecture.md'de olup 16 Aralık'a kadar yapılmayacaklar:

- EventBus, repositories/ katmanı, jobs/ zamanlayıcısı
- WebSocket ve MQTT
- PWM ile parlaklık ve fan hızı ayarı (durumlar sadece on ve off)
- LLM ile serbest soru-cevap, günlük ve haftalık rapor
- R03 (ders var ama gelen yok) kuralı ve ders programı API'si
- Oda, cihaz ve kural için yazma (CRUD) API'leri; bu işi seed yapar
- Gerçek donanımda 6 saat + 6 saat deney; final aşamasına kalır

## Geride kalınırsa kesme sırası

1. Dashboard sadeleşir: plan yerine basit tablolar.
2. Geri alma özelliği düşer.
3. Öneri ve onay akışı en son kesilir; sunumun omurgası odur.

## Açık sorular

- [ ] 16 Aralık final sunum mu, ara sunum mu?
- [ ] LED ve fanların oda başına anma güçleri ne? (Emin)
- [ ] Tvac ve Tstale başlangıç değerleri ne olacak?
- [ ] Hatalı kapatma tanımı "ground truth'ta kişi varken turn_off" olarak kabul ediliyor mu?
- [ ] ESP32'nin HTTP gönderme kısmını kim yazacak?
- [ ] Manuel mod buton çizelgesi Buse'den ne zaman gelecek?
- [ ] Birden fazla LLM'in karşılaştırılması zaman kalırsa yapılacak mı?
