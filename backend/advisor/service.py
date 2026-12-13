import hashlib
import json
import logging
from collections.abc import Mapping
from typing import Any, Literal

from advisor.client import LLMClient, LLMResult
from advisor.templates import template_explanation
from advisor.validate import parse_json, validate_explanation, validate_suggestions
from smartcore.types import (
    DecisionRecord,
    ExplanationResult,
    LLMCallRecord,
    RuleConfig,
    SuggestionContext,
    SuggestionResult,
)

log = logging.getLogger(__name__)

PROMPT_VERSION = "v5"
UNAVAILABLE = "Öneri üretilemedi"
ASSISTANT = "IoT ve Yapay Zekâ Tabanlı Akıllı Bina Enerji Yönetim Sistemi"

EXPLAIN_SYSTEM = (
    f"Sen {ASSISTANT}'nin açıklama asistanısın. Yalnızca CONTEXT içindeki bilgileri kullan. "
    "Yeni sayı üretme, hesaplama yapma; CONTEXT'te olmayan hiçbir sayıyı yazma. summary ve "
    "reasons içindeki her öğe Türkçe, tam bir cümle olsun; alan adı (ör. occupancy_state) ya da "
    "anahtar: değer biçimi yazma. Bilgi eksikse data_gaps alanına yaz. "
    "Yanıtı yalnızca şu JSON biçiminde ver: "
    '{"summary": string, "reasons": [string], "data_gaps": [string]}'
)
EXPLAIN_TASK = "GÖREV: Bu otomasyon kararını bir öğretim üyesine 2-3 cümleyle Türkçe açıkla."

SUGGEST_SYSTEM = (
    f"Sen {ASSISTANT}'nin enerji tasarrufu danışmanısın. CONTEXT'te maketin simüle okul "
    "haftasının (5 gün, 08:00-16:00, dakikada bir okuma, kararları bu kurallar verir) "
    "metrikleri (metrics: oda başına rooms, toplam total), kuralların şu anki parametreleri "
    "(params, by_room oda bazlı değerlerdir) ve değiştirilebilecek parametrelerin menüsü "
    "(menu: rule_code, param, min, max) var.\n"
    "Metrikler: false_off_count, odada kişi varken bir cihazın kapanma sayısıdır (konfor hatası, "
    "en önemli sorun). vacant_on_minutes, oda boşken açık kalan cihaz-dakikadır (israf). "
    "energy_wh_estimated tahmini enerjidir (Wh). toggle_count açma-kapama sayısıdır.\n"
    "diagnosis varsa: false_off_causes her hatalı kapatmayı yapan kuralı (rule_code) ve odayı "
    "verir; empty_room_closed_by boş kalan odayı hangi kuralın kaç kez kapattığını verir. "
    "diagnosis sayılarını metinde kullanma.\n"
    "Kurallar: R01 hareket kesilince ışığı kapatır; vacancy_timeout_min ders dışında, "
    "lecture_vacancy_timeout_min ders sırasında odanın boş sayılması için beklenen hareketsiz "
    "dakikadır. Süreyi kısaltmak boşken açık kalmayı azaltır ama hareketsiz oturan kişilerin "
    "üstüne ışığı kapatma riskini artırır; uzatmak bunun tersini yapar. Ders programı olan "
    "odalarda kişiler ders sırasında bulunduğu için o odalardaki hatalı kapatma "
    "lecture_vacancy_timeout_min ile giderilir; vacancy_timeout_min ders sırasında kullanılmaz. "
    "R05 ışığı ölçülen lux'a "
    "göre yakar (lux_on_below altında) ve söndürür (lux_off_above üstünde); dolu odada gün "
    "ışığı lux_off_above'u geçince ışığın sönmesi de false_off_count'a sayılır. R06 fanı sıcaklığa "
    "göre açar (fan_on_above_c üstünde) ve kapatır (fan_off_below_c altında); "
    "min_toggle_interval_s iki fan değişimi arasındaki en kısa süredir. R07 ders dışında son "
    "hareketten after_hours_timeout_min dakika sonra odadaki her şeyi kapatır; ders dışında "
    "R01'den kısa olduğu sürece boş odayı kapatan R07'dir, o zaman R01'i değiştirmek etkisizdir.\n"
    "Yalnızca menüdeki parametreleri, menüdeki aralıkta değiştirmeyi öner. current_value "
    "parametrenin şu anki değeri olmalı; room_code null ise varsayılan değer, bir oda kodu ise "
    "o odanın değeri değişir. evidence içindeki her öğe metrics'teki bir değeri aynen aktarır: "
    "metric şu adlardan biridir: energy_wh_estimated, vacant_on_minutes, false_off_count, "
    "toggle_count; room_code bir oda kodu ya da TOTAL; value o metriğin CONTEXT'teki değeridir. "
    "Metinlerde CONTEXT'te olmayan hiçbir sayı yazma; tek istisna proposed_value. Hesaplama "
    "yapma. Yanıtı yalnızca şu JSON biçiminde ver: "
    '{"suggestions": [{"rule_code": string, "room_code": string|null, '
    '"param": string, "current_value": number, "proposed_value": number, "rationale": string, '
    '"evidence": [{"metric": string, "room_code": string, "value": number}], '
    '"expected_effect": string}]}'
)
SUGGEST_TASK = (
    "GÖREV: Önce false_off_count değeri sıfırdan büyük olan odalardaki konfor hatasını gider, "
    "sonra vacant_on_minutes değeri yüksek odalardaki israfı azalt. Hatalı kapatma için "
    "false_off_causes'ta adı geçen kuralın parametresini değiştir; israf için o odayı "
    "empty_room_closed_by'a göre en çok kapatan kuralın süresini kısalt. Parametre zaten "
    "menünün sınırındaysa o oda için öneri verme. Her öneri, kanıt gösterdiği odanın sorununu "
    "doğrudan hedeflesin; etkisi belirsiz değişiklik önerme. En fazla 3 öneri ver; hiçbir "
    "değişiklik gerekmiyorsa boş liste ver. rationale ve expected_effect Türkçe olsun. "
    "JSON'dan sonra hiçbir şey yazma."
)


async def explain(record: DecisionRecord, client: LLMClient) -> ExplanationResult:
    context = dict(record)
    result = await client.complete(EXPLAIN_SYSTEM, _user(context, EXPLAIN_TASK), _hash(context))
    status, error = result.status, result.error
    if result.status == "success":
        try:
            checked = validate_explanation(parse_json(result.text or ""), record)
        except ValueError as exc:
            checked = f"invalid JSON: {exc}"
        if not isinstance(checked, str):
            call = _call("decision_explanation", client, context, result, "llm", status, error)
            return {"explanation": checked, "output_source": "llm", "call": call}
        status, error = "validation_failed", checked
        log.info("explanation rejected, using template: %s", checked)
    call = _call("decision_explanation", client, context, result, "template", status, error)
    return {"explanation": template_explanation(record), "output_source": "template", "call": call}


async def suggest(
    ctx: SuggestionContext,
    rules: Mapping[str, RuleConfig],
    client: LLMClient,
    diagnosis: Mapping[str, Any] | None = None,
) -> SuggestionResult:
    """diagnosis (which rule caused what) goes to the model; it is not a source of numbers."""
    context: dict[str, Any] = dict(ctx)
    if diagnosis:
        context["diagnosis"] = dict(diagnosis)
    result = await client.complete(SUGGEST_SYSTEM, _user(context, SUGGEST_TASK), _hash(context))

    def call(source: Literal["llm", "none"], status: Any, error: str | None) -> LLMCallRecord:
        return _call("recommendation", client, context, result, source, status, error)

    if result.status != "success":
        return _unavailable([], call("none", result.status, result.error))
    try:
        raw = parse_json(result.text or "")
    except ValueError as exc:
        return _unavailable([], call("none", "validation_failed", str(exc)))

    accepted, rejected = validate_suggestions(raw, ctx, rules)
    for r in rejected:
        log.info("suggestion rejected: %s", r["reason"])
    if not accepted:
        reasons = "; ".join(r["reason"] for r in rejected) or "no suggestions"
        return _unavailable(rejected, call("none", "validation_failed", reasons))
    return {
        "status": "ok",
        "message": None,
        "accepted": accepted,
        "rejected": rejected,
        "call": call("llm", "success", None),
    }


def _unavailable(rejected: list, call: LLMCallRecord) -> SuggestionResult:
    return {
        "status": "unavailable",
        "message": UNAVAILABLE,
        "accepted": [],
        "rejected": rejected,
        "call": call,
    }


def _user(context: Mapping[str, Any], task: str) -> str:
    return f"CONTEXT:\n{json.dumps(context, ensure_ascii=False, sort_keys=True)}\n\n{task}"


def _hash(context: Mapping[str, Any]) -> str:
    canonical = json.dumps(context, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(f"{PROMPT_VERSION}\n{canonical}".encode()).hexdigest()


def _call(
    capability: Literal["decision_explanation", "recommendation"],
    client: LLMClient,
    context: dict[str, Any],
    result: LLMResult,
    output_source: Literal["llm", "template", "none"],
    status: Any,
    error: str | None,
) -> LLMCallRecord:
    return {
        "capability": capability,
        "requested_model": getattr(client, "model", "unknown"),
        "used_model": result.used_model,
        "prompt_version": PROMPT_VERSION,
        "context": context,
        "context_hash": _hash(context),
        "response_text": result.text,
        "output_source": output_source,
        "status": status,
        "error_message": error,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "latency_ms": result.latency_ms,
        "cached": result.cached,
    }
