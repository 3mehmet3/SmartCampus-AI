# SmartCampus AI — Sistem Mimarisi ve Teknoloji Seçimi Raporu

18 Kas 2026 · @mehmet

## 1. Yönetici Özeti

Önerilen mimari: tek bir FastAPI uygulaması (modular monolith), PostgreSQL ve aynı süreçte çalışan deterministik bir rule engine. LLM yalnızca açıklama, analiz ve öneri üreten, kapatılabilir bir yan servis olarak kalıyor. Kısaca: kararları kurallar verir, LLM yalnızca anlatır.

Bir metaforla: rule engine kavşaktaki trafik ışığı kontrolörüdür; LLM ise kavşağın yanında durup "ışık neden kırmızı yandı" sorusunu yanıtlayan rehberdir. Rehber izinli olsa da trafik akmaya devam eder.

Raporun ana önerileri:
- Mimari: Modular monolith. Microservice, Kubernetes, Redis ve message queue yok; 3 sınıflık bir sistem için hiçbirinin gerekçesi yok.
- IoT iletişimi: MVP'de REST (HTTP POST). MQTT, ESP32 donanımı geldiğinde (Faz 8) eklenir. Tüm veri tek bir IngestionService'ten geçtiği için transport değişikliği çekirdeği etkilemez.
- Simülatör: Ayrı bir Python süreci. Backend'e gerçek bir cihaz gibi HTTP ile bağlanır; backend veri kaynağının simülatör mü ESP32 mi olduğunu bilmez.
- Cihaz kontrolü: "Device shadow" yaklaşımı. Backend her cihaz için desired_state tutar, cihaz (veya simülatör) bunu çeker, uygular ve reported_state olarak geri bildirir.
- Enerji: Ölçülen (measured) ve tahmini (estimated) tüketim aynı tabloda ama source kolonuyla kesin olarak ayrılır.
- LLM: OpenRouter üzerinden, model env ile seçilir. LLM'e yalnızca backend'in önceden hesapladığı sayılar verilir; LLM hesap yapmaz. Yanıttaki her sayı context'e karşı doğrulanır.
- Machine learning: MVP'de yok. SQL aggregate'leriyle yapılan basit istatistik (boş sınıfta açık kalan süre, oda başına kWh, haftalık karşılaştırma) projenin akıllı özellikleri için yeterli.

#### Karar etiketleri

Rapor boyunca her önemli karar şu etiketlerden biriyle işaretlenir:

| Etiket | Anlamı |
|---|---|
| [Onaylı] | Ekipçe daha önce alınmış karar; bu rapor sadece uygulamasını tasarlar |
| [Öneri] | Bu raporun mimari önerisi; incelemeye ve itiraza açık |
| [Gelecek] | MVP dışında, ihtiyaç doğarsa eklenecek opsiyonel iyileştirme |

#### Daha önce onaylanmış kararlar [Onaylı]
1.  LLM gateway olarak OpenRouter kullanılır; model lokal host edilmez.
2.  Model adı environment variable ile yapılandırılır.
3.  google/gemma-4-26b-a4b-it:free başlangıç adayıdır, değiştirilemez bir bağımlılık değildir. Türkçe açıklama testi başarılı oldu.
4.  Backend OpenRouter ile yalnızca ayrı bir LLM servisi üzerinden konuşur.
5.  LLM açıklama, özet, rapor ve enerji tasarrufu önerisi üretir.
6.  Kritik cihaz kontrol kararları deterministik backend kurallarında kalır.
7.  LLM API'si erişilemez olsa da sistem çalışmaya devam eder.
8.  LLM her sensör güncellemesinde çağrılmaz.
9.  Timeout, hata yönetimi, token takibi ve opsiyonel model fallback bulunur.
10.  LLM istek metadata'sı ve yanıtları, secret içermeden veritabanında saklanır.

Bu raporda hiçbir bileşenin henüz implement edildiği varsayılmamıştır.

## 2. Önerilen Teknoloji Yığını

Önerilen stack'in tamamı uygun; tek değişiklik önerisi MQTT/Mosquitto'yu Faz 8'e ertelemek ve WebSocket'i Faz 7'ye kadar basit polling ile idare etmek. Aşağıdaki tablo her teknolojinin sorumluluğunu, MVP gerekliliğini, daha basit alternatifini ve entegrasyon riskini özetler.

| Teknoloji | Sorumluluk ve neden uygun | MVP? | Daha basit alternatif | Entegrasyonda dikkat |
|---|---|---|---|---|
| Python + FastAPI | HTTP/WebSocket API, iş mantığı, zamanlayıcı. Pydantic ile doğal entegre; Swagger UI otomatik gelir (hazır test arayüzü). | Evet | Flask (async ve validation zayıf) | async def içinde blocking kod çağırmamak |
| PostgreSQL | Tüm kalıcı veri. Foreign key, timestamptz, JSONB ve partial index bu proje için tam ihtiyaç. | Evet | SQLite (eşzamanlı yazma ve timezone desteği zayıf) | Testlerde de PostgreSQL kullanın; SQLite ile test edip Postgres'te çalıştırmak dialect farkları yaratır |
| SQLAlchemy 2.x | ORM; Mapped[...] ile tipli modeller. Repository katmanının altında kalır. | Evet | Raw SQL veya SQLModel | Async modda lazy loading çalışmaz; ilişkileri selectinload ile açıkça yükleyin |
| Alembic | Şema versiyonlama (veritabanı için "git"). | Evet | create_all() (şema değişince veri kaybettirir) | --autogenerate her değişikliği yakalamaz; üretilen dosyayı gözle okuyun |
| Pydantic v2 + pydantic-settings | Request/response şemaları, .env okuma, LLM çıktısını doğrulama. | Evet | Yok | ORM modeli ile API şemasını karıştırmayın; dönüşüm için from_attributes=True |
| Python simülatör | Sensör ve cihazları taklit eden ayrı süreç; backend'e HTTP ile veri gönderir. | Evet | Backend içinde sahte veri üretmek (ama gerçek ingestion yolu test edilmez) | Senaryoları seed'li ve tekrarlanabilir yapın |
| MQTT | Cihazlarla publish/subscribe iletişim. | Hayır, Faz 8 | ESP32'den doğrudan HTTP POST | QoS, retained mesaj, broker kimlik doğrulama |
| Eclipse Mosquitto | MQTT broker. | Hayır, Faz 8 | Yok (MQTT seçilirse en hafif seçenek) | 2.x sürümleri varsayılan olarak dışarıdan anonim bağlantıyı kabul etmez; listener ve auth config gerekir |
| OpenRouter [Onaylı] | LLM gateway; OpenAI uyumlu tek endpoint, model fallback desteği. | Evet (Faz 6) | Doğrudan model sağlayıcısının API'si | Free modellerde istek limiti var (Bölüm 8) |
| Gemma 4 26B A4B [Onaylı aday] | Açıklama, analiz, öneri metni. Türkçe testi geçti. | Evet (aday) | Başka bir free model | Free listesi değişebilir; JSON çıktısı garanti değil, doğrulama şart |
| React + TypeScript | Dashboard. | Faz 7 | Jinja2 ile server-rendered sayfa veya Streamlit | CORS; TS tiplerini OpenAPI'den üretin (openapi-typescript) |
| REST + WebSocket | REST: CRUD ve sorgular. WebSocket: canlı güncellemeler. | REST evet; WS Faz 7 | WS yerine 5 saniyelik polling veya SSE | In-process broadcast yalnızca tek uvicorn worker ile doğru çalışır |
| Docker Compose | db, api, simulator (ve Faz 8'de mosquitto) servislerini tek komutla kaldırır. | Evet | Lokal kurulum | depends_on ile birlikte Postgres healthcheck kullanın |
| Pytest | Unit ve integration testleri; httpx ile API testleri. | Evet | Yok | LLM çağrılarını testlerde mock'layın (respx); günlük kotayı testler yemesin |
| Environment variables | Tüm ayarlar ve secret'lar; pydantic-settings ile tipli okunur. | Evet | Yok | .env git'e girmez, .env.example girer |
| Zamanlayıcı [Öneri] | Rule engine tick'i, saatlik enerji hesabı, günlük LLM raporu. FastAPI lifespan içinde başlayan asyncio task'ları yeterli. | Evet | APScheduler (ihtiyaç büyürse) | Birden fazla worker çalışırsa job'lar iki kez çalışır |

#### Async mi, sync mi? [Öneri]

Tutarlı async öneriyorum: asyncpg + SQLAlchemy AsyncSession + httpx.AsyncClient. Gerekçe: WebSocket, zamanlayıcı ve LLM çağrıları zaten async; LLM 30 saniye beklerken API donmamalı. Alembic'in alembic init -t async şablonu bunu destekler.

Ekip async'e yabancıysa tamamen sync bir yapı da 3 sınıf için yeterli. Kaçınılması gereken tek şey ikisini karıştırmak: async endpoint içinde sync DB çağrısı tüm sunucuyu bloklar.

#### Bilinçli olarak dışarıda bırakılanlar

| Bileşen | Neden yok | Ne zaman düşünülür |
|---|---|---|
| Redis / Celery / Kafka | Arka plan işleri az ve hafif; asyncio task'ları yeterli | Birden fazla backend instance gerekirse |
| Microservices / Kubernetes | Tek ekip, tek deploy, 3 sınıf | Üretim ölçeğinde kampüs geneli |
| TimescaleDB | Tahmini veri hacmi (Bölüm 5) düz PostgreSQL için küçük | Yüzlerce sınıf veya yıllarca ham veri saklanacaksa [Gelecek] |
| ML modeli | Basit istatistik ihtiyacı karşılıyor (Bölüm 8.1) | Birkaç ay gerçek veri birikirse [Gelecek] |

## 3. Mimari Diyagramlar

Sistem üç bağımsız süreçten oluşur: simülatör (veya ESP32), FastAPI backend ve PostgreSQL. OpenRouter yalnızca backend'den ve yalnızca açıklama/rapor için çağrılır. Bu bölümde üç genel diyagram var; ER diyagramı Bölüm 5'te, otomasyon sequence diyagramı Bölüm 7'de, LLM sequence diyagramı Bölüm 8'de.

### 3.1 High-level sistem mimarisi

Kesikli çizgiler Faz 8 (donanım) ile gelecek bağlantılardır.

```mermaid
flowchart LR
    subgraph Edge["Sensör ve cihaz katmanı"]
        SIM["Python Simülatör<br/>(ayrı süreç)"]
        ESP["ESP32 / Arduino<br/>[Gelecek]"]
    end

    subgraph Compose["Docker Compose"]
        API["FastAPI Modular Monolith<br/>REST + WebSocket<br/>Rule Engine + Scheduler"]
        DB[("PostgreSQL")]
        MQ["Mosquitto<br/>[Gelecek]"]
    end

    UI["React + TS Dashboard"]
    OR["OpenRouter API<br/>Gemma 4 26B A4B"]

    SIM -- "POST /ingest/*" --> API
    SIM -- "GET desired-state" --> API
    ESP -. "HTTP POST" .-> API
    ESP -. "MQTT publish" .-> MQ
    MQ -. "subscribe (bridge)" .-> API
    API <--> DB
    API -- "HTTPS, yalnızca açıklama/rapor" --> OR
    UI -- "REST" --> API
    API -- "WebSocket push" --> UI
```

### 3.2 Backend component mimarisi

Oklar bağımlılık yönünü gösterir. Router'lar yalnızca servisleri, servisler yalnızca repository ve integration arayüzlerini çağırır. LLMService'in DeviceCommandGateway'e erişimi yoktur: LLM'in cihazı kontrol edememesi kod düzeyinde garanti edilir.

```mermaid
flowchart TB
    subgraph Routers["API katmanı (app/api/v1)"]
        R_CRUD["classrooms / devices / sensors / schedules"]
        R_ING["ingest"]
        R_RPT["energy / decisions"]
        R_LLM["llm"]
        R_WS["ws/live"]
    end

    subgraph Services["Servis katmanı (app/services)"]
        S_CRUD["Classroom / Device / Sensor / Schedule Service"]
        S_ING["IngestionService"]
        S_OCC["OccupancyService"]
        S_AUTO["AutomationEngine<br/>(saf fonksiyon: snapshot -> decisions)"]
        S_EN["EnergyService"]
        S_AN["AnalyticsService"]
        S_LLM["LLMService"]
    end

    subgraph Infra["Altyapı (app/core, app/repositories, app/integrations)"]
        REPO["Repositories (SQLAlchemy)"]
        BUS["EventBus (in-process)"]
        SCH["Scheduler (lifespan task)"]
        GW["DeviceCommandGateway<br/>Shadow / MQTT"]
        ORC["OpenRouterClient (httpx)"]
    end

    DB[("PostgreSQL")]

    R_CRUD --> S_CRUD
    R_ING --> S_ING
    R_RPT --> S_EN
    R_RPT --> S_AUTO
    R_LLM --> S_LLM

    S_ING -- "ReadingIngested" --> BUS
    BUS --> S_OCC
    S_OCC -- "OccupancyChanged" --> BUS
    BUS --> S_AUTO
    SCH -- "tick (15 sn)" --> S_AUTO
    SCH -- "saatlik" --> S_EN
    SCH -- "günlük" --> S_LLM
    S_AUTO --> GW
    S_AUTO -- "DecisionMade" --> BUS
    BUS --> R_WS

    S_LLM --> S_AN
    S_LLM --> ORC

    S_CRUD --> REPO
    S_ING --> REPO
    S_OCC --> REPO
    S_AUTO --> REPO
    S_EN --> REPO
    S_AN --> REPO
    S_LLM --> REPO
    GW --> REPO
    REPO --> DB
```

### 3.3 Sensörden veritabanına veri akışı

```mermaid
flowchart TD
    A["Simülatör / ESP32<br/>okuma paketi (batch)"] --> B["POST /api/v1/ingest/readings<br/>X-Device-Key header"]
    B --> C{"Pydantic şema<br/>geçerli mi?"}
    C -- "hayır" --> C1["422 Unprocessable Entity"]
    C -- "evet" --> D["IngestionService"]
    D --> E["sensor_code -> sensor_id<br/>bilinmeyen kod: reddedilenler listesine"]
    E --> F["Zaman normalizasyonu (UTC)<br/>gelecekten gelen zaman: reddet"]
    F --> G["Aralık kontrolü<br/>min_valid / max_valid -> quality"]
    G --> H[("INSERT sensor_readings<br/>ON CONFLICT DO NOTHING")]
    H --> I["sensors.last_value / last_seen_at güncelle"]
    I --> J["Event: ReadingIngested"]
    J --> K["OccupancyService<br/>doluluk durumu değişti mi?"]
    K -- "evet" --> L[("occupancy_periods<br/>açık dönemi kapat, yenisini aç")]
    L --> M["AutomationEngine<br/>bu sınıfı hemen değerlendir"]
    K -- "hayır" --> N["Bir sonraki tick'i bekle"]
    M --> O[("automation_decisions<br/>device_state_history<br/>devices.desired_state")]
    O --> P["WebSocket: dashboard'a push"]
    O --> Q["Simülatör desired state'i çeker,<br/>uygular, POST /ingest/device-states ile raporlar"]
```

## 4. Backend Modül Tasarımı

Backend, katmanlara ayrılmış tek bir FastAPI uygulamasıdır [Öneri]. Bağımlılık her zaman tek yönlüdür: router -> service -> repository -> veritabanı. Bir restoran metaforu: router garsondur (siparişi alır, kontrol eder), service aşçıdır (işi yapar), repository kilerdir (malzemeyi getirir). Garson kilere girmez, aşçı müşteriyle konuşmaz.

### 4.1 Modüller ve sorumlulukları

| Modül | Sorumluluk | Sahip olduğu tablolar |
|---|---|---|
| Classroom Management | Sınıf CRUD, sınıfın anlık durum özeti | classrooms |
| Device Management | Cihaz CRUD, desired/reported state, manuel override | devices, manual_overrides, device_state_history |
| Sensor Management | Sensör CRUD, geçerli aralık ve tazelik ayarları | sensors |
| Sensor Data Ingestion | Okuma ve cihaz durum raporlarını alır, doğrular, kaydeder | sensor_readings (yazar) |
| Schedule Management | Haftalık ders programı; "şu an ders var mı?" sorusunu yanıtlar | schedules |
| Occupancy Detection | Ham hareket verisinden doluluk durumu çıkarır (occupied / vacant / unknown) | occupancy_periods |
| Energy Monitoring | Saatlik tüketimi hesaplar: ölçülen ve tahmini | energy_consumption |
| Automation and Rule Engine | Snapshot'tan karar üretir, guard'ları uygular, kaydı tutar | automation_rules, automation_decisions |
| Simulation Engine | Backend dışında ayrı süreç (simulator/); backend'e bir istemci gibi bağlanır | Yok (API üzerinden yazar) |
| LLM Integration | Context hazırlar, OpenRouter'ı çağırır, yanıtı doğrular ve saklar | llm_interactions |
| Reporting and Analytics | Deterministik metrikler: kWh, boş sınıfta açık kalma süresi, haftalık fark | Yalnızca okur |

Simulation Engine'in backend'in dışında olması bilinçli bir seçimdir: simülatör backend'in içine gömülürse, gerçek ingestion yolu (HTTP, doğrulama, idempotency) hiç test edilmemiş olur ve ESP32 geldiğinde ilk kez denenir.

### 4.2 Modüller nasıl haberleşir?

Üç yol var ve her birinin kullanım yeri belli:
1.  Doğrudan servis çağrısı (senkron, sonuç gerekiyorsa). Örnek: AutomationEngine, snapshot oluştururken ScheduleService.active_slot(classroom_id, now) çağırır.
2.  In-process event ("oldu" bildirimi, sonuç beklenmiyorsa). Örnek: IngestionService ReadingIngested yayınlar; OccupancyService ve WebSocket dinler. Ingestion, kimin dinlediğini bilmez. Bu bir Python sözlüğü ve callback listesinden ibaret küçük bir sınıftır; Redis değildir. Metafor: okul panosu. Duyuruyu asan, kimin okuyacağını bilmez.
3.  Zamanlayıcı (periyodik iş). Rule engine her 15 saniyede bir tüm sınıfları değerlendirir; enerji saatlik, LLM raporu günlük çalışır.

Rule engine'in hem event hem tick ile tetiklenmesi önemli: event hızlı tepki verir (biri girdiğinde ışık hemen yanar), tick ise "bir şey olmamasını" yakalar (15 dakikadır hareket yok, sensör susmuş gibi).

### 4.3 Klasör yapısı

```text
smartcampus/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app, lifespan (scheduler başlat/durdur)
│   │   ├── core/                    # Configuration ve ortak altyapı
│   │   │   ├── config.py            # pydantic-settings: tüm env değişkenleri
│   │   │   ├── db.py                # engine, session factory
│   │   │   ├── events.py            # in-process EventBus
│   │   │   ├── clock.py             # Clock arayüzü (testte sabit zaman)
│   │   │   ├── security.py          # API key kontrolleri
│   │   │   └── logging.py
│   │   ├── api/                     # API routers
│   │   │   ├── deps.py              # Depends(): session, servisler
│   │   │   └── v1/
│   │   │       ├── classrooms.py  devices.py  sensors.py  schedules.py
│   │   │       ├── ingest.py  energy.py  decisions.py  rules.py
│   │   │       └── llm.py  ws.py  health.py
│   │   ├── schemas/                 # Pydantic request/response modelleri
│   │   ├── models/                  # SQLAlchemy ORM modelleri
│   │   ├── repositories/            # Sorgular burada, başka yerde SQL yok
│   │   ├── services/                # Business logic
│   │   │   ├── classroom_service.py  device_service.py  ...
│   │   │   ├── ingestion_service.py
│   │   │   ├── occupancy_service.py
│   │   │   ├── energy_service.py
│   │   │   ├── analytics_service.py
│   │   │   ├── automation/
│   │   │   │   ├── snapshot.py      # RoomSnapshot oluşturma (DB okur)
│   │   │   │   ├── rules.py         # kural sınıfları (saf)
│   │   │   │   ├── engine.py        # değerlendirme + çatışma çözümü (saf)
│   │   │   │   └── executor.py      # guard + gateway + kayıt
│   │   │   └── llm/
│   │   │       ├── service.py
│   │   │       ├── context_builder.py
│   │   │       ├── prompts/         # versiyonlu Türkçe şablonlar
│   │   │       ├── validators.py    # JSON şema + sayı doğrulama
│   │   │       └── fallback_templates.py
│   │   ├── integrations/            # External integrations
│   │   │   ├── openrouter_client.py
│   │   │   └── device_gateway/
│   │   │       ├── base.py          # DeviceCommandGateway Protocol
│   │   │       ├── shadow.py        # MVP: desired_state yaz, cihaz çeker
│   │   │       └── mqtt.py          # [Gelecek]
│   │   └── jobs/                    # scheduler görevleri
│   ├── migrations/                  # Alembic
│   ├── scripts/seed.py              # 3 sınıf + cihaz + sensör
│   ├── tests/
│   │   ├── unit/                    # rules, engine, validators (DB yok)
│   │   ├── integration/             # API + test PostgreSQL
│   │   └── conftest.py
│   ├── pyproject.toml
│   └── Dockerfile
├── simulator/
│   ├── main.py
│   ├── client.py                    # backend API istemcisi
│   ├── models.py                    # oda sıcaklık/ışık modeli
│   └── scenarios/                   # normal.yaml, no_show.yaml, forgotten_lights.yaml
├── frontend/                        # Faz 7
├── docker-compose.yml
├── .env.example
└── README.md
```

### 4.4 Sıkı bağlılığı (tight coupling) önleme kuralları
1.  Tek yönlü import. api -> services -> repositories -> models. Router asla repository import etmez; servis asla fastapi import etmez (HTTP'yi bilmez, CLI veya testten de çağrılabilir).
2.  Dış dünya Protocol arkasında. LLMClient, DeviceCommandGateway ve Clock birer typing.Protocol. Testte sahte versiyonu verilir; OpenRouter'ı başka bir sağlayıcıyla veya simülatörü MQTT ile değiştirmek tek dosyalık iştir.
3.  Kural motoru saf (pure). engine.evaluate(snapshot) -> list[Decision] DB'ye, HTTP'ye ve saate dokunmaz. Aynı snapshot her zaman aynı kararı verir; bu hem test edilebilirlik hem denetlenebilirlik sağlar. Metafor: hakem yalnızca kural kitabına ve sahaya bakar, tribune bakmaz.
4.  Dependency injection. Servisler bağımlılıklarını constructor'da alır; FastAPI Depends() bunları bağlar.
5.  Yetki sınırı kodla çizilir. LLMService'e gateway veya yazma yetkili repository verilmez; yalnızca llm_interactions'a yazabilir.
6.  Şema ayrımı. ORM modeli (models/) ile API şeması (schemas/) ayrıdır. DB kolonu eklemek API sözleşmesini otomatik değiştirmez.

## 5. Veritabanı Şeması ve ER Diyagramı

Önerilen şema 12 tablodan oluşur [Öneri]. Önerilen 10 tabloya iki tablo eklendi: occupancy_periods (doluluk geçmişi; analiz ve açıklama için gerekli) ve manual_overrides (override'ların süresi ve denetim kaydı için). Temel ilke: şu anki durum ilgili satırda bir önbellek olarak, geçmiş ise yalnızca değişiklik olduğunda ayrı tabloda tutulur.

### 5.1 Tabloların özeti

| Tablo | Amacı | İlişkiler |
|---|---|---|
| classrooms | Sınıf tanımı | 1-N devices, sensors, schedules, occupancy_periods, automation_decisions |
| devices | Kontrol edilen cihaz; anlık desired/reported state | N-1 classrooms; 1-N history, overrides, energy |
| sensors | Sensör tanımı, geçerli aralık, son değer önbelleği | N-1 classrooms; power sensörü N-1 devices |
| sensor_readings | Ham, append-only ölçümler | N-1 sensors |
| schedules | Haftalık tekrar eden ders programı | N-1 classrooms |
| occupancy_periods | Doluluk durumu dönemleri (dolu / boş / bilinmiyor) | N-1 classrooms |
| manual_overrides | Süreli manuel müdahaleler | N-1 devices |
| automation_rules | Kuralın açık/kapalı, öncelik ve parametreleri (mantık kodda) | 1-N decisions |
| automation_decisions | Denetim kaydı: hangi kural, hangi girdilerle, ne karar verdi | N-1 classrooms, devices, rules |
| device_state_history | Cihaz durum değişiklikleri (komut ve gerçekleşen) | N-1 devices; opsiyonel decision/override |
| energy_consumption | Cihaz başına saatlik enerji, ölçülen veya tahmini | N-1 devices; measured ise N-1 sensors |
| llm_interactions | Her LLM çağrısının context'i, yanıtı, token ve durumu | Opsiyonel N-1 classrooms, decisions |

### 5.2 ER diyagramı

Diyagram okunabilirlik için anahtar kolonları gösterir; tam kolon listesi 5.3'teki DDL'dedir.

```mermaid
erDiagram
    classrooms ||--o{ devices : "içerir"
    classrooms ||--o{ sensors : "içerir"
    classrooms ||--o{ schedules : "programı"
    classrooms ||--o{ occupancy_periods : "doluluk geçmişi"
    classrooms ||--o{ automation_decisions : "kararlar"
    classrooms |o--o{ llm_interactions : "bağlam"
    devices |o--o{ sensors : "power sensörü ölçer"
    sensors ||--o{ sensor_readings : "üretir"
    devices ||--o{ device_state_history : "geçmişi"
    devices ||--o{ manual_overrides : "override"
    devices ||--o{ energy_consumption : "tüketim"
    devices |o--o{ automation_decisions : "hedef"
    sensors |o--o{ energy_consumption : "measured kaynağı"
    automation_rules |o--o{ automation_decisions : "tetikler"
    automation_decisions |o--o{ device_state_history : "neden olur"
    manual_overrides |o--o{ device_state_history : "neden olur"
    automation_decisions |o--o{ llm_interactions : "açıklanır"

    classrooms {
        bigint id PK
        varchar code UK
        varchar name
        smallint capacity
        boolean is_active
    }
    devices {
        bigint id PK
        bigint classroom_id FK
        varchar code UK
        varchar device_type
        numeric rated_power_w
        varchar desired_state
        varchar reported_state
        int min_toggle_interval_s
    }
    sensors {
        bigint id PK
        bigint classroom_id FK
        bigint device_id FK
        varchar code UK
        varchar sensor_type
        int stale_after_s
        double last_value
        timestamptz last_seen_at
    }
    sensor_readings {
        bigint id PK
        bigint sensor_id FK
        timestamptz measured_at
        timestamptz received_at
        double value
        varchar quality
    }
    schedules {
        bigint id PK
        bigint classroom_id FK
        varchar course_code
        smallint day_of_week
        time start_time
        time end_time
    }
    occupancy_periods {
        bigint id PK
        bigint classroom_id FK
        varchar state
        timestamptz started_at
        timestamptz ended_at
    }
    manual_overrides {
        bigint id PK
        bigint device_id FK
        varchar state
        timestamptz expires_at
        timestamptz cancelled_at
    }
    automation_rules {
        bigint id PK
        varchar code UK
        smallint priority
        boolean enabled
        jsonb params
    }
    automation_decisions {
        bigint id PK
        bigint classroom_id FK
        bigint device_id FK
        bigint rule_id FK
        varchar action
        boolean executed
        varchar reason_code
        jsonb inputs
    }
    device_state_history {
        bigint id PK
        bigint device_id FK
        bigint decision_id FK
        bigint override_id FK
        varchar state
        varchar kind
        varchar source
        timestamptz changed_at
    }
    energy_consumption {
        bigint id PK
        bigint device_id FK
        bigint sensor_id FK
        timestamptz period_start
        numeric energy_wh
        varchar source
        varchar method
    }
    llm_interactions {
        bigint id PK
        bigint decision_id FK
        bigint classroom_id FK
        varchar capability
        varchar used_model
        jsonb context
        varchar status
        int total_tokens
    }
```

### 5.3 Tablo tanımları (PostgreSQL DDL)

Bu DDL referans amaçlıdır; gerçek şema Alembic migration'larıyla oluşturulur. Kolon tipleri, PK, FK, constraint ve index'lerin tamamı burada.

```sql
-- Ortak kural: tüm zamanlar TIMESTAMPTZ, tüm kimlikler BIGINT IDENTITY.
-- Enum yerine VARCHAR + CHECK: Alembic ile değiştirmesi PG ENUM'dan kolay.

CREATE TABLE classrooms (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        VARCHAR(32)  NOT NULL UNIQUE,            -- 'B-201'
    name        VARCHAR(100) NOT NULL,
    building    VARCHAR(100),
    floor       SMALLINT,
    capacity    SMALLINT CHECK (capacity > 0),
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE devices (
    id                     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    classroom_id           BIGINT NOT NULL REFERENCES classrooms(id) ON DELETE RESTRICT,
    code                   VARCHAR(64)  NOT NULL UNIQUE,  -- 'B201-AC-1'
    name                   VARCHAR(100) NOT NULL,
    device_type            VARCHAR(16)  NOT NULL
                           CHECK (device_type IN ('light', 'ac', 'projector', 'other')),
    rated_power_w          NUMERIC(8,2) NOT NULL CHECK (rated_power_w >= 0),  -- tahmin için
    automation_enabled     BOOLEAN NOT NULL DEFAULT TRUE,
    min_toggle_interval_s  INTEGER NOT NULL DEFAULT 0 CHECK (min_toggle_interval_s >= 0),
    desired_state          VARCHAR(8) NOT NULL DEFAULT 'off'
                           CHECK (desired_state IN ('on', 'off')),
    desired_setpoint_c     NUMERIC(4,1),
    reported_state         VARCHAR(8) CHECK (reported_state IN ('on', 'off', 'unknown')),
    reported_at            TIMESTAMPTZ,
    last_state_change_at   TIMESTAMPTZ,
    is_simulated           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (device_type = 'ac' OR desired_setpoint_c IS NULL)
);
CREATE INDEX ix_devices_classroom ON devices (classroom_id);

CREATE TABLE sensors (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    classroom_id   BIGINT NOT NULL REFERENCES classrooms(id) ON DELETE RESTRICT,
    device_id      BIGINT REFERENCES devices(id) ON DELETE SET NULL,  -- yalnızca power
    code           VARCHAR(64) NOT NULL UNIQUE,                       -- 'B201-PIR-1'
    sensor_type    VARCHAR(16) NOT NULL
                   CHECK (sensor_type IN ('motion', 'temperature', 'light', 'humidity', 'power')),
    unit           VARCHAR(16) NOT NULL,                              -- 'bool', 'C', 'lux', '%', 'W'
    min_valid      DOUBLE PRECISION,
    max_valid      DOUBLE PRECISION,
    stale_after_s  INTEGER NOT NULL DEFAULT 120 CHECK (stale_after_s > 0),
    is_simulated   BOOLEAN NOT NULL DEFAULT TRUE,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    last_value     DOUBLE PRECISION,                                  -- önbellek
    last_seen_at   TIMESTAMPTZ,                                       -- önbellek
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (sensor_type = 'power' OR device_id IS NULL),
    CHECK (min_valid IS NULL OR max_valid IS NULL OR min_valid < max_valid)
);
CREATE INDEX ix_sensors_classroom ON sensors (classroom_id);

CREATE TABLE sensor_readings (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sensor_id    BIGINT NOT NULL REFERENCES sensors(id) ON DELETE RESTRICT,
    measured_at  TIMESTAMPTZ NOT NULL,                  -- cihazın ölçtüğü an
    received_at  TIMESTAMPTZ NOT NULL DEFAULT now(),    -- backend'e ulaştığı an
    value        DOUBLE PRECISION NOT NULL,             -- motion: 0/1
    quality      VARCHAR(16) NOT NULL DEFAULT 'ok'
                 CHECK (quality IN ('ok', 'out_of_range', 'suspect')),
    CONSTRAINT uq_reading UNIQUE (sensor_id, measured_at)  -- idempotency + zaman sorgusu index'i
);

CREATE TABLE schedules (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    classroom_id         BIGINT NOT NULL REFERENCES classrooms(id) ON DELETE CASCADE,
    course_code          VARCHAR(32) NOT NULL,             -- 'BIL301'
    title                VARCHAR(150),
    day_of_week          SMALLINT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),  -- ISO, 1 = Pazartesi
    start_time           TIME NOT NULL,                    -- kampüs yerel saati
    end_time             TIME NOT NULL,
    valid_from           DATE NOT NULL,
    valid_to             DATE NOT NULL,
    expected_attendance  SMALLINT CHECK (expected_attendance >= 0),
    CHECK (end_time > start_time),
    CHECK (valid_to >= valid_from)
);
CREATE INDEX ix_schedules_lookup ON schedules (classroom_id, day_of_week, start_time);
-- Çakışan ders kontrolü ScheduleService'te yapılır.

CREATE TABLE occupancy_periods (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    classroom_id  BIGINT NOT NULL REFERENCES classrooms(id) ON DELETE CASCADE,
    state         VARCHAR(10) NOT NULL CHECK (state IN ('occupied', 'vacant', 'unknown')),
    started_at    TIMESTAMPTZ NOT NULL,
    ended_at      TIMESTAMPTZ,                              -- NULL = devam ediyor
    CHECK (ended_at IS NULL OR ended_at > started_at)
);
CREATE UNIQUE INDEX uq_occupancy_open ON occupancy_periods (classroom_id) WHERE ended_at IS NULL;
CREATE INDEX ix_occupancy_time ON occupancy_periods (classroom_id, started_at DESC);

CREATE TABLE manual_overrides (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id     BIGINT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    state         VARCHAR(8) NOT NULL CHECK (state IN ('on', 'off')),
    setpoint_c    NUMERIC(4,1),
    reason        VARCHAR(200),
    created_by    VARCHAR(64) NOT NULL,                     -- MVP: serbest metin
    starts_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at    TIMESTAMPTZ NOT NULL,                     -- süresiz override yok
    cancelled_at  TIMESTAMPTZ,
    CHECK (expires_at > starts_at)
);
CREATE INDEX ix_overrides_active ON manual_overrides (device_id, expires_at)
    WHERE cancelled_at IS NULL;

CREATE TABLE automation_rules (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code         VARCHAR(48)  NOT NULL UNIQUE,              -- 'R03_SCHEDULED_NO_SHOW'
    name         VARCHAR(100) NOT NULL,
    description  TEXT,
    target_type  VARCHAR(16) NOT NULL CHECK (target_type IN ('light', 'ac', 'any')),
    priority     SMALLINT NOT NULL CHECK (priority BETWEEN 1 AND 100),  -- küçük = önce
    enabled      BOOLEAN NOT NULL DEFAULT TRUE,
    params       JSONB NOT NULL DEFAULT '{}'::jsonb,        -- {"no_show_grace_min": 15}
    version      INTEGER NOT NULL DEFAULT 1,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE automation_decisions (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    classroom_id    BIGINT NOT NULL REFERENCES classrooms(id),
    device_id       BIGINT REFERENCES devices(id),
    rule_id         BIGINT REFERENCES automation_rules(id),
    evaluated_at    TIMESTAMPTZ NOT NULL,
    action          VARCHAR(16) NOT NULL
                    CHECK (action IN ('turn_on', 'turn_off', 'set_setpoint', 'keep_on', 'keep_off')),
    previous_state  VARCHAR(8),
    target_state    VARCHAR(8),
    executed        BOOLEAN NOT NULL,
    suppressed_by   VARCHAR(32) CHECK (suppressed_by IN
                    ('override_active', 'min_toggle_interval', 'stale_data', 'automation_disabled')),
    reason_code     VARCHAR(48) NOT NULL,                   -- 'SCHEDULED_BUT_UNOCCUPIED'
    inputs          JSONB NOT NULL,                         -- karar anındaki snapshot
    rule_params     JSONB,                                  -- kuralın o anki parametreleri
    engine_version  VARCHAR(16) NOT NULL,
    CHECK (NOT executed OR suppressed_by IS NULL)
);
CREATE INDEX ix_decisions_classroom_time ON automation_decisions (classroom_id, evaluated_at DESC);
CREATE INDEX ix_decisions_device_time    ON automation_decisions (device_id, evaluated_at DESC);

CREATE TABLE device_state_history (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id    BIGINT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    kind         VARCHAR(10) NOT NULL CHECK (kind IN ('desired', 'reported')),
    state        VARCHAR(8)  NOT NULL CHECK (state IN ('on', 'off', 'unknown')),
    setpoint_c   NUMERIC(4,1),
    changed_at   TIMESTAMPTZ NOT NULL,
    source       VARCHAR(16) NOT NULL
                 CHECK (source IN ('automation', 'override', 'manual_api', 'device', 'system')),
    decision_id  BIGINT REFERENCES automation_decisions(id),
    override_id  BIGINT REFERENCES manual_overrides(id)
);
CREATE INDEX ix_dsh_device_time ON device_state_history (device_id, kind, changed_at DESC);

CREATE TABLE energy_consumption (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id     BIGINT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    period_start  TIMESTAMPTZ NOT NULL,                     -- saat başı
    period_end    TIMESTAMPTZ NOT NULL,
    energy_wh     NUMERIC(12,3) NOT NULL CHECK (energy_wh >= 0),
    on_seconds    INTEGER CHECK (on_seconds BETWEEN 0 AND 3600),  -- saatlik kova
    source        VARCHAR(10) NOT NULL CHECK (source IN ('measured', 'estimated')),
    method        VARCHAR(32) NOT NULL,      -- 'power_integration' | 'rated_power_x_on_time'
    sensor_id     BIGINT REFERENCES sensors(id),
    computed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (period_end > period_start),
    CHECK (source = 'estimated' OR sensor_id IS NOT NULL),
    CONSTRAINT uq_energy_bucket UNIQUE (device_id, period_start, source)
);
CREATE INDEX ix_energy_period ON energy_consumption (period_start);

CREATE TABLE llm_interactions (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    capability           VARCHAR(24) NOT NULL CHECK (capability IN
                         ('decision_explanation', 'energy_analysis', 'recommendation')),
    triggered_by         VARCHAR(12) NOT NULL CHECK (triggered_by IN ('user', 'scheduled')),
    classroom_id         BIGINT REFERENCES classrooms(id),
    decision_id          BIGINT REFERENCES automation_decisions(id),
    period_start         TIMESTAMPTZ,
    period_end           TIMESTAMPTZ,
    requested_model      VARCHAR(128) NOT NULL,
    used_model           VARCHAR(128),               -- yanıttaki "model" alanı
    prompt_version       VARCHAR(16) NOT NULL,
    context              JSONB NOT NULL,             -- LLM'e giden olgular; secret yok
    context_hash         CHAR(64) NOT NULL,          -- SHA-256; cache anahtarı
    response_text        TEXT,
    response_json        JSONB,
    output_source        VARCHAR(10) NOT NULL CHECK (output_source IN ('llm', 'template', 'none')),
    status               VARCHAR(20) NOT NULL CHECK (status IN
                         ('success', 'validation_failed', 'timeout', 'rate_limited',
                          'http_error', 'budget_exceeded', 'disabled')),
    error_message        TEXT,
    provider_request_id  VARCHAR(128),               -- OpenRouter generation id
    prompt_tokens        INTEGER,
    completion_tokens    INTEGER,
    total_tokens         INTEGER,
    cost_usd             NUMERIC(12,6),
    latency_ms           INTEGER,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_llm_capability_time ON llm_interactions (capability, created_at DESC);
CREATE INDEX ix_llm_decision        ON llm_interactions (decision_id);
CREATE INDEX ix_llm_cache           ON llm_interactions (context_hash) WHERE status = 'success';
```

### 5.4 Veriler nasıl saklanır?
- Sensör verisi: sensor_readings append-only'dir; satır güncellenmez. UNIQUE (sensor_id, measured_at) sayesinde cihaz aynı paketi tekrar gönderirse ON CONFLICT DO NOTHING ile sessizce yok sayılır (idempotency). classroom_id buraya kopyalanmaz; sensör üzerinden bulunur.
- Cihaz durumu: Anlık durum devices.desired_state ve devices.reported_state'te. Geçmiş device_state_history'de ve yalnızca değişiklikte yazılır. kind = 'desired' komutu, kind = 'reported' cihazın gerçekten ne yaptığını kaydeder; ikisi arasındaki fark komut gecikmesini veya çalışmayan bir cihazı gösterir.
- Otomasyon kararları: Her 15 saniyelik tick'i kaydetmek günde 3 sınıf × 2 cihaz × 5.760 tick = 34.560 "hiçbir şey olmadı" satırı demektir. Bu yüzden kayıt edge-triggered'dır: yalnızca bir aksiyon uygulandığında, bir aksiyon bastırıldığında (örn. override) veya kayda değer bir duruma ilk kez girildiğinde (örn. "ders var ama sınıf boş") yazılır.
- Enerji: Cihaz başına saatlik kovalar. Sınıf ve günlük toplamlar sorgu anında GROUP BY ile hesaplanır; ayrı özet tablosu tutulmaz.

### 5.5 Ölçülen ve tahmini tüketim

|  | estimated | measured |
|---|---|---|
| Kaynak | device_state_history (reported) + devices.rated_power_w | power tipli sensör okumaları |
| Yöntem | rated_power_x_on_time: enerji (Wh) = güç (W) × açık kalma süresi (saat) | power_integration: W örneklerinin saat içinde integrali (trapez) |
| Örnek | 1.200 W klima 45 dk açık: 1.200 × 0,75 = 900 Wh | Sensör her 10 sn'de W gönderir; saat sonunda toplanır |
| Ne zaman var | MVP'de tüm cihazlar için | Yalnızca Faz 8'de güç ölçerli cihazlar için |
| Doğruluğu | Üst sınır; klima kompresörü sürekli tam güçte çalışmaz | Sensör kalitesine ve veri kapsamına bağlı |

Kurallar: Aynı cihaz-saat için ikisi birden olabilir (kalibrasyon için faydalı) ama asla toplanmaz. Raporlar "varsa measured, yoksa estimated" seçer ve hangi kaynağı kullandığını yanıtta belirtir. Okuma boşluğu olan bir saat için measured yazılmaz (kapsam eşiği bir parametre olarak tanımlanır). Dashboard tahmini değerleri her zaman "tahmini" etiketiyle gösterir.

### 5.6 Zaman damgaları
- Veritabanında tüm anlar TIMESTAMPTZ (UTC olarak saklanır). Python tarafında yalnızca timezone-aware datetime kullanılır; naive datetime bir lint/test hatası sayılmalı.
- Ders programı duvar saatidir (TIME) ve CAMPUS_TIMEZONE=Europe/Istanbul ile yorumlanır. Türkiye 2016'dan beri sabit UTC+3 kullandığı için yaz saati karmaşası yok, ama dönüşümü yine de zoneinfo ile yapın.
- measured_at (cihaz saati) ve received_at (sunucu saati) ayrı tutulur. Aradaki fark büyükse cihaz saati kaymıştır; gelecekten gelen zaman (örn. şimdi + 5 dk'dan sonrası) reddedilir. ESP32'de NTP senkronizasyonu şart olacak.

### 5.7 Veri hacmi ve saklama süresi

3 sınıf × 4 sensör her 10 saniyede bir okuma gönderirse günde 103.680, ayda yaklaşık 3,1 milyon satır oluşur. PostgreSQL için bu küçük bir hacim, ama gereksiz. Öneriler:
- Hareket sensörü yalnızca durum değiştiğinde ve 60 sn'de bir heartbeat olarak göndersin; sıcaklık ve ışık 30-60 sn aralıkla yeterli.
- Ham okumalar RETENTION_RAW_DAYS (örn. 30) gün sonra günlük bir job ile parça parça silinir. energy_consumption, occupancy_periods, automation_decisions ve llm_interactions kalıcıdır; analizler bunları kullanır.
- Aylık partitioning veya TimescaleDB [Gelecek].

### 5.8 Bilinçli tekrar (denormalizasyon)

sensors.last_value, sensors.last_seen_at, devices.desired_state ve devices.reported_state geçmiş tablolarının önbelleğidir. Dashboard'ın "şu an ne durumda" sorgusu böylece tek satır okur. Tutarlılık için önbellek ve geçmiş her zaman aynı transaction'da güncellenir. Bunun dışında veri kopyalanmaz.

## 6. IoT ve Simülasyon Mimarisi

Simülatör, backend'e ESP32 ile birebir aynı HTTP sözleşmesiyle konuşan ayrı bir Python sürecidir [Öneri]. Bu sayede donanım geldiğinde backend'de değişen bir şey olmaz; sadece veriyi gönderen taraf değişir. Metafor: simülatör bir dublordur. Kamera (backend) dublorla oyuncuyu ayırt edemez, çünkü ikisi de aynı kostümü giyer.

### 6.1 Simülatör tasarımı

Her sınıf için bir YAML senaryo dosyası ve basit bir oda modeli vardır. Simülatör her tick'te (örn. 10 sn) şunları yapar:
1.  Backend'den sınıfın cihazları için desired_state'i çeker (GET /api/v1/devices/desired-state?classroom_code=B-201).
2.  Sanal cihazları bu duruma getirir (isteğe bağlı birkaç saniyelik gecikmeyle) ve değişiklikleri POST /api/v1/ingest/device-states ile raporlar.
3.  Oda modelini bir adım ilerletir ve okumaları POST /api/v1/ingest/readings ile toplu gönderir.

| Üretilen veri | Model | Gerçekçilik için eklenen kusur |
|---|---|---|
| Doluluk (motion) | Senaryodaki zaman çizelgesi: kişi var/yok; varken rastgele hareket olayları | Hareketsiz oturan öğrenciler: dolu sınıfta da dakikalarca hareket algılanmayabilir (PIR false negative) |
| Sıcaklık | Oda sıcaklığı dış sıcaklığa doğru yavaşça kayar; klima açıkken setpoint'e doğru çekilir; insanlar ısı ekler | Gaussian gürültü |
| Işık seviyesi (lux) | Gün ışığı eğrisi + lambalar açıksa sabit katkı | Bulutlu an dalgalanması |
| Cihaz durumu | Backend'in desired state'ini uygular | Opsiyonel: komutu uygulamayan "bozuk" cihaz |
| Arıza enjeksiyonu | Senaryoda tanımlanır | Sensör susması, takılı kalan değer, aralık dışı değer |

Model katsayıları fiziksel doğruluk iddia etmez; amaç rule engine'i anlamlı girdilerle beslemektir. Rastgelelik seed'lidir, aynı senaryo aynı veriyi üretir.

Başlangıç senaryoları: normal_lecture (ders var, sınıf dolu), no_show (14:00-17:00 dersi var ama kimse gelmiyor), forgotten_lights (ders bitti, ışıklar açık kaldı), sensor_dropout (hareket sensörü 10 dk susuyor).

### 6.2 Demo için zamanı hızlandırmak gerekir mi?

Gerekmez [Öneri]. Simülatörün saati hızlandırılırsa backend'in saati, zamanlayıcısı ve ders programı da hızlanmak zorunda kalır; bu gereksiz bir karmaşıklık. Daha basit yol: demo script'i API ile şimdiden 2 dakika sonra başlayan kısa bir ders oluşturur ve kural parametrelerini (örn. no-show bekleme süresi 15 dk yerine 2 dk) demo profiline çeker. Zamanı hızlandırma ihtiyacı yalnızca unit testlerde doğar; orada da kural motoru saf olduğu için istenen zaman snapshot'a parametre olarak verilir (Clock arayüzü).

### 6.3 Veri akışı ve payload sözleşmesi

Uçtan uca akış Bölüm 3.3'teki diyagramdadır. Simülatör ve ESP32'nin uyacağı sözleşme:

```http
POST /api/v1/ingest/readings
X-Device-Key: <INGEST_API_KEY>

{
  "source": "simulator",
  "readings": [
    { "sensor_code": "B201-PIR-1",  "measured_at": "2026-11-18T11:02:10Z", "value": 0 },
    { "sensor_code": "B201-TEMP-1", "measured_at": "2026-11-18T11:02:10Z", "value": 24.1 },
    { "sensor_code": "B201-LUX-1",  "measured_at": "2026-11-18T11:02:10Z", "value": 410 }
  ]
}

202 Accepted
{
  "accepted": 3,
  "duplicates": 0,
  "rejected": []
}
```

```http
POST /api/v1/ingest/device-states

{
  "states": [
    { "device_code": "B201-AC-1", "state": "off", "setpoint_c": null, "reported_at": "2026-11-18T11:02:12Z" }
  ]
}
```

Bilinmeyen bir sensor_code tüm paketi reddetmez; yalnızca rejected listesine o satırı neden ile birlikte ekler. Bu, bir sensör yanlış yapılandırıldığında diğerlerinin verisinin kaybolmasını önler.

### 6.4 Donanım soyutlaması: ESP32 simülatörle birlikte

İki yönü ayrı ayrı soyutlamak yeterli:
- Veri girişi (sensör -> backend): Soyutlama zaten payload sözleşmesinin kendisi. Her transport (HTTP router, ileride MQTT bridge) gelen veriyi aynı Pydantic modeline çevirip IngestionService.ingest(batch)'i çağırır. Çekirdek, verinin nereden geldiğini bilmez.
- Komut (backend -> cihaz): DeviceCommandGateway Protocol'ü. MVP'deki ShadowGateway yalnızca devices.desired_state'i yazar; cihaz (simülatör veya ESP32) bunu HTTP ile çeker. İleride MqttGateway aynı değişikliği bir topic'e publish eder.

Bir arada çalışma doğal olarak desteklenir: sınıf B-201'in sensörleri is_simulated = false olarak ESP32'den, B-202 ve B-203 simülatörden gelebilir. Simülatör yalnızca is_simulated = true cihazlar için veri üretir.

```python
class DeviceCommandGateway(Protocol):
    async def apply(self, device_id: int, state: DeviceState) -> None: ...

class ShadowGateway:      # MVP: desired_state yaz, cihaz çeker
class MqttGateway:        # [Gelecek]: smartcampus/{classroom}/{device}/set topic'ine publish
```

### 6.5 REST mi, MQTT mi?

| Kriter | REST (HTTP) | MQTT |
|---|---|---|
| Kurulum | Ek bileşen yok | Mosquitto + backend'de MQTT client + topic tasarımı |
| Backend'e komut iletme | Cihaz periyodik çeker (gecikme = çekme aralığı) | Push; anlık |
| ESP32 desteği | HTTPClient hazır | PubSubClient gibi kütüphaneler hazır |
| Ağ/enerji verimliliği | Her istekte HTTP başlıkları | Hafif, kalıcı bağlantı; pil ile çalışan cihazlar için daha iyi |
| Hata ayıklama | curl ve Swagger ile kolay | Ek araç (mosquitto_sub) gerekir |
| Doğrulama ve hata dönüşü | HTTP status ile anında | Publish'te yanıt yok; hata backend log'unda kalır |
| 3 sınıf için uygunluk | Fazlasıyla yeterli | Gerekenin ötesinde |

Sonuç: MQTT ilk sürüm için gerekli değil [Öneri]. 10 saniyelik çekme aralığı, ışık ve klima için kabul edilebilir bir gecikme. MQTT, Faz 8'de şu durumlardan biri gerçekleşirse eklenir: cihaz sayısı artar, anlık komut gerekir veya hocalarınız MQTT kullanımını projenin öğrenme hedefi olarak bekler. Eklendiğinde backend içinde bir mqtt_bridge (örn. aiomqtt ile) mesajları aynı IngestionService'e iletir; çekirdek kod değişmez.

Önerilen topic yapısı [Gelecek]: smartcampus/{classroom}/{sensor_code}/reading, smartcampus/{classroom}/{device_code}/set, smartcampus/{classroom}/{device_code}/state.

## 7. Otomasyon ve Karar Motoru

Karar motoru deterministik, kural tabanlı ve saf bir fonksiyondur: aynı girdi her zaman aynı kararı verir [Onaylı ilke, Öneri tasarım]. Kuralların mantığı Python kodunda, ayarları (açık/kapalı, öncelik, eşikler) automation_rules tablosundadır. Kendi kural dilinizi (DSL) yazmayı önermiyorum; 6-7 kural için gereksiz bir proje-içinde-proje olur.

### 7.1 Değerlendirme hattı (pipeline)
1.  Tetik: Zamanlayıcı her 15 saniyede bir tüm sınıfları; doluluk değiştiğinde ise ilgili sınıfı hemen değerlendirir.
2.  Snapshot: SnapshotBuilder, sınıf için tek bir RoomSnapshot nesnesi oluşturur: doluluk durumu ve son hareket zamanı, son okumalar ve tazelikleri, aktif ders, aktif override'lar, cihaz durumları ve son değişim zamanları.
3.  Değerlendirme: Her kural snapshot'a bakar ve cihaz başına bir "öneri aksiyon" döner (veya hiçbir şey).
4.  Çatışma çözümü: Aynı cihaz için birden fazla kural konuşursa en yüksek öncelikli kazanır.
5.  Guard'lar: Override var mı? Cihaz zaten o durumda mı? Minimum geçiş süresi doldu mu? Veri taze mi?
6.  Uygulama ve kayıt: Geçen aksiyon DeviceCommandGateway'e iletilir; karar automation_decisions'a, durum değişikliği device_state_history'ye aynı transaction'da yazılır.

Adım 3 ve 4 saf fonksiyondur (DB yok); 2 ve 6 DB ile konuşur. Bu ayrım, motorun %100 unit test edilebilmesini sağlar.

### 7.2 Doluluk tespiti ve belirsizlik

Hareket sensörü (PIR) "burada kimse yok" diyemez; sadece "son X dakikada hareket görmedim" diyebilir. Bu yüzden doluluk asimetrik tespit edilir:
- Dolu'ya geçiş hızlıdır: tek bir hareket olayı yeterli. Yanlış "dolu" demenin maliyeti düşüktür (birkaç dakika fazladan ışık).
- Boş'a geçiş yavaştır: vacancy_timeout boyunca (örn. 10 dk) hiç hareket yoksa. Ders saatindeyken bu süre uzar (örn. 15 dk), çünkü sınavda oturan öğrenciler az hareket eder. Yanlış "boş" demenin maliyeti yüksektir (ders ortasında karanlık).
- Bilinmiyor durumu: Hareket sensöründen stale_after_s süresince veri gelmezse doluluk unknown olur. Sensör susmuşken "boş" sonucuna varmak, en tehlikeli hatadır.

Metafor: oda kapısındaki güvenlik görevlisi biri girdiğinde hemen "içeride biri var" der, ama "içeride kimse kalmadı" demek için bir süre bekler. Telsizi bozulursa da "bilmiyorum" der, tahmin yürütmez.

Bu belgede geçen tüm süre ve eşik değerleri başlangıç örnekleridir; automation_rules.params'ta tutulur ve deneyle ayarlanır.

### 7.3 Öncelik katmanları

| Öncelik | Katman | Ne yapar | Örnek |
|---|---|---|---|
| 1 | Cihaz güvenliği | Hiçbir kural bunu geçemez | Klima için minimum geçiş süresi: kapandıktan sonra min_toggle_interval_s dolmadan tekrar açılmaz |
| 2 | Manuel override | Süresi bitene kadar otomasyon o cihaza dokunmaz | Öğretmen ders sonrası ışığı 30 dk açık tutar |
| 3 | Veri kalitesi | Eski veriyle aksiyon alma | Doluluk unknown ise aşağıdaki politika tablosu uygulanır |
| 4 | Enerji kuralları | Boş sınıfta kapat | R01, R02, R03, R07 |
| 5 | Konfor kuralları | Dolu sınıfta aç | R05, R06 |

### 7.4 Başlangıç kural seti

| Kod | Koşul | Aksiyon | Parametreler (örnek) |
|---|---|---|---|
| R01_VACANT_LIGHTS_OFF | Doluluk vacant | Işıkları kapat | vacancy_timeout_min: 10 |
| R02_VACANT_AC_OFF | Doluluk vacant | Klimayı kapat | vacancy_timeout_min: 10 |
| R03_SCHEDULED_NO_SHOW | Ders başladı, başlangıçtan beri hiç hareket yok ve bekleme süresi doldu | Işık ve klimayı kapalı tut / kapat | no_show_grace_min: 15 |
| R05_OCCUPIED_LIGHTS | Doluluk occupied ve lux < alt eşik; lux > üst eşik ise kapat (hysteresis) | Işıkları aç / kapat | lux_on_below: 300, lux_off_above: 500 |
| R06_OCCUPIED_AC_COMFORT | Doluluk occupied; sıcaklık > üst eşik ise aç, < alt eşik ise kapat (hysteresis) | Klimayı aç / kapat | on_above_c: 26, off_below_c: 23 |
| R07_AFTER_HOURS_OFF | Ders yok ve doluluk vacant | Tüm cihazları kapat | (R01/R02'den daha kısa bekleme) |

R04 numarası bilerek boş bırakıldı: ders öncesi ön soğutma (pre-cooling) [Gelecek].

### 7.5 Örnek senaryo: 14:00-17:00 dersi planlı, sınıf boş

| Saat | Durum | Motorun kararı | Kayıt |
|---|---|---|---|
| 13:40 | Son hareket; sonra hiç yok | - | - |
| 13:50 | 10 dk hareketsiz: doluluk vacant | R01/R02: zaten kapalı, aksiyon yok | Kayıt yok (durum değişmedi) |
| 14:00 | Ders başladı, sınıf vacant | Ders var ama R05/R06 occupied ister; cihazlar kapalı kalır. R03 bekleme süresi henüz dolmadı | Kayıt yok |
| 14:15 | 15 dk bekleme doldu, hala hareket yok | R03 tetiklenir: keep_off, neden SCHEDULED_BUT_UNOCCUPIED | Tek bir karar kaydı (kayda değer duruma ilk giriş) |
| 14:15-14:30 | Değişiklik yok | Her tick aynı sonuç | Kayıt yok |
| 14:30 | Bir öğrenci giriyor: hareket, occupied | R05: lux 210 < 300, ışığı aç. R06: sıcaklık 24,1, eşiğin altında, klima kapalı kalır | ışık için turn_on kaydı |
| Senaryo B | 14:20'de hareket sensörü susuyor | Doluluk unknown: ders saatinde mevcut durum korunur, hiçbir şey açılmaz veya kapatılmaz | stale_data ile bastırılmış karar kaydı + dashboard uyarısı |

14:15'teki kayıt, ekibin daha önce Gemma ile test ettiği senaryonun ta kendisidir: "klima neden boş sınıfta kapalı kaldı?" sorusunun yanıtı bu kaydın inputs alanından üretilir.

### 7.6 Eksik veri politikası

| Durum | Ders saatinde | Ders dışında |
|---|---|---|
| Doluluk unknown | Mevcut durumu koru (konfor öncelikli) | unknown_timeout (örn. 30 dk) sonra kapat (enerji öncelikli) |
| Sıcaklık verisi eski | R06 çalışmaz; klima mevcut durumunda kalır | R02/R07 yine çalışır (sıcaklığa ihtiyaç duymaz) |
| Işık verisi eski | R05 doluluk varsa ışığı açık tutar | R01 yine çalışır |

### 7.7 Tekrarlayan geçişleri (flapping) önleme
- Hysteresis: Açma ve kapama eşikleri farklıdır (R05, R06). Termostatın çalışma prensibi.
- Minimum geçiş süresi: devices.min_toggle_interval_s; klima için birkaç dakika, lamba için 0 olabilir.
- Asimetrik doluluk zaman aşımı (7.2).
- Edge-triggered loglama: Aynı karar her tick'te yeniden kaydedilmez.

### 7.8 Manuel override

POST /devices/{id}/overrides ile istenen durum ve süre (zorunlu) verilir. Override süresince motor o cihaz için yine değerlendirme yapar, ama aksiyon override_active ile bastırılır ve bu bir kez kaydedilir. Süre dolunca bir sonraki tick normal kurallara döner. Süresiz override yoktur; "unutulmuş override" enerji tasarrufunu sessizce yok ederdi.

### 7.9 Denetim kaydı (audit)

Her kayıt şunu yanıtlayabilmeli: hangi kural, hangi parametrelerle, hangi girdilere bakarak, ne karar verdi ve uygulandı mı? Bunun için rule_id, rule_params, inputs, executed, suppressed_by ve engine_version saklanır. Örnek inputs:

```json
{
  "occupancy_state": "vacant",
  "last_motion_at": "2026-11-18T13:40:05+03:00",
  "active_lecture": { "course_code": "BIL301", "start": "14:00", "end": "17:00" },
  "minutes_since_lecture_start": 15,
  "temperature_c": 24.1,
  "lux": 210,
  "data_fresh": { "motion": true, "temperature": true, "light": true },
  "override_active": false,
  "device_state": "off"
}
```

### 7.10 Otomasyon kararı ve LLM önerisi kesin olarak ayrıdır

|  | Otomasyon kararı | LLM önerisi / açıklaması |
|---|---|---|
| Üreten | Rule engine (Python kodu) | OpenRouter üzerindeki model |
| Deterministik mi | Evet | Hayır |
| Cihazı değiştirebilir mi | Evet | Hayır; koda gateway erişimi verilmez |
| Saklandığı tablo | automation_decisions | llm_interactions |
| Kullanılamazsa | Sistem durur (kritik) | Sistem çalışmaya devam eder, şablon metin gösterilir |
| Önerinin uygulanması | - | Yalnızca bir insan, normal API ile kural parametresini değiştirerek |

### 7.11 Otomasyon karar sequence diyagramı

```mermaid
sequenceDiagram
    autonumber
    participant SCH as Scheduler (15 sn)
    participant SB as SnapshotBuilder
    participant ENG as RuleEngine (saf)
    participant EX as Executor
    participant DB as PostgreSQL
    participant GW as ShadowGateway
    participant API as FastAPI
    participant SIM as Simülatör

    SCH->>SB: build(classroom=B-201, now)
    SB->>DB: son okumalar, doluluk, aktif ders, override, cihaz durumları
    DB-->>SB: satırlar
    SB-->>ENG: RoomSnapshot
    ENG->>ENG: kuralları değerlendir + öncelikle çatışma çöz
    ENG-->>EX: [Decision(AC, keep_off, R03), Decision(Light, keep_off, R03)]
    EX->>EX: guard: override? zaten bu durumda mı? min toggle? veri taze mi?
    alt Durum değişikliği gerekli
        EX->>GW: apply(device, state)
        GW->>DB: devices.desired_state güncelle
        EX->>DB: automation_decisions + device_state_history (tek transaction)
    else Kayda değer duruma ilk giriş
        EX->>DB: automation_decisions (executed = false, keep_off)
    else Değişiklik yok
        EX-->>SCH: kayıt yok
    end
    SIM->>API: GET /devices/desired-state?classroom_code=B-201
    API-->>SIM: desired states
    SIM->>API: POST /ingest/device-states (reported)
    API->>DB: devices.reported_state + device_state_history (reported)
```

## 8. OpenRouter LLM Mimarisi

LLM, backend'in hesapladığı olguları Türkçe'ye çeviren bir anlatıcıdır; hesap yapmaz, karar vermez, cihaza dokunmaz. Bir spor yayını metaforu: istatistik masası (AnalyticsService) sayıları hazırlar, spiker (LLM) bunları anlamlı cümlelere döker. Spiker skor tabelasına kendi sayısını yazamaz.

### 8.1 LLM tek başına yeterli mi?

Hayır, ama ML de gerekmiyor [Öneri]. Projenin akıllı özellikleri üç katmana ayrılır:

| Katman | Ne yapar | Araç | MVP |
|---|---|---|---|
| Kontrol | Cihazı aç/kapat | Rule engine | Evet |
| Sayısal analiz | kWh, boş sınıfta açık kalma süresi, haftalık fark, ders programı kullanım oranı, otomasyonun önlediği tahmini tüketim | SQL aggregate + Python (AnalyticsService) | Evet |
| Dil | Bu sayıları açıklama, rapor ve öneriye dönüştürme | LLM | Evet |
| Tahmin (forecasting) | Gelecek haftanın tüketimi | Basit baseline: geçmiş aynı günün ortalaması | [Gelecek] |
| Optimizasyon | Eşiklerin otomatik ayarı | - | Gerek yok |

Neden LLM sayısal analizi yapmamalı: LLM'ler aritmetiği güvenilir yapmaz, uzun tablolarda satır atlar ve emin olmadığında makul görünen sayı uydurabilir. SQL ise aynı soruya her zaman aynı cevabı verir. Forecasting için de birkaç haftalık simülasyon verisi bir ML modelini eğitmeye yetmez; eğitilse bile simülatörün kendi kurallarını öğrenmiş olur.

### 8.2 FastAPI OpenRouter ile nasıl konuşur?

LLMService -> OpenRouterClient -> httpx.AsyncClient -> POST {OPENROUTER_BASE_URL}/chat/completions. OpenRouter OpenAI uyumlu bir API sunar; Authorization: Bearer <key> başlığıyla çağrılır. Uygulama adını göstermek için opsiyonel HTTP-Referer ve X-Title başlıkları eklenebilir. httpx.AsyncClient uygulama açılışında (lifespan) bir kez oluşturulur ve yeniden kullanılır.

```python
class LLMClient(Protocol):
    async def complete(self, req: LLMRequest) -> LLMResult: ...

# LLMResult: text, used_model, prompt_tokens, completion_tokens, cost_usd,
#            latency_ms, provider_request_id, status, error
```

LLMService yalnızca bu Protocol'ü bilir. Yarın OpenRouter yerine başka bir gateway gerekirse tek bir yeni sınıf yazılır.

### 8.3 Environment variables

```bash
# .env  (git'e girmez; .env.example'da değersiz hali bulunur)
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
LLM_ENABLED=true
LLM_MODEL=google/gemma-4-26b-a4b-it:free
LLM_FALLBACK_MODELS=                # virgülle ayrılmış, opsiyonel
LLM_TIMEOUT_SECONDS=30
LLM_MAX_RETRIES=1
LLM_MAX_OUTPUT_TOKENS=600
LLM_TEMPERATURE=0.2
LLM_DAILY_REQUEST_BUDGET=40          # free limitin altında pay bırakır
LLM_CIRCUIT_FAILURE_THRESHOLD=3
LLM_CIRCUIT_COOLDOWN_SECONDS=300
LLM_APP_TITLE=SmartCampus AI
```

config.py bunları pydantic-settings ile tipli okur. OPENROUTER_API_KEY alanı SecretStr olarak tanımlanır; böylece yanlışlıkla log'a basılırsa ********** görünür. Anahtar yoksa veya LLM_ENABLED=false ise uygulama yine açılır; LLM özellikleri şablon moduna geçer.

### 8.4 Veri toplama ve yapılandırılmış context

Her yetenek için bir ContextBuilder vardır. Context üç kurala uyar:
1.  Yalnızca olgular: Ham sensör satırları gönderilmez; AnalyticsService'in hesapladığı özet metrikler gönderilir. Hem token tasarrufu hem doğruluk.
2.  Her metriğin bir anahtarı vardır: b201.vacant_on_minutes, b201.energy_wh gibi. LLM bulgularını bu anahtarlara referans vererek yazar; doğrulayıcı anahtarları kontrol eder.
3.  Veri kalitesi açıkça yazılır: data_quality bloğu hangi verinin eksik veya tahmini olduğunu söyler. LLM'in boşluğu tahminle doldurması yerine bunu söylemesi istenir.

Prompt şablonları services/llm/prompts/ altında versiyonlu dosyalardır (decision_explanation.v1.txt). prompt_version her kayıtla saklanır; prompt değiştiğinde eski ve yeni sonuçlar karşılaştırılabilir.

### 8.5 LLM ne zaman çağrılır?

| Tetik | Yetenek | Sıklık |
|---|---|---|
| Kullanıcı dashboard'da bir kararın "Neden?" butonuna basar | A. Karar açıklaması | İsteğe bağlı; aynı karar için cache'ten |
| Günlük zamanlayıcı (örn. akşam) + kullanıcı | B. Enerji analizi | Günde 1 (3 sınıf tek çağrıda) |
| Haftalık zamanlayıcı + kullanıcı | C. Öneriler | Haftada 1 |
| Sensör güncellemesi | - | Asla |

Zamanlanmış + kullanıcı tetiklemeli model neden sürekli inference'tan iyi: 5.7'deki tahminle 12 sensör günde 103.680 okuma üretir. Her okumada LLM çağırmak, free modelin günlük limitinin binlerce katı kadar istek demektir. Daha önemlisi, sonucu kimse okumaz: bir açıklama ancak biri sorduğunda değerlidir. Önerilen modelde günlük kullanım: 1 analiz + birkaç öneri + 10-30 açıklama, yani limitin rahatça altında.

Cache: Context'in SHA-256 hash'i (context_hash) hesaplanır. Aynı hash ile başarılı bir kayıt varsa OpenRouter çağrılmaz. Aynı kararı on kişi açsa da tek istek gider.

### 8.6 Yanıt doğrulama

Yanıt dört kapıdan geçer:
1.  JSON parse: Model yanıtı JSON olarak vermeye zorlanır (prompt'ta şema). Free modellerde response_format desteği garanti olmadığı için kod bloğu işaretleri (```json) temizlenip json.loads denenir.
2.  Şema: Pydantic modeli (örn. ExplanationOutput) alanları, tipleri ve uzunluk sınırlarını kontrol eder.
3.  Referans kontrolü: evidence alanlarındaki metrik anahtarları context'te gerçekten var mı?
4.  Sayı kontrolü (grounding): Metindeki tüm sayılar regex ile çıkarılır ve context'teki sayılar kümesiyle (küçük bir tolerans ve yuvarlama ile) karşılaştırılır. Context'te olmayan bir sayı varsa yanıt reddedilir.

Bir kapı geçilemezse en fazla bir kez "şu hatayı düzelt" isteğiyle tekrar denenir (bu da günlük bütçeden düşer); yine olmazsa şablon metne düşülür ve status = validation_failed kaydedilir.

### 8.7 Saklama

Başarılı veya başarısız her deneme llm_interactions'a bir satır olarak yazılır (şema Bölüm 5.3). Saklananlar: context, prompt versiyonu, istenen ve gerçekte kullanılan model, ham ve parse edilmiş yanıt, token'lar, maliyet, süre, durum. Saklanmayanlar: API anahtarı, HTTP başlıkları, tam istek gövdesi (context + prompt versiyonu zaten yeniden üretmeye yeter).

Yan etkisi faydalıdır: bu tablo hazır bir deney kaydıdır. Farklı modelleri aynı context'lerle karşılaştırmak isterseniz (kalite, token, gecikme, doğrulama başarı oranı) veri zaten burada.

### 8.8 Hata yönetimi

| Hata | Davranış | status |
|---|---|---|
| LLM_ENABLED=false veya anahtar yok | Çağrı yapılmaz, şablon döner | disabled |
| Günlük bütçe doldu | Çağrı yapılmaz, şablon döner | budget_exceeded |
| Timeout (LLM_TIMEOUT_SECONDS) | Kullanıcı tetiklemeliyse tekrar yok, şablon döner; zamanlanmış işte bir kez tekrar | timeout |
| HTTP 429 | Hemen tekrar denenmez; fallback model varsa OpenRouter onu dener, yoksa şablon | rate_limited |
| HTTP 5xx / bağlantı hatası | Bir kez kısa bekleme ile tekrar, sonra şablon | http_error |
| HTTP 401/402 | Yapılandırma hatası; log'a ERROR, tekrar yok | http_error |
| Geçersiz JSON / doğrulama | 8.6'daki tek düzeltme denemesi, sonra şablon | validation_failed |

Circuit breaker: Art arda LLM_CIRCUIT_FAILURE_THRESHOLD hata olursa LLM_CIRCUIT_COOLDOWN_SECONDS boyunca hiç çağrı yapılmaz. Bu, bir bellekte tutulan sayaç ve zaman damgasından ibarettir. Metafor: sürekli meşgul çalan bir numarayı her saniye aramak yerine beş dakika sonra tekrar aramak.

Şablon (deterministik) açıklama: Her reason_code için bir Türkçe şablon vardır. Örnek: SCHEDULED_BUT_UNOCCUPIED -> "Klima kapalı tutuldu: BIL301 dersi 14:00'te başladı ancak 15 dakikalık bekleme süresi boyunca sınıfta hareket algılanmadı." Bu metin yalnızca inputs'tan doldurulur; LLM yokken de her karar açıklanabilir. Sistemin "LLM olmadan çalışma" garantisi tam olarak budur.

### 8.9 Token ve maliyet takibi
- OpenRouter yanıtındaki usage alanından prompt_tokens, completion_tokens, total_tokens okunur; istekte usage accounting açıldığında maliyet de döner. Free modelde maliyet 0'dır ama token'lar yine kaydedilir: ücretli modele geçişte maliyeti önceden hesaplamanızı sağlar.
- GET /api/v1/llm/usage günlük istek sayısını, token toplamını, yetenek başına dağılımı ve hata oranını llm_interactions üzerinden hesaplar.
- Günlük bütçe kontrolü aynı tablodan yapılır (bugün kaç success veya başarısız deneme var).

Free model limitleri: OpenRouter'da :free ile biten modeller için limit tokenda değil istekte. Dakikada 20 istek; hesabınıza ömür boyu 10 dolardan az kredi yüklediyseniz günde 50, en az 10 dolar yüklediyseniz günde 1.000 istek. Günde 50 istek demo için yeterli ama sıkı. Testler kotayı tüketmesin diye LLM testlerde mock'lanır. 10 dolarlık kredi yüklemek limiti yükseltir; bu ekibin vereceği bir karar.

### 8.10 Model değiştirme

Model değiştirmek kod değişikliği gerektirmez: LLM_MODEL env değişkeni değiştirilip uygulama yeniden başlatılır. Bunu mümkün kılanlar:
- Prompt'lar modele özgü sözdizimi kullanmaz; çıktı biçimini doğrulayıcı garanti eder, model değil.
- LLMClient Protocol'ü gateway'i soyutlar.
- OpenRouter'ın models parametresi ile fallback listesi verilebilir: birincil modelin sağlayıcıları kapalı, rate-limited veya moderasyon nedeniyle yanıt vermezse OpenRouter sıradaki modeli dener. Yanıttaki model alanı gerçekte hangi modelin kullanıldığını söyler; bu değer used_model'e yazılır.

### 8.11 Üç başlangıç yeteneği

|  | A. Karar açıklaması | B. Enerji analizi | C. Öneriler |
|---|---|---|---|
| Soru | Bu otomasyon aksiyonu neden oldu? | Hangi sınıfta, nerede verimsizlik var? | Ne değiştirilirse tasarruf olur? |
| Tetik | Kullanıcı ("Neden?") | Günlük + kullanıcı | Haftalık + kullanıcı |
| Context | automation_decisions satırı: kural, parametreler, inputs | AnalyticsService metrikleri: sınıf başına kWh (kaynak etiketiyle), boş sınıfta açık kalma dakikası, önceki döneme göre fark, en büyük 5 israf olayı | B'deki metrikler + mevcut kural parametreleri + ders programı kullanım oranı |
| Çıktı şeması | summary, reasons[], data_gaps[] | headline, findings[] (her biri classroom, text, evidence[]), data_quality_notes[] | recommendations[] (her biri title, rationale, evidence[], change_type: rule_param / schedule / behavior / hardware) |
| LLM yokken | Deterministik şablon | Metrik tablosu anlatımsız gösterilir | "Öneri üretilemedi" mesajı |
| Otomatik uygulanır mı? | - | - | Hayır. Bir insan onaylayıp kural parametresini normal API ile değiştirir |

### 8.12 Örnek JSON yapıları

Aşağıdaki token sayıları ve metinler biçimi göstermek için uydurulmuş örnek değerlerdir.

1) Backend -> OpenRouter isteği (karar açıklaması):

```json
{
  "model": "google/gemma-4-26b-a4b-it:free",
  "models": ["<LLM_FALLBACK_MODELS içindeki model>"],
  "temperature": 0.2,
  "max_tokens": 600,
  "usage": { "include": true },
  "messages": [
    {
      "role": "system",
      "content": "Sen SmartCampus AI'ın açıklama asistanısın. Yalnızca CONTEXT içindeki bilgileri kullan. Yeni sayı üretme, hesaplama yapma. Bilgi eksikse data_gaps alanına yaz. Yanıtı yalnızca şu JSON biçiminde ver: {\"summary\": string, \"reasons\": [string], \"data_gaps\": [string]}"
    },
    {
      "role": "user",
      "content": "CONTEXT:\n{\"classroom\": \"B-201\", \"device\": \"Klima (B201-AC-1)\", \"action\": \"keep_off\", \"reason_code\": \"SCHEDULED_BUT_UNOCCUPIED\", \"rule\": \"R03_SCHEDULED_NO_SHOW\", \"active_lecture\": \"BIL301 14:00-17:00\", \"no_show_grace_min\": 15, \"minutes_since_last_motion\": 35, \"temperature_c\": 24.1, \"override_active\": false}\n\nGÖREV: Bu kararı bir öğretim üyesine 2-3 cümleyle Türkçe açıkla."
    }
  ]
}
```

models alanının tam biçimini (birincil modelin bu listeye dahil edilip edilmeyeceği) uygulama sırasında OpenRouter'ın güncel model fallback dokümanından doğrulayın.

2) OpenRouter yanıtı (kısaltılmış):

```json
{
  "id": "gen-xxxxxxxx",
  "model": "google/gemma-4-26b-a4b-it:free",
  "choices": [
    {
      "message": {
        "role": "assistant",
        "content": "{\"summary\": \"B-201'deki klima kapalı tutuldu çünkü BIL301 dersi planlı olmasına rağmen sınıfta kimse algılanmadı.\", \"reasons\": [\"Ders 14:00'te başladı ve 15 dakikalık bekleme süresi doldu.\", \"Son hareket 35 dakika önce algılandı.\", \"Sınıf sıcaklığı 24.1 °C olduğu için konfor riski yok.\"], \"data_gaps\": []}"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": { "prompt_tokens": 412, "completion_tokens": 118, "total_tokens": 530, "cost": 0 }
```

}

Doğrulayıcı burada 14, 15, 35 ve 24.1 sayılarını bulur; hepsi context'te var (14:00 ders saatinden), yanıt geçer. Model "yaklaşık 2 kWh tasarruf edildi" gibi context'te olmayan bir sayı yazsaydı yanıt reddedilirdi.

3) SmartCampus API yanıtı (dashboard'a dönen):

```http
POST /api/v1/llm/explanations
{ "decision_id": 4812 }

200 OK
{
  "decision_id": 4812,
  "output_source": "llm",
  "model": "google/gemma-4-26b-a4b-it:free",
  "explanation": {
    "summary": "B-201'deki klima kapalı tutuldu çünkü BIL301 dersi planlı olmasına rağmen sınıfta kimse algılanmadı.",
    "reasons": ["..."],
    "data_gaps": []
  },
  "validation": "passed",
  "cached": false,
  "interaction_id": 991
}
```

LLM kullanılamadığında aynı endpoint yine 200 OK döner; yalnızca "output_source": "template" ve "model": null olur. Dashboard bunu "Otomatik açıklama (AI şu an kullanılamıyor)" etiketiyle gösterir.

### 8.13 LLM'in sınırları ve uydurma istatistiği önleme

| Sınır | Proje için riski | Önlem |
|---|---|---|
| Aritmetik güvenilmez | Yanlış toplam, yüzde | Tüm sayıları backend hesaplar; prompt hesaplamayı yasaklar |
| Sayı uydurma | "%30 tasarruf" gibi kaynaksız iddia | Sayı grounding kontrolü + evidence anahtar kontrolü |
| Eksik veriyi doldurma | Sensör sustuğunda "sınıf boştu" iddiası | Context'te data_quality; çıktıda zorunlu data_gaps alanı |
| Nedensellik abartma | "Klima açık kaldığı için fatura arttı" | Prompt: korelasyonu neden olarak sunma; öneriler insan onayından geçer |
| Tahmini ile ölçüleni karıştırma | Tahmini kWh'yi ölçüm gibi sunma | Context'teki her enerji metriği source etiketi taşır; prompt bunu metinde belirtmesini ister |
| Prompt injection | Kullanıcının yazdığı override reason metni talimat içerebilir | Serbest metin context'te veri olarak işaretlenir ve kısaltılır; LLM'in aracı veya yazma yetkisi olmadığı için etki açıklama metniyle sınırlı kalır |
| Free model değişkenliği | Model listeden kalkabilir, kalite değişebilir | Env ile model, fallback listesi, şablon yedek |

### 8.14 OpenRouter LLM entegrasyon sequence diyagramı

```mermaid
sequenceDiagram
    autonumber
    actor U as Kullanıcı (Dashboard)
    participant API as FastAPI /llm/explanations
    participant LS as LLMService
    participant CB as ContextBuilder
    participant DB as PostgreSQL
    participant OR as OpenRouter

    U->>API: POST {decision_id: 4812}
    API->>LS: explain_decision(4812)
    LS->>CB: build(decision_id)
    CB->>DB: karar + inputs + kural + sınıf
    DB-->>CB: satırlar
    CB-->>LS: context JSON + prompt v1 + context_hash
    LS->>DB: aynı context_hash ile başarılı kayıt var mı?
    alt Cache hit
        DB-->>LS: önceki yanıt
    else Cache miss
        LS->>LS: LLM_ENABLED, günlük bütçe, circuit breaker kontrolü
        alt Çağrı yapılabilir
            LS->>OR: POST /chat/completions (timeout 30 sn)
            alt 200 OK
                OR-->>LS: content + usage + model
                LS->>LS: JSON parse, Pydantic, evidence ve sayı kontrolü
                alt Doğrulama geçti
                    LS->>DB: llm_interactions (success)
                else Doğrulama başarısız
                    LS->>LS: deterministik şablon
                    LS->>DB: llm_interactions (validation_failed)
                end
            else Timeout / 429 / 5xx
                LS->>LS: deterministik şablon
                LS->>DB: llm_interactions (timeout / rate_limited / http_error)
            end
        else Kapalı / bütçe doldu / circuit açık
            LS->>LS: deterministik şablon
            LS->>DB: llm_interactions (disabled / budget_exceeded)
        end
    end
    LS-->>API: açıklama (output_source = llm veya template)
    API-->>U: 200 OK JSON
```

## 9. API Tasarımı

Tüm endpoint'ler /api/v1 altındadır ve FastAPI'nin ürettiği OpenAPI dokümanı (/docs) sözleşmenin tek kaynağıdır [Öneri]. "MVP" sütunu: Evet = ilk demo için şart, Faz N = o fazda gelir, Sonra = MVP sonrası.

Ortak kurallar: Zaman aralığı sorguları from ve to (ISO 8601) ile; liste endpoint'leri limit (varsayılan 100, üst sınır 1000) ile. Hatalar FastAPI'nin standart {"detail": ...} biçimindedir: 404 bulunamadı, 409 çakışma (örn. çakışan ders), 422 doğrulama.

### 9.1 Classroom management

| Method | Path | Amacı | MVP |
|---|---|---|---|
| GET | /classrooms | Sınıfları listele | Evet |
| POST | /classrooms | Sınıf oluştur | Evet |
| GET | /classrooms/{id} | Sınıf detayı | Evet |
| GET | /classrooms/{id}/status | Anlık durum: doluluk, aktif ders, son okumalar, cihaz durumları, uyarılar | Evet |
| PATCH | /classrooms/{id} | Güncelle | Sonra |
| DELETE | /classrooms/{id} | Pasife al (is_active = false; geçmiş korunur) | Sonra |

```http
GET /api/v1/classrooms/1/status

200 OK
{
  "classroom": { "id": 1, "code": "B-201", "name": "Bilgisayar Lab 1" },
  "occupancy": { "state": "vacant", "since": "2026-11-18T13:50:05+03:00", "last_motion_at": "2026-11-18T13:40:05+03:00" },
  "active_lecture": { "course_code": "BIL301", "start": "14:00", "end": "17:00" },
  "readings": {
    "temperature_c": { "value": 24.1, "at": "2026-11-18T14:15:00+03:00", "fresh": true },
    "lux": { "value": 210, "at": "2026-11-18T14:15:00+03:00", "fresh": true }
  },
  "devices": [
    { "id": 3, "code": "B201-AC-1", "type": "ac", "desired_state": "off", "reported_state": "off", "override": null },
    { "id": 4, "code": "B201-LIGHT-1", "type": "light", "desired_state": "off", "reported_state": "off", "override": null }
  ],
  "warnings": []
}
```

### 9.2 Device management

| Method | Path | Amacı | MVP |
|---|---|---|---|
| GET | /devices?classroom_id= | Cihazları listele | Evet |
| POST | /devices | Cihaz oluştur | Evet |
| GET | /devices/{id} | Cihaz detayı | Evet |
| PATCH | /devices/{id} | Ayarlar (örn. automation_enabled, min_toggle_interval_s) | Sonra |
| GET | /devices/{id}/history?from=&to=&kind= | Durum geçmişi | Evet |
| POST | /devices/{id}/overrides | Süreli manuel override | Evet |
| DELETE | /devices/{id}/overrides/active | Aktif override'ı iptal et | Evet |
| GET | /devices/desired-state?classroom_code= | Simülatör/ESP32'nin çektiği komutlar (cihaz anahtarıyla) | Evet |

```http
POST /api/v1/devices/4/overrides
{ "state": "on", "duration_minutes": 30, "reason": "Ders sonrası proje çalışması", "created_by": "dr.yilmaz" }

201 Created
{ "id": 17, "device_id": 4, "state": "on", "starts_at": "2026-11-18T17:02:00+03:00", "expires_at": "2026-11-18T17:32:00+03:00" }
```

### 9.3 Sensor readings ve ingestion

| Method | Path | Amacı | MVP |
|---|---|---|---|
| GET | /sensors?classroom_id= | Sensörleri listele | Evet |
| POST | /sensors | Sensör oluştur | Evet |
| GET | /sensors/{id}/readings?from=&to=&limit= | Okuma geçmişi (grafik için) | Evet |
| POST | /ingest/readings | Okuma paketi al (Bölüm 6.3) | Evet |
| POST | /ingest/device-states | Cihaz durum raporu al | Evet |

### 9.4 Schedule management

| Method | Path | Amacı | MVP |
|---|---|---|---|
| GET | /schedules?classroom_id= | Programı listele | Evet |
| POST | /schedules | Ders ekle (çakışma varsa 409) | Evet |
| PUT | /schedules/{id} | Dersi güncelle | Sonra |
| DELETE | /schedules/{id} | Dersi sil (demo temizliği için de gerekli) | Evet |

```http
POST /api/v1/schedules
{ "classroom_id": 1, "course_code": "BIL301", "day_of_week": 3, "start_time": "14:00", "end_time": "17:00", "valid_from": "2026-09-21", "valid_to": "2027-01-15" }
```

### 9.5 Energy consumption

| Method | Path | Amacı | MVP |
|---|---|---|---|
| GET | /energy?classroom_id=&from=&to=&granularity=hour\|day&source=best\|measured\|estimated | Zaman serisi | Evet |
| GET | /energy/summary?from=&to= | Sınıf başına toplam, boş sınıfta açık kalma dakikası, önceki dönemle fark | Faz 6 |

```http
GET /api/v1/energy?classroom_id=1&from=2026-11-17&to=2026-11-18&granularity=day&source=best

200 OK
{
  "classroom_id": 1,
  "unit": "Wh",
  "points": [
    { "period_start": "2026-11-17T00:00:00+03:00", "energy_wh": 8420.5, "source": "estimated" }
  ]
}
```

source=best her cihaz-saat için measured varsa onu, yoksa estimated'ı seçer ve her noktada hangisinin kullanıldığını döner (5.5).

### 9.6 Automation decisions ve kurallar

| Method | Path | Amacı | MVP |
|---|---|---|---|
| GET | /automation/decisions?classroom_id=&device_id=&from=&to=&executed= | Karar kayıtları | Evet |
| GET | /automation/decisions/{id} | Tek karar, inputs dahil | Evet |
| GET | /automation/rules | Kurallar ve parametreleri | Evet |
| PATCH | /automation/rules/{id} | Aç/kapat, öncelik, parametre (örn. demo profili) | Faz 5 |
| POST | /automation/evaluate/{classroom_id} | Tick'i beklemeden değerlendir (demo ve hata ayıklama) | Faz 5 |

### 9.7 LLM explanations ve reports

| Method | Path | Amacı | MVP |
|---|---|---|---|
| POST | /llm/explanations | Karar açıklaması ({"decision_id": ...}) | Faz 6 |
| POST | /llm/energy-analysis | Enerji analizi ({"from", "to", "classroom_ids"}) | Faz 6 |
| POST | /llm/recommendations | Öneriler ({"from", "to"}) | Faz 6 |
| GET | /llm/reports?capability=&limit= | Saklanmış analiz ve öneriler (zamanlanmış olanlar dahil) | Faz 6 |
| GET | /llm/usage?from=&to= | İstek, token, hata oranı özeti | Faz 6 |

LLM endpoint'leri senkron yanıt verir (en fazla LLM_TIMEOUT_SECONDS). Bu bilinçli bir tradeoff: zamanlanmış raporlar önceden üretildiği için dashboard onları GET /llm/reports'tan anında okur; senkron bekleme yalnızca "Neden?" butonunda yaşanır.

### 9.8 Sistem ve WebSocket

| Method | Path | Amacı | MVP |
|---|---|---|---|
| GET | /health | DB bağlantısı, scheduler çalışıyor mu, LLM durumu (enabled, circuit) | Evet |
| WS | /ws/live | Canlı olaylar: occupancy.changed, device.state_changed, decision.made, reading.summary (sınıf başına seyreltilmiş) | Faz 7 |

WebSocket mesajı örneği: {"type": "decision.made", "classroom_id": 1, "decision_id": 4812, "action": "keep_off", "reason_code": "SCHEDULED_BUT_UNOCCUPIED"}. WebSocket gelene kadar dashboard /classrooms/{id}/status'u 5 saniyede bir yoklayarak çalışabilir.

### 9.9 MVP için şart olan endpoint'ler

Demo akışını taşıyan minimum küme: POST /ingest/readings, POST /ingest/device-states, GET /devices/desired-state, GET /classrooms/{id}/status, GET /automation/decisions, POST /schedules, POST /devices/{id}/overrides, GET /energy, POST /llm/explanations, GET /health. Geri kalan CRUD endpoint'leri seed script'i olduğu sürece ilk demoda zorunlu değil ama kolayca eklenir.

## 10. Güvenlik ve Güvenilirlik

Bir okul projesi için hedef "kurumsal güvenlik" değil; secret'ların sızmaması, sahte verinin sisteme girmemesi ve bir bileşen çöktüğünde diğerlerinin çalışmaya devam etmesi.

### 10.1 Güvenlik

| Konu | MVP önlemi | İleride [Gelecek] |
|---|---|---|
| OpenRouter anahtarı | Yalnızca backend env'inde; SecretStr; log'larda Authorization başlığı maskelenir; DB'ye yazılmaz; frontend'e asla gönderilmez | Anahtarı düzenli yenileme; OpenRouter'da anahtar başına kredi limiti |
| Git | .env .gitignore'da; .env.example değersiz; ilk commit'ten önce kontrol | Pre-commit secret taraması |
| Ingestion | X-Device-Key başlığında paylaşılan INGEST_API_KEY | Cihaz başına anahtar (DB'de hash'li) |
| Yönetim endpoint'leri | Tek bir ADMIN_API_KEY (dashboard tarafında env'den) | Kullanıcı tablosu, JWT, roller |
| Girdi doğrulama | Pydantic aralık ve uzunluk sınırları; paket başına en fazla N okuma; gelecekten gelen zaman reddi | - |
| CORS | Yalnızca dashboard origin'i | - |
| LLM | Serbest metin context'te veri olarak işaretlenir; LLM'in yazma yetkisi yok (Bölüm 8.13) | - |
| Kişisel veri | Doluluk anonim (hareket var/yok); kamera veya kimlik verisi yok | Kamera tabanlı sayma eklenirse KVKK değerlendirmesi gerekir |
| Fiziksel güvenlik (Faz 8) | Maket üzerinde LED, küçük fan gibi düşük gerilimli temsilciler | Şebeke gerilimiyle (220 V) röle kontrolü yalnızca yetkin gözetiminde |

### 10.2 Güvenilirlik
- LLM opsiyoneldir: LLM_ENABLED, timeout, circuit breaker, günlük bütçe ve deterministik şablonlar (Bölüm 8.8). OpenRouter tamamen erişilemez olsa bile kontrol ve dashboard etkilenmez.
- Idempotent ingestion: Aynı paket iki kez gelirse UNIQUE (sensor_id, measured_at) tekrarı engeller. Simülatör ve ESP32 ağ hatasında güvenle tekrar gönderebilir.
- Eski veriyle aksiyon yok: Rule engine stale_after_s aşılmış veriyle karar vermez (Bölüm 7.6).
- Tek worker kısıtı: Scheduler ve WebSocket yayını süreç içinde çalıştığı için uvicorn tek worker ile çalıştırılır. İki worker olsaydı her kural iki kez değerlendirilir ve kararlar çift kaydedilirdi. 3 sınıf için tek worker fazlasıyla yeterli. Ölçek gerekirse çözüm PostgreSQL advisory lock ile tek lider seçmek [Gelecek].
- Transaction sınırları: Karar kaydı, durum geçmişi ve devices önbelleği aynı transaction'da yazılır; yarım kalmış kayıt oluşmaz.
- Yeniden başlatma: Durum bellekte değil DB'de tutulduğu için backend yeniden başladığında ilk tick her şeyi DB'den yeniden kurar. Bellekte kalan tek şey circuit breaker sayacıdır ve sıfırlanması zararsızdır.
- Gözlemlenebilirlik: Yapılandırılmış log (JSON) ve her log satırında varsa classroom_id, decision_id, interaction_id. GET /health DB, scheduler ve LLM durumunu döner.
- Yedekleme: PostgreSQL verisi Docker volume'da; demo öncesi pg_dump ile yedek.

## 11. MVP Kapsamı

MVP = Faz 1-6 eksiksiz + Faz 7'nin sade bir dashboard'u [Öneri]. Donanım (Faz 8) MVP dışındadır; ama mimari onu MVP'den sonra kod değişikliği gerektirmeden kabul edecek şekilde hazırdır.

| MVP'de var | MVP'de yok |
|---|---|
| Seed ile 3 sınıf, her birinde ışık + klima + 3-4 sensör | MQTT ve Mosquitto |
| REST ingestion + idempotency + veri kalitesi işaretleme | Fiziksel ESP32 / Arduino |
| 4 senaryolu simülatör (Bölüm 6.1) | Kullanıcı hesapları, roller, JWT |
| Doluluk tespiti (asimetrik, unknown durumu dahil) | Forecasting ve ML |
| Rule engine: R01-R03, R05-R07 + override + guard'lar | Tatil ve ders iptali gibi program istisnaları |
| Edge-triggered karar kaydı | Ön soğutma (R04) |
| Saatlik tahmini enerji (estimated) | Ölçülen enerji (measured; güç sensörü gerektirir) |
| LLM: A, B, C yetenekleri; cache, bütçe, şablon fallback | Partitioning, çoklu worker |
| Dashboard: 3 sınıfın canlı durumu, karar listesi + "Neden?" butonu, günlük enerji grafiği, son LLM raporu | Mobil uygulama, bildirimler |

#### Demo senaryosu (MVP'nin "bitti" tanımı)
1.  docker compose up ile sistem kalkar; /health yeşil.
2.  Demo script'i B-201 için 2 dk sonra başlayan bir ders oluşturur ve demo kural profilini yükler.
3.  Simülatör B-201'de no_show, B-202'de normal_lecture, B-203'te forgotten_lights senaryosunu çalıştırır.
4.  Dashboard'da: B-201 cihazları kapalı kalır ve SCHEDULED_BUT_UNOCCUPIED kararı görünür; B-202'de ışık ve klima açılır; B-203'te ders bitince ışıklar kapanır.
5.  B-201 kararında "Neden?" butonuna basılır; Türkçe LLM açıklaması gelir.
6.  LLM_ENABLED=false ile yeniden başlatılır; aynı buton şablon açıklama gösterir, otomasyon aynen çalışır.
7.  B-202'de ışığa override verilir; süresi dolunca otomasyon kontrolü geri alır.
8.  Enerji analizi raporu çağrılır; rapordaki her sayı dashboard'daki metriklerle eşleşir.

Altıncı adım, "sistem LLM olmadan çalışır" onaylı kararının canlı kanıtıdır; jüri sunumunda göstermeye değer.

## 12. Geliştirme Yol Haritası

Fazlar sıralıdır ama tamamen seri değildir: Faz 3 bittikten sonra dashboard (Faz 7) salt okunur ekranlarla paralel başlayabilir. Süre tahmini verilmemiştir; her faz kabul kriterleri sağlanınca biter.

```mermaid
flowchart LR
    F1["Faz 1<br/>Proje yapısı ve backend temeli"] --> F2["Faz 2<br/>PostgreSQL + Alembic"]
    F2 --> F3["Faz 3<br/>Classroom / Device / Sensor API"]
    F3 --> F4["Faz 4<br/>Simülatör + ingestion + tahmini enerji"]
    F4 --> F5["Faz 5<br/>Rule engine + karar kaydı"]
    F5 --> F6["Faz 6<br/>OpenRouter LLM"]
    F3 -. "salt okunur ekranlar" .-> F7["Faz 7<br/>Dashboard + canlı izleme"]
    F5 --> F7
    F6 --> F7
    F5 --> F8["Faz 8<br/>Fiziksel donanım"]
    F7 --> MVP{{"MVP demo"}}
    F6 --> MVP
```

### Faz 1: Proje yapısı ve backend temeli
- Deliverables: Bölüm 4.3'teki klasör iskeleti; config.py (pydantic-settings); GET /health; Dockerfile ve docker-compose.yml (api + db); pyproject.toml; ruff/format ayarı; .env.example; README'de çalıştırma adımları.
- Bağımlılık: Yok.
- Kabul kriterleri: docker compose up ile api ve db kalkar; /health DB bağlantısını doğrular; .env olmadan uygulama anlaşılır bir hata ile durur; pytest boş da olsa çalışır.
- Test: /health için bir integration testi; config için eksik env testi.

### Faz 2: PostgreSQL veritabanı ve migration'lar
- Deliverables: 12 tablonun SQLAlchemy modelleri; ilk Alembic migration'ı; scripts/seed.py (3 sınıf, cihazlar, sensörler, kurallar); test veritabanı fixture'ı.
- Bağımlılık: Faz 1.
- Kabul kriterleri: Boş veritabanında alembic upgrade head tüm tabloları oluşturur, alembic downgrade base geri alır; seed iki kez çalıştırılınca kopya üretmez; CHECK ve UNIQUE constraint'ler test ile doğrulanır.
- Test: Geçersiz device_type ve çift measured_at eklemenin reddedildiği constraint testleri; migration up/down testi.

### Faz 3: Classroom, device ve sensor API'leri
- Deliverables: Schemas, repositories, services ve router'lar: classrooms, devices, sensors, schedules; GET /classrooms/{id}/status'un ilk sürümü.
- Bağımlılık: Faz 2.
- Kabul kriterleri: Bölüm 9'da "Evet" işaretli CRUD endpoint'leri Swagger'dan çalışır; 404, 409 ve 422 doğru döner; router'larda SQL veya repository importu yoktur.
- Test: Her router için integration testleri (gerçek test PostgreSQL); çakışan ders için 409 testi.

### Faz 4: Sensör simülasyonu ve veri alımı
- Deliverables: IngestionService ve /ingest/* endpoint'leri; GET /devices/desired-state; simülatör (oda modeli + 4 senaryo); OccupancyService ve occupancy_periods; EnergyService ile saatlik tahmini enerji job'ı; EventBus.
- Bağımlılık: Faz 3.
- Kabul kriterleri: Simülatör 3 sınıf için kesintisiz veri gönderir; aynı paket tekrar gelince kopya oluşmaz; aralık dışı değer out_of_range işaretlenir; sensör susunca doluluk unknown olur; bilinen bir açık kalma süresi için enerji elle hesaplananla eşleşir (örn. 1.200 W, 45 dk = 900 Wh).
- Test: Ingestion unit ve integration testleri; doluluk geçişleri için zamanı enjekte edilen unit testler; enerji hesabı için saat sınırını geçen aralık testi.

### Faz 5: Otomasyon kuralları ve karar kaydı
- Deliverables: SnapshotBuilder, saf RuleEngine, Executor, ShadowGateway; R01-R03, R05-R07; override endpoint'leri; edge-triggered automation_decisions kaydı; scheduler tick'i; demo kural profili.
- Bağımlılık: Faz 4.
- Kabul kriterleri: no_show senaryosunda cihazlar kapalı kalır ve tam olarak bir SCHEDULED_BUT_UNOCCUPIED kaydı oluşur; override süresince aksiyon bastırılır ve süre bitince kontrol geri gelir; eşik etrafında salınan sıcaklıkta klima dakikada bir açılıp kapanmaz; simülatör desired state'i uygulayıp raporlar.
- Test: Kural motoru için tablo tabanlı (parametrize) unit testler: her satır bir snapshot ve beklenen karar; flapping testi; uçtan uca bir senaryo testi.

### Faz 6: OpenRouter LLM entegrasyonu
- Deliverables: OpenRouterClient, LLMService, ContextBuilder'lar, versiyonlu prompt'lar, doğrulayıcılar, şablon fallback, circuit breaker, bütçe, cache; AnalyticsService; /llm/* endpoint'leri; günlük ve haftalık zamanlanmış raporlar.
- Bağımlılık: Faz 5 (açıklanacak kararlar ve enerji verisi).
- Kabul kriterleri: Geçerli anahtarla Türkçe açıklama gelir; anahtar silinince veya LLM_ENABLED=false iken aynı endpoint 200 ve şablon döner; context'te olmayan bir sayı içeren yanıt reddedilir; her çağrı token'larla kaydedilir; API anahtarı DB'de ve log'larda geçmez.
- Test: respx ile mock'lanmış OpenRouter: başarı, timeout, 429, 500, bozuk JSON, uydurma sayı senaryoları; grounding doğrulayıcısı için unit testler; gerçek API'ye giden tek bir manuel "smoke" testi (CI'da çalışmaz).

### Faz 7: Dashboard ve gerçek zamanlı izleme
- Deliverables: React + TS (Vite) uygulaması; sınıf kartları, karar listesi ve "Neden?" butonu, enerji grafiği (tahmini etiketiyle), LLM rapor görünümü; /ws/live (ya da ilk aşamada polling); OpenAPI'den üretilmiş TS tipleri.
- Bağımlılık: Faz 3 (salt okunur ekranlar), Faz 5 ve 6 (tam içerik).
- Kabul kriterleri: Demo senaryosunun (Bölüm 11) tamamı dashboard'dan izlenebilir; durum değişikliği birkaç saniye içinde ekrana yansır; LLM kapalıyken arayüz bozulmaz.
- Test: Kritik bileşenler için birkaç component testi; demo senaryosunun elle kontrol listesi.

### Faz 8: Fiziksel donanım entegrasyonu
- Deliverables: ESP32 firmware'i (aynı JSON sözleşmesi, NTP, X-Device-Key); maket üzerinde düşük gerilimli cihaz temsilcileri; gerekirse Mosquitto + mqtt_bridge + MqttGateway; opsiyonel güç sensörü ile measured enerji.
- Bağımlılık: Faz 4 ve 5.
- Kabul kriterleri: Bir sınıf fiziksel, ikisi simüle olarak aynı anda çalışır; backend çekirdeğinde (services/automation) kod değişikliği gerekmez, yalnızca transport/gateway eklenir; varsa measured ve estimated enerji aynı grafikte karşılaştırılır.
- Test: Payload sözleşmesi testleri (ESP32'nin gönderdiği örnek paketler fixture olarak); maket üzerinde senaryo provası.

## 13. Mimari Riskler ve Tradeoff'lar

En büyük iki risk teknik değil: free LLM limitinin demo günü dolması ve kapsamın dashboard cilası veya ML gibi eklemelerle büyümesi. İkisinin de önlemi bu raporda tanımlı.

### 13.1 Riskler

| Risk | Etkisi | Önlem |
|---|---|---|
| Free model limiti (günde 50 istek) veya modelin listeden kalkması | Demo sırasında LLM yanıt vermez | Bütçe, cache, fallback model, şablon; demo öncesi gün testleri mock ile; gerekirse 10 dolarlık kredi ile günlük limit 1.000'e çıkar |
| LLM'in sayı uydurması | Raporun güvenilirliği çöker | Sayıları backend hesaplar; grounding ve evidence kontrolü |
| PIR'in hareketsiz öğrenciyi görmemesi | Ders ortasında ışık kapanır | Asimetrik doluluk, ders saatinde uzun timeout; enerji ile konfor arasındaki denge parametreyle ayarlanır |
| Async/sync karışımı | Sunucunun zaman zaman donması, zor bulunan hatalar | Tek bir model seçmek (Bölüm 2); code review'da kontrol |
| Tahmini enerjinin gerçeği yansıtmaması | Abartılı tasarruf iddiası | Her yerde "tahmini" etiketi; Faz 8'de güç sensörüyle karşılaştırma |
| Simülasyonun gerçeği yansıtmaması | Kurallar simülatörde çalışır, maket üzerinde çalışmaz | Arıza enjeksiyonu ve PIR false negative senaryoları; Faz 8'de eşik ayarı |
| Timezone hataları | Ders saatleri 3 saat kayar | timestamptz + aware datetime + gece yarısını geçen testler |
| Tek worker kısıtı | Ölçeklenemez | 3 sınıf için sorun değil; gerekirse advisory lock |
| Kapsam büyümesi | Faz 6 bitmeden Faz 7 cilasına veya ML'e kaymak | Bölüm 11'deki MVP listesi ve faz kabul kriterleri |
| Donanım güvenliği | Şebeke gerilimiyle çalışma riski | Makette yalnızca düşük gerilim |

### 13.2 Tradeoff'lar

| Karar | Kazanılan | Vazgeçilen |
|---|---|---|
| Modular monolith | Tek deploy, kolay debug, düşük operasyon yükü | Bileşenleri bağımsız ölçekleme |
| REST (MQTT yerine) | Sıfır ek altyapı, kolay test | Anlık komut (10 sn'ye kadar gecikme) |
| Kural mantığı kodda, ayarlar DB'de | Test edilebilir, basit | Yeni kural türü için kod değişikliği |
| Tick + event tetiklemesi | Hem hızlı tepki hem "bir şey olmamasını" yakalama | Saf event-driven tasarımdan biraz daha fazla DB okuması |
| Device shadow (cihaz çeker) | Simülatör ve ESP32 için aynı basit model; cihaz kapalıyken komut kaybolmaz | Push gecikmesi |
| VARCHAR + CHECK (PG ENUM yerine) | Kolay migration | Biraz daha az tip güvenliği |
| Context'i JSONB olarak saklamak | Her LLM yanıtı denetlenebilir ve yeniden üretilebilir | Daha fazla disk (bu ölçekte önemsiz) |
| Edge-triggered karar kaydı | Okunabilir, küçük audit log | "Her tick'te ne düşündü" bilgisi yok |
| Senkron LLM endpoint'i | Basit; job kuyruğu yok | "Neden?" butonunda birkaç saniye bekleme |

### 13.3 Opsiyonel gelecek iyileştirmeler [Gelecek]
- MQTT + Mosquitto + MqttGateway (Faz 8 ihtiyacına göre)
- Güç sensörü ile measured enerji ve tahmin kalibrasyonu
- Program istisnaları (tatil, ders iptali) ve ön soğutma (R04)
- Cihaz başına ingestion anahtarları, kullanıcı hesapları ve roller
- Basit baseline forecasting (geçmiş aynı günün ortalaması)
- Ham okumalar için aylık partitioning veya TimescaleDB
- CO2 veya kişi sayacı ile daha güvenilir doluluk tespiti
- Destekleyen modellerde response_format ile yapılandırılmış çıktı
- Birden fazla worker için advisory lock ile tek lider

#### Kaynaklar
- OpenRouter: Rate limits (free model limitleri)
- OpenRouter: Model fallbacks (models parametresi)
- OpenRouter: Reliability and automatic failover (provider ve model düzeyinde failover)
