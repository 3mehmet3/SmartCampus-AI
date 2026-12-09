# SmartCampus AI — Uygulama Planı (16 Aralık)

9 Ara 2026. Tek doğruluk kaynağı [requirements.md](requirements.md). [architecture.md](architecture.md) ile çeliştiği yerde requirements kazanır; "Kapsam dışı" listesindekiler bu planda yoktur.

İş iki iz (track) halinde yürür. **İz A** varsayılan olarak Mehmet'te, **İz B** Harun'da (requirements'taki "Sorumlu" sütunu). İki kişi izleri serbestçe değiştirebilir. Plan, aynı fazda iki izin aynı dosyaya dokunmamasını garanti eder; kimin hangi izi aldığı önemli değildir.

## 0. Yerleşim ve kurallar

### Saf çekirdeğin yeri: `backend/smartcore/`

Çekirdek, `backend/app/` ile kardeş olan üst düzey bir paket olarak `backend/smartcore/` altında durur. Bu sayede mevcut venv, `pyproject.toml`, ruff ve pytest olduğu gibi kullanılır. Simülatör (`backend/simulator/`) ve backend (`backend/app/`) çekirdeği `app.core.config`'e (yani `DATABASE_URL`'e) dokunmadan aynı şekilde import eder.

| Paket | İçerik | Import edebileceği | Edemeyeceği |
|---|---|---|---|
| `backend/smartcore/` | Doluluk, kural motoru, parametreler, menü, kural değişikliği, metrikler, paylaşılan tipler, maket config'i | stdlib (`zoneinfo` dahil) | `app`, `sqlalchemy`, `fastapi`, `httpx`, `advisor`, `simulator` |
| `backend/advisor/` | OpenRouter istemcisi, doğrulayıcı, şablonlar, açıklama ve öneri servisleri | `smartcore`, `httpx` | `app`, `sqlalchemy`, `fastapi` |
| `backend/simulator/` | Senaryo, oda modeli, çevrimdışı koşu, manuel mod, CLI, HTTP modu | `smartcore`, `advisor`, `httpx` | `app`, `sqlalchemy`, `fastapi` |
| `backend/app/` | DB, HTTP, dashboard | hepsi | — |

`architecture.md` §4.3, simülatörü repo kökünde (`simulator/`) gösteriyor. Simülatör `backend/` içine taşınıyor çünkü kökte durması ikinci bir pyproject ve ikinci bir test ayarı demek. Çalıştırma, `scripts.seed` ile aynı kalıbı izler: `cd backend && python -m simulator ...`.

Bu ayrımı bir test korur: `tests/unit/test_import_boundaries.py`, `smartcore`'u ayrı bir süreçte import eder ve `sqlalchemy`, `fastapi` ile `httpx`'in yüklenmediğini doğrular.

### Kapsamı korumak için eklenenler (her biri tek satır gerekçeli)

- `httpx` dev'den ana bağımlılığa taşınır, çünkü OpenRouter istemcisi çalışma anında kullanıyor.
- `tzdata` eklenir, çünkü `python:3.12-slim` imajında `ZoneInfo("Europe/Istanbul")` sistem tz verisine güvenemez.
- Config ve senaryolar JSON'dur (YAML değil), böylece yeni bir bağımlılık gerekmez.
- `runs/` klasörü (simülasyon çıktısı ve Faz 2 parametre durumu) `.gitignore`'a eklenir.
- Repositories katmanı, EventBus, zamanlayıcı, WebSocket, React, CRUD API ve R03 yoktur.

### Yorum bütçesi (uygulama boyunca geçerli)

- Docstring ve yorum en azda tutulur. Fonksiyonun ne yaptığı isminden anlaşılmıyorsa tek satır yazılır.
- Ölçümler, gerekçeler ve tarihçe commit mesajına gider, koda değil.
- Emek düzeltmeye ve onun testine harcanır. Yorum yazmak test yazmanın yerine geçmez.

## 1. Mevcut kodla çelişkiler

| # | Çelişki | Requirement | Çözüm | Faz | Dosya |
|---|---|---|---|---|---|
| 1 | `devices.device_type` CHECK'inde `'fan'` yok | F1-01, F3-01 | CHECK'e `fan` eklenir. `ac`/`projector`/`other` kalır (silmek gereksiz churn) | 3 | `migrations/versions/<rev>_fan_mode_rule_changes.py`, `app/models/device.py` |
| 2 | `automation_rules.target_type` CHECK'inde `'fan'` yok | F3-01 | CHECK'e `fan` eklenir. R06 → `fan`, R07 → `any` | 3 | aynı migration, `app/models/automation.py` |
| 3 | `sensors.sensor_type` CHECK'inde `'mode'` yok | F3-01 | CHECK'e `mode` eklenir (1 = akıllı, 0 = manuel) | 3 | aynı migration, `app/models/sensor.py` |
| 4 | `rule_changes` tablosu yok | F2-07, F3-01 | Yeni tablo. Bekleyen öneri kartı ve reddetme için requirements'taki kolonlara `suggestion JSONB`, `created_at` ve `rejected_at` eklenir (gerekçe: `/rule-changes/{id}/approve` onaydan önce var olan bir id istiyor) | 3 | aynı migration, `app/models/automation.py` |
| 5 | `test_invalid_device_type_rejected` geçersiz örnek olarak `'fan'` kullanıyor; fan geçerli olunca test kırılır | F3-01 ("mevcut 10 test geçer") | Geçersiz örnek `'heater'` yapılır. Fan ve mode için iki "kabul edilir" testi eklenir | 3 | `tests/integration/test_constraints.py` |
| 6 | Seed 3 örnek sınıf (B-201…), klima, R02 ve R03 içeriyor | F1-01, F3-02 | Seed `smartcore/campus.json`'dan üretilir: 4 alan, 4 LED, 2 fan, 16 sensör, 4 kural. R02 (klima) ve R03 (kapsam dışı) çıkar | 3 | `scripts/seed.py` |
| 7 | `test_seed` 3/6/9/6 sayılarını ve R03 parametresini kontrol ediyor | F3-02 | 4/6/16/4 ve bir `by_room` parametresi kontrol edilir | 3 | `tests/integration/test_seed.py` |
| 8 | Kural parametreleri tek seviyeli. Requirements örneği `"by_room": {"KORIDOR": 3}` yalnızca tek parametreli kurala uyuyor (R05'te 2, R06'da 3 parametre var) | F1-04 | `by_room` değeri kısmi bir parametre sözlüğüdür: `{"KORIDOR": {"vacancy_timeout_min": 3}}`. JSONB olduğu için şema değişmez | 1 | `smartcore/params.py`, `smartcore/campus.json` |
| 9 | Seed parametre adları menüyle uyuşmuyor: R06 `on_above_c/off_below_c`, R07 `vacancy_timeout_min`. R01'de `lecture_vacancy_timeout_min` yok | F2-01 | Adlar menüdeki gibi olur: `fan_on_above_c`, `fan_off_below_c`, `min_toggle_interval_s`, `after_hours_timeout_min`, `lecture_vacancy_timeout_min` | 1 (config), 3 (seed) | `smartcore/campus.json`, `scripts/seed.py` |
| 10 | Kural kodları uzun (`R01_VACANT_LIGHTS_OFF`); requirements ve menü kısa kod (`R01`) kullanıyor | F2-01, F2-03 | `automation_rules.code` = `R01`/`R05`/`R06`/`R07`; açıklama `name`'e gider | 1, 3 | `smartcore/campus.json`, `scripts/seed.py` |
| 11 | Minimum açma-kapama `devices.min_toggle_interval_s` kolonunda, ama menüde R06 parametresi | F1-03, F2-01 | Motor R06'nın parametresini fanlara uygular. LED'lerde minimum aralık yoktur. Seed cihaz kolonuna aynı değeri bilgi amaçlı yazar, motor okumaz | 1, 3 | `smartcore/engine.py`, `scripts/seed.py` |
| 12 | `tests/conftest.py`'deki `migrated_database` fixture'ı `autouse` ve session kapsamlı, yani her test PostgreSQL istiyor | NFR "çekirdek testleri DB'siz" | DB fixture'ları `tests/integration/conftest.py`'ye taşınır. `test_migrations.py`'nin import'u güncellenir | 1 | `tests/conftest.py`, `tests/integration/conftest.py`, `tests/integration/test_migrations.py` |
| 13 | `Settings`'te `INGEST_API_KEY` ve `LLM_*` alanları yok | F2-06, F3-03 | Faz 2'de advisor env'i kendisi okur. Faz 3'te `Settings`'e eklenir ve `SecretStr` ile maskelenir | 2, 3 | `advisor/client.py`, `app/core/config.py`, `.env.example` |
| 14 | Dockerfile yalnızca `app/`'i kopyalıyor; backend `smartcore`/`advisor`/`simulator`'ı import edecek | F3-03, F3-05 | `COPY` satırları ve `pyproject` `packages.find` + `package-data` (`*.json`) | 3 | `backend/Dockerfile`, `backend/pyproject.toml` |
| 15 | architecture §6.1: simülatör `GET /devices/desired-state` ile çekiyor. Requirements'ta desired_state ingest cevabında | F3-03 | GET endpoint yazılmaz; desired_state ingest cevabında döner | 3 | `app/api/v1/ingest.py` |
| 16 | architecture §9.7 `POST /llm/explanations` (body ile); requirements `POST /llm/explain/{decision_id}` | F3-06 | Requirements'taki yol kullanılır | 3 | `app/api/v1/advisor.py` |
| 17 | Bir INA219 bir odayı ölçüyor, ama `sensors.device_id` ve `energy_consumption.sensor_id` cihaz düzeyinde; LED+fan olan odada ölçüm cihaza bölünemez | F4-03 | Faz 4 odası SINIF seçilir (yalnızca LED var, INA219 → LED birebir) | 4 | `smartcore/campus.json`, `app/services/energy.py` |
| 18 | README "Phase 1–2 of architecture.md done" diyor; faz numaraları artık requirements'a göre | — | README çalıştırma adımları ve durum Faz 3 sonunda güncellenir | 3 | `README.md` |
| 19 | `llm_interactions.capability` "suggestion" değil `'recommendation'` | F3-06 | Şema değişmez; öneri çağrıları `recommendation` olarak loglanır | 3 | `app/services/advisor.py` |

Değişmeyenler: `automation_decisions` (inputs, rule_params, engine_version zaten var), `occupancy_periods`, `sensor_readings` tekillik kısıtı, `manual_overrides`. `simulate.py` ve `data/classrooms.json` raporda geçen 10 Kasım prototipidir, dokunulmaz.

## 2. Paylaşılan sözleşmeler (9 Aralık'ta dondurulur)

Hepsi tek dosyada durur: `backend/smartcore/types.py`. İlk commit yalnızca bu dosyayı ve aşağıdaki fonksiyon imzalarını (`raise NotImplementedError` gövdeleriyle) içerir. Sonra iki iz birbirini beklemez. Değişiklik ancak iki kişinin onayıyla, tek başına bir commit olarak yapılır.

### 2.1 Tipler

```python
OccupancyState = Literal["occupied", "vacant", "unknown"]
DeviceType = Literal["light", "fan"]
OnOff = Literal["on", "off"]
Mode = Literal["smart", "manual"]
Action = Literal["turn_on", "turn_off"]
Suppression = Literal["override_active", "min_toggle_interval"]
RuleCode = Literal["R01", "R05", "R06", "R07"]

@dataclass(frozen=True)
class MotionSample:
    measured_at: datetime          # UTC, tz-aware
    motion: bool

@dataclass(frozen=True)
class OccupancyParams:
    vacancy_timeout_min: float
    lecture_vacancy_timeout_min: float
    stale_after_s: int

@dataclass(frozen=True)
class OccupancyStatus:
    state: OccupancyState
    since: datetime
    last_motion_at: datetime | None
    last_sample_at: datetime | None

@dataclass(frozen=True)
class DeviceSnapshot:
    code: str
    device_type: DeviceType
    state: OnOff
    last_change_at: datetime | None
    override_state: OnOff | None = None      # aktif manuel override

@dataclass(frozen=True)
class RoomSnapshot:
    room_code: str
    now: datetime
    mode: Mode
    in_lecture: bool
    occupancy: OccupancyStatus
    lux: float | None                        # None = eski veya eksik
    temperature_c: float | None
    devices: tuple[DeviceSnapshot, ...]

@dataclass(frozen=True)
class RuleConfig:
    code: RuleCode
    priority: int                            # küçük olan kazanır
    enabled: bool
    version: int
    params: Mapping[str, Any]                # {"vacancy_timeout_min": 10, "by_room": {"KORIDOR": {"vacancy_timeout_min": 3}}}

@dataclass(frozen=True)
class Decision:
    room_code: str
    device_code: str
    action: Action
    rule_code: RuleCode
    rule_version: int
    executed: bool
    suppressed_by: Suppression | None
    inputs: Mapping[str, Any]                # JSON'a yazılabilir
    params: Mapping[str, Any]                # odaya çözülmüş, o anki parametreler

@dataclass(frozen=True)
class StepRecord:                            # metrik girdisi, oda başına bir adım
    at: datetime
    room_code: str
    device_states: Mapping[str, OnOff]
    people: int | None                       # ground truth; canlı veride None
```

Maket config'i (`smartcore/campus.py`):

```python
@dataclass(frozen=True)
class DeviceSpec:  code: str; device_type: DeviceType; rated_power_w: float
@dataclass(frozen=True)
class SensorSpec:  code: str; sensor_type: Literal["motion", "light", "temperature", "mode", "power"]; unit: str; stale_after_s: int; device_code: str | None = None
@dataclass(frozen=True)
class Lecture:     day_of_week: int; start: time; end: time; course_code: str     # Europe/Istanbul
@dataclass(frozen=True)
class RoomSpec:    code: str; name: str; devices: tuple[DeviceSpec, ...]; sensors: tuple[SensorSpec, ...]; lectures: tuple[Lecture, ...]
@dataclass(frozen=True)
class Campus:      timezone: str; rooms: tuple[RoomSpec, ...]; rules: tuple[RuleConfig, ...]
```

Kod şeması: `AMFI-LED-1`, `AMFI-FAN-1`, `AMFI-PIR-1`, `AMFI-LUX-1`, `AMFI-TEMP-1`, `AMFI-MODE-1` (diğer odalar için de aynı).

### 2.2 Saf çekirdeğin public fonksiyonları

```python
# smartcore/campus.py
def load_campus(path: Path | None = None) -> Campus
def in_lecture(lectures: Sequence[Lecture], now: datetime, tz: str) -> bool

# smartcore/params.py
def resolve_params(params: Mapping[str, Any], room_code: str) -> dict[str, Any]          # önce by_room, sonra varsayılan
def occupancy_params(r01: RuleConfig, room_code: str, stale_after_s: int) -> OccupancyParams

# smartcore/occupancy.py
def next_occupancy(prev: OccupancyStatus, samples: Sequence[MotionSample], now: datetime,
                   in_lecture: bool, params: OccupancyParams) -> OccupancyStatus

# smartcore/engine.py
ENGINE_VERSION: str = "1.0.0"
def evaluate(snapshot: RoomSnapshot, rules: Sequence[RuleConfig]) -> list[Decision]

# smartcore/menu.py
def menu_json(rules: Mapping[str, RuleConfig]) -> list[MenuItem]
def apply_value(params: Mapping[str, Any], room_code: str | None, param: str, value: float) -> dict[str, Any]
def check_params(rule_code: str, params: Mapping[str, Any]) -> list[str]   # boş liste = geçerli; varsayılan + her by_room, bağımlı sınırlar dahil

# smartcore/rule_changes.py
@dataclass(frozen=True)
class RuleChange:
    id: int
    rule_code: RuleCode
    old_params: Mapping[str, Any]
    new_params: Mapping[str, Any]
    suggestion: Suggestion
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    reverted_at: datetime | None = None
class StaleChange(Exception): ...
def propose(rule: RuleConfig, s: Suggestion, change_id: int) -> RuleChange
def approve(rule: RuleConfig, c: RuleChange, now: datetime) -> tuple[RuleConfig, RuleChange]  # rule.params != old_params ise StaleChange; version + 1
def reject(c: RuleChange, now: datetime) -> RuleChange
def revert(rule: RuleConfig, c: RuleChange, now: datetime) -> tuple[RuleConfig, RuleChange]   # rule.params != new_params ise StaleChange; version + 1

# smartcore/metrics.py
def compute_metrics(steps: Iterable[StepRecord], devices: Mapping[str, DeviceSpec], step_s: int,
                    meta: MetricsMeta) -> MetricsReport
def compare(baseline: MetricsReport, others: Sequence[tuple[str, MetricsReport]]) -> ComparisonReport
```

Motorun davranışı (testlerin sözleşmesi):

- `mode == "manual"` → `[]`.
- Doluluk `unknown` iken R01, R05 ve R06 tetiklenmez, yani ders saatinde mevcut durum korunur. R07 ders dışında son hareketten `after_hours_timeout_min` geçmişse tetiklenir.
- `lux` ya da `temperature_c` `None` ise ilgili kural (R05 ya da R06) sessiz kalır.
- Karar yalnızca hedef durum cihazın şu anki durumundan farklıysa üretilir (kenar tetiklemeli).
- Aynı cihaz için birden çok kural konuşursa en küçük `priority` kazanır. Varsayılan öncelikler: R01 40, R07 45, R05 50, R06 51.
- Override ya da minimum aralık varsa karar `executed=False` ve `suppressed_by` ile döner. Arka arkaya gelen aynı (cihaz, aksiyon, suppressed_by) bastırılmış kararını yalnızca bir kez kaydetmek çağıranın işidir.

### 2.3 Metrik JSON şeması (F1-08)

```python
class RoomMetrics(TypedDict):
    energy_wh_estimated: float               # 2 ondalık
    vacant_on_minutes: float                 # cihaz-dakika, 1 ondalık
    false_off_count: int | None              # ground truth yoksa None
    toggle_count: int

class MetricsMeta(TypedDict):
    source: Literal["simulation", "live"]
    mode: Mode
    scenario: str | None
    seed: int | None
    period_start: str                        # ISO-8601 UTC
    period_end: str
    rule_versions: dict[str, int]

class MetricsReport(MetricsMeta):
    schema_version: Literal[1]
    step_s: int
    rooms: dict[str, RoomMetrics]            # "AMFI", "SINIF", "LAB", "KORIDOR"
    total: RoomMetrics

class ComparisonColumn(TypedDict):
    label: str                               # "Manuel", "Akıllı (önce)", "Akıllı (sonra)"
    energy_wh_estimated: float
    savings_pct: float | None                # (E_manuel − E) / E_manuel × 100, 1 ondalık; manuel sütununda None
    false_off_count: int | None
    vacant_on_minutes: float

class ComparisonReport(TypedDict):
    source: Literal["simulation"]
    scenario: str
    seed: int
    columns: list[ComparisonColumn]
```

### 2.4 Öneri (F2-03) ve açıklama (F2-05) JSON şemaları

```python
class MenuItem(TypedDict):
    rule_code: RuleCode
    param: str
    min: float                               # bağımlı sınırlar o anki değerle çözülmüş halde
    max: float

class Evidence(TypedDict):
    metric: str                              # RoomMetrics anahtarı
    room_code: str                           # oda kodu ya da "TOTAL"
    value: float

class Suggestion(TypedDict):
    rule_code: RuleCode
    room_code: str | None                    # None → varsayılan değer, kod → by_room
    param: str
    current_value: float
    proposed_value: float
    rationale: str                           # Türkçe
    evidence: list[Evidence]
    expected_effect: str

class SuggestionContext(TypedDict):          # F2-02: LLM'e giden tek şey
    metrics: MetricsReport
    params: dict[str, dict[str, Any]]        # rule_code → params (by_room dahil)
    menu: list[MenuItem]

class RejectedSuggestion(TypedDict):
    suggestion: dict[str, Any]
    reason: str

class Explanation(TypedDict):
    summary: str
    reasons: list[str]
    data_gaps: list[str]

class DecisionRecord(TypedDict):             # F2-05 bağlamı
    decision_id: int | None
    room_code: str
    device_code: str
    action: Action
    rule_code: RuleCode
    executed: bool
    suppressed_by: Suppression | None
    evaluated_at: str
    params: dict[str, Any]
    inputs: dict[str, Any]

class LLMCallRecord(TypedDict):              # llm_interactions satırına birebir eşlenir
    capability: Literal["decision_explanation", "recommendation"]
    requested_model: str
    used_model: str | None
    prompt_version: str
    context: dict[str, Any]
    context_hash: str
    response_text: str | None
    output_source: Literal["llm", "template", "none"]
    status: Literal["success", "validation_failed", "timeout", "rate_limited",
                    "http_error", "budget_exceeded", "disabled"]
    error_message: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int | None
    cached: bool

class ExplanationResult(TypedDict):
    explanation: Explanation
    output_source: Literal["llm", "template"]
    call: LLMCallRecord

class SuggestionResult(TypedDict):
    status: Literal["ok", "unavailable"]
    message: str | None                      # "Öneri üretilemedi" (unavailable iken)
    accepted: list[Suggestion]
    rejected: list[RejectedSuggestion]
    call: LLMCallRecord
```

Advisor imzaları (`backend/advisor/`, Faz 2):

```python
# advisor/client.py
@dataclass(frozen=True)
class LLMResult:
    text: str | None; used_model: str | None; status: str; error: str | None
    prompt_tokens: int | None; completion_tokens: int | None; latency_ms: int | None; cached: bool
class LLMClient(Protocol):
    async def complete(self, system: str, user: str, context_hash: str) -> LLMResult: ...
class OpenRouterClient:   # model + fallback, timeout, context_hash cache'i, günlük bütçe (bellekte)
    def __init__(self, api_key: str | None, model: str, fallback_models: Sequence[str],
                 timeout_s: float, daily_budget: int, today: Callable[[], date]) -> None
def client_from_env() -> OpenRouterClient

# advisor/validate.py
def parse_json(text: str) -> Any                                     # ```json çitlerini temizler
def ungrounded_numbers(texts: Iterable[str], context: Any, allowed: Iterable[float] = ()) -> list[str]
def validate_suggestions(raw: Any, ctx: SuggestionContext,
                         rules: Mapping[str, RuleConfig]) -> tuple[list[Suggestion], list[RejectedSuggestion]]
def validate_explanation(raw: Any, record: DecisionRecord) -> Explanation | str   # str = red nedeni

# advisor/templates.py
def template_explanation(record: DecisionRecord) -> Explanation

# advisor/service.py
async def explain(record: DecisionRecord, client: LLMClient) -> ExplanationResult
async def suggest(ctx: SuggestionContext, rules: Mapping[str, RuleConfig], client: LLMClient) -> SuggestionResult
```

Sayı kuralı: metinden çıkan her sayı (`24,1` → `24.1`, `14:00` → `14` ve `0`, `R01` → `1`) bağlamdaki sayılar kümesinde `Decimal` olarak normalize edilmiş haliyle birebir bulunmalı. Öneride `proposed_value` da izinli kümeye eklenir.

### 2.5 Faz 3 HTTP cevap şekilleri (dashboard bunlara göre yazılır)

```text
POST /api/v1/ingest/readings              (X-Device-Key)  §6.3 gövdesi
  202 {"accepted": int, "duplicates": int,
       "rejected": [{"index": int, "sensor_code": str, "reason": "unknown_sensor"}],
       "desired_state": {"AMFI-LED-1": "off", ...}}        # pakette geçen odaların cihazları
GET  /api/v1/rooms        → [{"room_code","name","mode","in_lecture","lux","temperature_c",
                              "occupancy": {"state","since"},
                              "devices": [{"code","device_type","desired_state","reported_state"}]}]
GET  /api/v1/decisions?limit=20 → [{"id","evaluated_at","room_code","device_code","action",
                                    "rule_code","executed","suppressed_by"}]
GET  /api/v1/metrics?from=&to=  → MetricsReport (source="live")
GET  /api/v1/comparison         → ComparisonReport
GET  /api/v1/rule-changes?status=pending|approved|all → [{"id","rule_code","status","suggestion","approved_at","reverted_at"}]
POST /api/v1/llm/explain/{decision_id} → {"decision_id","output_source","model","explanation","cached","interaction_id"}
POST /api/v1/llm/suggestions           → {"status","message","rule_changes": [{"id","suggestion"}],"rejected","interaction_id"}
POST /api/v1/rule-changes/{id}/approve|reject|revert → {"id","status","rule_code","version","params"}  409: stale
```

`GET /rule-changes` ve `POST /rule-changes/{id}/reject` F3-06 listesinde yok. Eklenmelerinin nedeni, F3-08'deki öneri kartları ve "Reddet" butonunun bunlara ihtiyaç duyması.

## 3. Faz faz dosya planı

Tüm yollar repo köküne göredir. Testler bölüm 5'te.

### Faz 1 — Saf çekirdek ve çevrimdışı simülasyon (9–10 Aralık)

| Dosya | Sorumluluk | Req | İz |
|---|---|---|---|
| `backend/tests/conftest.py` | Yalnızca `DATABASE_URL` ortamını ayarlar; DB'ye bağlanmaz | NFR | A |
| `backend/tests/integration/conftest.py` (yeni) | Test DB'si oluşturma, migrate ve `db_session` fixture'ları | NFR | A |
| `backend/smartcore/__init__.py` | Paket | — | A |
| `backend/smartcore/types.py` | Bölüm 2'deki bütün paylaşılan tipler | — | A (dondurma) |
| `backend/smartcore/campus.json` | 4 alan, cihazlar, anma güçleri, sensörler, ders programı ve 4 kuralın varsayılan parametreleri | F1-01, F1-04 | A |
| `backend/smartcore/campus.py` | Config'i dataclass'lara yükler; `in_lecture` | F1-01 | A |
| `backend/smartcore/params.py` | `by_room` çözümleme ve R01'den doluluk parametreleri | F1-04 | A |
| `backend/smartcore/occupancy.py` | occupied/vacant/unknown durum makinesi | F1-02 | A |
| `backend/smartcore/engine.py` | R01/R05/R06/R07, öncelik, override, minimum aralık, mod | F1-03 | A |
| `backend/smartcore/metrics.py` | Adım kayıtlarından Wh, boşken açık dakika, hatalı kapatma, açma-kapama; tasarruf | F1-08 | B |
| `backend/simulator/__init__.py`, `__main__.py` | CLI: `run --mode smart\|manual --scenario --seed --out` | F1-05 | B |
| `backend/simulator/scenario.py` | Senaryo JSON yükleme ve seed'li oda modeli (PIR, lux, sıcaklık) | F1-05 | B |
| `backend/simulator/offline.py` | Sabit adımlı koşu: model → snapshot → `next_occupancy` → `evaluate` → cihaz durumu; ground truth CSV ve karar JSONL yazar | F1-05, F1-06 | B |
| `backend/simulator/manual.py` | Buton çizelgesini aynı zaman ekseninde oynatır | F1-07 | B |
| `backend/simulator/scenarios/demo.json` | Koridorda boşken yanan ışık, amfide uzun hareketsizlik, öğleden sonra güneş alan lab | F1-09 | B |
| `backend/simulator/scenarios/demo.manual.json` | Buse'nin buton çizelgesi (gelene kadar yer tutucu) | F1-07 | B |
| `.gitignore` | `runs/` | — | A |

Senaryo dosyasının iskeleti (İz B bu biçimi kendi içinde serbestçe genişletir):

```json
{"name": "demo", "date": "2026-12-16", "start": "08:00", "end": "20:00", "step_s": 10,
 "people": {"AMFI": [{"enter": "09:05", "leave": "11:55", "count": 30, "still": [["10:00", "10:22"]]}]},
 "daylight_lux": {"LAB": [["08:00", 80], ["14:00", 650], ["18:00", 40]]},
 "temperature_c": {"AMFI": [["08:00", 21.0], ["13:00", 27.5], ["20:00", 22.0]]},
 "motion_prob_per_step": 0.35}
```

Çıktılar `runs/<etiket>/` altına gider: `metrics.json` (bölüm 2.3), `ground_truth.csv` (`at,room_code,people`) ve `decisions.jsonl`.

### Faz 2 — AI döngüsü (11–12 Aralık)

| Dosya | Sorumluluk | Req | İz |
|---|---|---|---|
| `backend/smartcore/menu.py` | İzinli parametre tablosu, bağımlı sınırlar, `apply_value`, `check_params` | F2-01 | A |
| `backend/smartcore/rule_changes.py` | propose / approve / reject / revert; versiyon artışı ve eski değer | F2-07 | A |
| `backend/simulator/context.py` | Metrik + parametre + menüden `SuggestionContext`; karardan `DecisionRecord` | F2-02 | A |
| `backend/simulator/story.py` | Tek komut: manuel + akıllı koşu → öneri → e/h → ikinci koşu → yan yana tablo; `runs/rules.json` ve `runs/rule_changes.json`'da durum | F2-07, F2-08, F2-09 | A |
| `backend/simulator/__main__.py` | `story` ve `revert <id>` alt komutları | F2-07, F2-09 | A |
| `backend/advisor/__init__.py` | Paket | — | B |
| `backend/advisor/client.py` | OpenRouter: env'den model, yedek modeller, timeout, context-hash cache, günlük bütçe; anahtar yoksa `disabled` | F2-06 | B |
| `backend/advisor/validate.py` | JSON ayrıştırma, şema, menü/aralık/current_value kontrolü, sayı doğrulama | F2-04, F2-05 | B |
| `backend/advisor/templates.py` | Kural ve aksiyon başına Türkçe şablon açıklama (yalnızca inputs'tan) | F2-05 | B |
| `backend/advisor/service.py` | Prompt'lar (`PROMPT_VERSION`), `explain`, `suggest`; LLM yoksa şablon ya da "üretilemedi" | F2-03, F2-05 | B |
| `backend/pyproject.toml` | `httpx` ana bağımlılık, `tzdata`; `packages.find` içine `smartcore*`, `advisor*`, `simulator*` | — | B |
| `.env.example` | `LLM_MODEL`, `LLM_FALLBACK_MODELS`, `LLM_TIMEOUT_SECONDS`, `LLM_DAILY_REQUEST_BUDGET` | F2-06 | B |

### Faz 3 — Veritabanı ve backend'e bağlama (13–14 Aralık)

| Dosya | Sorumluluk | Req | İz |
|---|---|---|---|
| `backend/migrations/versions/<rev>_fan_mode_rule_changes.py` | 3 CHECK güncellemesi + `rule_changes` tablosu; downgrade geri alır | F3-01 | A |
| `backend/app/models/device.py`, `sensor.py`, `automation.py`, `__init__.py` | CHECK listeleri ve `RuleChange` modeli | F3-01 | A |
| `backend/scripts/seed.py` | `campus.json`'dan idempotent seed; dersler `schedules`'a | F3-02 | A |
| `backend/app/core/config.py` | `ingest_api_key: SecretStr`, `llm_*` alanları (iki izin alanları tek commit'te) | F2-06, F3-03 | A |
| `backend/app/services/__init__.py` | Paket | — | A |
| `backend/app/services/automation.py` | DB'den `RoomSnapshot`; `next_occupancy` + `evaluate`; occupancy_periods, desired_state, device_state_history ve automation_decisions aynı transaction'da | F3-03, F3-04 | A |
| `backend/app/services/ingest.py` | Okumaları ekler (`ON CONFLICT DO NOTHING`), bilinmeyen satırı reddeder, etkilenen odalar için automation'ı çağırır | F3-03 | A |
| `backend/app/services/metrics.py` | Canlı metrikler (`device_state_history`'den) ve karşılaştırma (backend içinde çevrimdışı simülasyon, parametre versiyonuyla cache'li) | F3-05 | A |
| `backend/app/api/v1/ingest.py` | Router, Pydantic istek modeli, X-Device-Key kontrolü | F3-03 | A |
| `backend/app/api/v1/status.py` | `/rooms`, `/decisions`, `/metrics`, `/comparison` | F3-05 | A |
| `backend/app/main.py` | Router'lar ve `/` altında static dashboard | F3-03, F3-08 | A, sonra B |
| `backend/app/services/advisor.py` | DB kuralları → `RuleConfig`, llm_interactions loglama, rule_changes satırlarını `smartcore.rule_changes` ile yönetme | F3-06 | B |
| `backend/app/api/v1/advisor.py` | `/llm/explain/{id}`, `/llm/suggestions`, `/rule-changes` (GET, approve, reject, revert) | F3-06 | B |
| `backend/simulator/http.py` | Aynı senaryoyu §6.3 JSON'uyla ingest'e gönderir, cevaptaki desired_state'i uygular; `--speed` | F3-07 | B |
| `backend/app/static/index.html` | Tek sayfa: 4 alanlı plan, son kararlar + "Neden?", öneri kartları, karşılaştırma; 3 sn'de bir yenilenir | F3-08 | B |
| `backend/Dockerfile` | `smartcore`, `advisor`, `simulator` kopyaları | F3-03 | A |
| `README.md` | Faz 3 çalıştırma adımları ve durum | — | A |

Backend'de "şimdi", paketteki o odaya ait en büyük `measured_at` değeridir. Bu, HTTP modunda hızlandırılmış zamanı mümkün kılar; ESP32'de NTP saati aynı işi görür.

### Faz 4 — Gerçek oda (opsiyonel, 14–15 Aralık)

| Dosya | Sorumluluk | Req | İz |
|---|---|---|---|
| `firmware/room_node/room_node.ino` | SINIF için PIR, lux, sıcaklık ve mod okumalarını §6.3 JSON'uyla gönderir, NTP, desired_state → MOSFET | F4-01, F4-02 | A + Emin |
| `backend/app/api/v1/ingest.py`, `backend/app/services/ingest.py` | `POST /api/v1/ingest/device-states` (§6.3), manuel modda cihaz raporu | F4-02 | A |
| `backend/app/services/energy.py` | Saatlik `energy_consumption`: INA219 verisi varsa measured, yoksa estimated | F4-03 | A |
| `backend/smartcore/campus.json`, `backend/scripts/seed.py` | SINIF'a `SINIF-PWR-1` (power, `device_code: SINIF-LED-1`) | F4-03 | A |

## 4. Paralellik

Kural: aynı fazda bir dosyanın tek sahibi vardır. İki izin de dokunması gereken dosyalar aşağıda sıralanmıştır; tabloda olmayan her dosya tek izindir.

| Faz | Ortak dosya | Sıra |
|---|---|---|
| 1 | `smartcore/types.py` | İlk commit (A, 9 Aralık sabahı). Sonra ikisi de yalnızca okur |
| 1 | `smartcore/campus.json` | A yazar, B okur. Senaryo verisi ayrı dosyada (`scenarios/demo.json`) |
| 1 | `simulator/offline.py` → `smartcore.engine` | B, A bitene kadar `evaluate` imzasına karşı stub'la çalışır; gerçek motor gelince yalnızca import değişir |
| 2 | `simulator/__main__.py` | Faz 1'de B'nin, Faz 2'de A'nın. B, `run` komutunu 10 Aralık akşamı kapatır |
| 2 | `simulator/story.py` → `advisor.service` | A, B bitene kadar testteki `ScriptedLLM` ile çalışır |
| 2 | `backend/pyproject.toml` | Faz 2'de yalnızca B |
| 3 | `app/core/config.py` | A, iki izin alanlarını ilk Faz 3 commit'inde birlikte ekler |
| 3 | `app/models/*` + migration | A, 13 Aralık öğlene kadar. B'nin `services/advisor.py`'si `RuleChange` modeline bağlı; B o zamana kadar `simulator/http.py` ve `index.html` üzerinde çalışır (bölüm 2.5 şekillerine karşı) |
| 3 | `app/main.py` | A önce kendi router'larını ve static mount'u ekler; B ardından `advisor` router satırını ekler |
| 3 | `tests/integration/conftest.py` | Yalnızca A. B ihtiyaç duyduğu fixture'ı kendi test dosyasında tanımlar |

## 5. Test planı

Çekirdek ve advisor testleri `tests/unit/` altındadır; DB ve ağ yoktur. LLM, `tests/fakes.py` içindeki `ScriptedLLM` (önceden yazılmış `LLMResult` döner) ya da `httpx.MockTransport` ile sahtelenir. DB testleri `tests/integration/` altında, mevcut conftest ile gerçek PostgreSQL 16'da koşar.

### Faz 1

| Kabul kriteri | Dosya | Testler |
|---|---|---|
| `--mode smart` ve `--mode manual` iki metrik JSON üretir | `tests/unit/test_simulator.py` | `test_smart_and_manual_write_metrics_json` (tmp_path, kısa senaryo) |
| Aynı komut iki kez aynı sayıları verir | `tests/unit/test_simulator.py` | `test_same_seed_same_metrics`, `test_different_seed_changes_trace` |
| Çekirdek: durum geçişleri | `tests/unit/test_occupancy.py` | `test_single_motion_makes_occupied`, `test_vacant_after_tvac`, `test_lecture_uses_longer_tvac`, `test_motion_resets_timer` |
| Çekirdek: unknown | `tests/unit/test_occupancy.py`, `test_engine.py` | `test_unknown_when_no_sample_for_tstale`, `test_motion_after_unknown_is_occupied`, `test_unknown_in_lecture_keeps_devices` |
| Çekirdek: histerezis | `tests/unit/test_engine.py` | `test_r05_on_below_off_above`, `test_r05_no_toggle_between_thresholds`, `test_r06_fan_hysteresis`, `test_r06_vacant_turns_fan_off` |
| Çekirdek: override | `tests/unit/test_engine.py` | `test_override_suppresses_decision`, `test_min_toggle_interval_suppresses_fan` |
| Çekirdek: manuel mod | `tests/unit/test_engine.py` | `test_manual_mode_returns_no_decisions` |
| (F1-03/F1-04 ek) | `tests/unit/test_engine.py`, `test_params.py` | `test_r01_vacant_light_off`, `test_r07_after_hours_all_off`, `test_lower_priority_number_wins`, `test_decision_carries_inputs_and_resolved_params`, `test_by_room_overrides_default`, `test_missing_room_uses_default` |
| (F1-01) | `tests/unit/test_campus.py` | `test_four_rooms_two_fans`, `test_in_lecture_uses_istanbul_time` |
| (F1-08) | `tests/unit/test_metrics.py` | `test_energy_wh_from_rated_power`, `test_vacant_on_minutes`, `test_false_off_counts_off_with_people`, `test_toggle_count`, `test_savings_formula` |
| Hatalı kapatma > 0 olan en az bir oda | `tests/unit/test_simulator.py` | `test_demo_scenario_produces_false_off` (demo senaryosu, seed 42) |
| (sınır) | `tests/unit/test_import_boundaries.py` | `test_smartcore_imports_no_db_or_http` |

### Faz 2

| Kabul kriteri | Dosya | Testler |
|---|---|---|
| Tek komut: koşu, öneri, onay, ikinci koşu, tablo | `tests/unit/test_story.py` | `test_story_runs_full_loop_with_scripted_llm` (girdi `e` olarak taklit edilir; tabloda 3 sütun ve `savings_pct`) |
| Aralık dışı değer reddedilir | `tests/unit/test_validate.py` | `test_rejects_out_of_range`, `test_rejects_dependent_bound_violation` (`lux_off_above < lux_on_below + 100`) |
| Menüde olmayan parametre reddedilir | `tests/unit/test_validate.py` | `test_rejects_param_not_in_menu`, `test_rejects_unknown_rule` |
| Bağlamda olmayan sayı reddedilir | `tests/unit/test_validate.py` | `test_rejects_evidence_value_not_in_context`, `test_rejects_number_in_rationale`, `test_accepts_turkish_decimal_comma`, `test_rejects_wrong_current_value` |
| Açıklamada uydurma sayı → şablon | `tests/unit/test_advisor.py` | `test_explanation_with_unknown_number_falls_back_to_template` |
| Anahtar yokken şablon açıklama, "üretilemedi" öneri, çökme yok | `tests/unit/test_advisor.py`, `test_story.py` | `test_no_key_explanation_is_template`, `test_no_key_suggestions_unavailable`, `test_story_without_key_completes` |
| Onaylanıp geri alınan öneri eski değere döner | `tests/unit/test_rule_changes.py` | `test_approve_bumps_version_and_stores_old`, `test_revert_restores_old_params`, `test_approve_stale_raises`, `test_revert_after_newer_change_raises` |
| (F2-06) | `tests/unit/test_client.py` | `test_payload_has_model_and_fallbacks`, `test_timeout_maps_to_status`, `test_budget_exhausted_no_request`, `test_cache_hit_no_second_request`, `test_api_key_not_in_repr_or_logs` |
| (F2-01, F2-02) | `tests/unit/test_menu.py`, `test_context.py` | `test_menu_json_resolves_dependent_bounds`, `test_check_params_checks_each_room`, `test_context_has_no_raw_readings` |

### Faz 3 (gerçek PostgreSQL)

| Kabul kriteri | Dosya | Testler |
|---|---|---|
| Mevcut 10 test geçer | mevcut dosyalar | `test_constraints.py` (`fan` → `heater`), `test_seed.py` (yeni sayılar), `test_migrations.py` (`rule_changes` beklenen tablolarda), diğerleri değişmez |
| (F3-01) | `tests/integration/test_constraints.py` | `test_fan_device_accepted`, `test_mode_sensor_accepted` |
| Oda boşalınca ışık kapanır (mantık) | `tests/integration/test_ingest.py` | `test_vacant_after_tvac_turns_light_off` (iki paket: hareket, sonra Tvac sonrası hareketsiz) |
| Ingest entegrasyonu | `tests/integration/test_ingest.py` | `test_requires_device_key`, `test_duplicate_reading_ignored`, `test_unknown_sensor_rejects_only_that_row`, `test_response_contains_desired_state`, `test_manual_mode_makes_no_decision`, `test_decision_row_has_inputs_params_engine_version` |
| Onaylanan öneri rule_changes satırı + sonraki kararlar yeni parametreyle | `tests/integration/test_advisor_api.py` | `test_suggestions_create_pending_rule_changes_and_log_interaction` (`ScriptedLLM` dependency override), `test_approve_updates_params_and_next_decision_uses_them`, `test_reject_leaves_params`, `test_revert_restores_params`, `test_approve_stale_returns_409`, `test_explain_without_key_returns_template_and_logs` |
| (F3-05) | `tests/integration/test_status_api.py` | `test_rooms_lists_four_rooms`, `test_decisions_limit`, `test_metrics_live_has_null_false_off`, `test_comparison_has_three_columns` |
| `docker compose up` + HTTP modu, dashboard'da ışık söner | elle | `README.md`'deki demo kontrol listesi; 15 Aralık provasında video |

### Faz 4

| Kabul kriteri | Dosya | Testler |
|---|---|---|
| Gerçek odada Tvac dolunca LED söner, karar dashboard'da | elle | Maket üzerinde kontrol listesi |
| (F4-02, F4-03) | `tests/integration/test_energy.py`, `test_ingest.py` | `test_measured_when_power_readings_exist`, `test_estimated_otherwise`, `test_device_states_endpoint_updates_reported_state` |

Her commit'te `ruff check` sıfır uyarı verir ve `python -m pytest tests/unit` DB olmadan geçer.

## 6. Commit sırası

Stil mevcut log'daki gibidir: kapsam (scope) yok, küçük harf, İngilizce. Her `feat` commit'i kendi testini içerir.

### Faz 1

1. `test: move db fixtures to integration conftest so unit tests run without postgres`
2. `feat: freeze shared core types and signatures`
3. `chore: ignore simulation runs`
4. `feat: model config for four rooms and loader`
5. `feat: per-room rule parameters`
6. `feat: occupancy state machine`
7. `feat: rule engine with R01 R05 R06 R07`
8. `test: core imports no db or http modules`
9. `feat: metrics and savings from step records`
10. `feat: scenario format and seeded room model`
11. `feat: offline simulator with ground truth`
12. `feat: manual mode button chart playback`
13. `feat: demo scenario with corridor, still students and sunny lab`
14. `feat: simulator cli with smart and manual modes`

### Faz 2

1. `feat: parameter menu with dependent bounds`
2. `feat: rule change approve, reject and revert`
3. `build: httpx as runtime dependency, tzdata, package discovery`
4. `feat: openrouter client with fallback, timeout, cache and budget`
5. `feat: suggestion and explanation validators with number grounding`
6. `feat: turkish template explanations`
7. `feat: explanation and suggestion services`
8. `feat: suggestion context from metrics and params`
9. `feat: before/after comparison table`
10. `feat: story command with approve prompt and revert`
11. `docs: llm variables in env example`

### Faz 3

1. `feat: migration for fan, mode and rule_changes`. `test_constraints.py` ve `test_migrations.py` güncellemeleri de bu commit'e girer, yoksa testler bu commit'te kırılır.
2. `feat: seed from model config`. `test_seed.py` güncellemesi bu commit'tedir.
3. `feat: settings for ingest key and llm`
4. `feat: room snapshot from db and decision logging`
5. `feat: ingest readings endpoint`
6. `feat: read apis for rooms, decisions, metrics and comparison`
7. `feat: advisor endpoints for explain, suggestions and rule changes`
8. `feat: simulator http mode`
9. `feat: single page dashboard`
10. `build: copy core packages into api image`
11. `docs: run steps for phase 3 demo`

### Faz 4

1. `feat: device-states ingest for manual mode`
2. `feat: hourly energy, measured or estimated`
3. `feat: power sensor for SINIF`
4. `feat: esp32 room node http client`

## 7. Riskler

1. **Buse'nin buton çizelgesi geç gelirse** manuel referans (ve tüm tasarruf yüzdeleri) yer tutucu çizelgeye dayanır. Plan, çizelgeyi `demo.manual.json` olarak koddan ayırır. Gelmezse sunumda "örnek manuel kullanım" diye etiketlenir.
2. **Ücretsiz model geçerli JSON ve doğrulanmış sayı üretemezse**, ya da 50 istek/gün sınırına takılırsa, demo "öneri üretilemedi"de kalır. O durumda plana `story --replay <kayıt>` eklenir: daha önce doğrulamadan geçmiş gerçek bir cevap tekrar oynatılır ve sunumda öyle söylenir. 10 dolar kredi yüklemek de bir seçenek.
3. **Sayı doğrulaması fazla katı kalabilir.** Türkçe metindeki "4 oda", tarih ve saatler gerçek cevapların çoğunu reddettirebilir. İlk gerçek denemede red oranı yüksekse izinli küme genişletilir (örneğin oda sayısı, ders saatleri). Bu karar bağlam şemasını değiştirir.
4. **Faz 3 iki güne sığmayabilir** (migration, ingest, 4 okuma API'si, AI endpoint'leri, dashboard). Kesme sırası requirements'taki gibidir: önce dashboard tabloya iner, sonra geri alma düşer.
5. **HTTP modunda saat**, paketteki `measured_at` değeridir. Aynı gün simülasyonu yeniden koşmak tekrar eden okuma üretir ve DB'nin sıfırlanmasını gerektirir. Gerçek ESP32 ile simülatör aynı anda koşarsa iki farklı saat karışır. Faz 4'te sorun çıkarsa ESP32 odası simülatörden çıkarılır.
