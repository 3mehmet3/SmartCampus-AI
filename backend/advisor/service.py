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

PROMPT_VERSION = "v1"
UNAVAILABLE = "Öneri üretilemedi"

EXPLAIN_SYSTEM = (
    "Sen SmartCampus AI'ın açıklama asistanısın. Yalnızca CONTEXT içindeki bilgileri kullan. "
    "Yeni sayı üretme, hesaplama yapma; CONTEXT'te olmayan hiçbir sayıyı yazma. Bilgi eksikse "
    "data_gaps alanına yaz. Yanıtı yalnızca şu JSON biçiminde ver: "
    '{"summary": string, "reasons": [string], "data_gaps": [string]}'
)
EXPLAIN_TASK = "GÖREV: Bu otomasyon kararını bir öğretim üyesine 2-3 cümleyle Türkçe açıkla."

SUGGEST_SYSTEM = (
    "Sen SmartCampus AI'ın enerji tasarrufu danışmanısın. CONTEXT'te simülasyon metrikleri "
    "(metrics), kuralların şu anki parametreleri (params, by_room oda bazlı değerlerdir) ve "
    "değiştirilebilecek parametrelerin menüsü (menu: rule_code, param, min, max) var. "
    "Yalnızca menüdeki parametreleri, menüdeki aralıkta değiştirmeyi öner. current_value "
    "parametrenin şu anki değeri olmalı; room_code null ise varsayılan değer, bir oda kodu ise "
    "o odanın değeri değişir. evidence içindeki her öğe metrics'teki bir değeri aynen aktarır "
    "(metric: RoomMetrics anahtarı, room_code: oda kodu ya da TOTAL). Metinlerde CONTEXT'te "
    "olmayan hiçbir sayı yazma; tek istisna proposed_value. Hesaplama yapma. Yanıtı yalnızca "
    'şu JSON biçiminde ver: {"suggestions": [{"rule_code": string, "room_code": string|null, '
    '"param": string, "current_value": number, "proposed_value": number, "rationale": string, '
    '"evidence": [{"metric": string, "room_code": string, "value": number}], '
    '"expected_effect": string}]}'
)
SUGGEST_TASK = (
    "GÖREV: Tasarrufu artıracak ya da hatalı kapatmayı azaltacak en fazla 3 parametre "
    "değişikliği öner. rationale ve expected_effect Türkçe olsun."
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
    ctx: SuggestionContext, rules: Mapping[str, RuleConfig], client: LLMClient
) -> SuggestionResult:
    context = dict(ctx)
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
