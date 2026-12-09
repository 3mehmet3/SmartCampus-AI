from typing import Any

from smartcore.types import DecisionRecord, Explanation

STATE_TR = {"occupied": "dolu", "vacant": "boş", "unknown": "bilinmiyor"}


def template_explanation(record: DecisionRecord) -> Explanation:
    inputs, params = record["inputs"], record["params"]
    device = "fan" if "-FAN-" in record["device_code"] else "ışık"
    on = record["action"] == "turn_on"
    reason = _reason(record["rule_code"], record["action"], inputs, params)

    if record["executed"]:
        verb = "açıldı" if on else "kapatıldı"
        summary = f"{record['room_code']} odasında {device} {verb}: {reason}."
    else:
        verb = "açılacaktı" if on else "kapatılacaktı"
        why = _suppression(record["suppressed_by"], params)
        summary = f"{record['room_code']} odasında {device} {verb} ama uygulanmadı: {why}."

    reasons = [
        f"Kural {record['rule_code']}: {reason}.",
        f"Oda doluluğu: {STATE_TR.get(inputs.get('occupancy_state'), 'bilinmiyor')}.",
        f"Ders saati: {'evet' if inputs.get('in_lecture') else 'hayır'}.",
    ]
    if not record["executed"]:
        reasons.append(f"Bastırma nedeni: {_suppression(record['suppressed_by'], params)}.")

    gaps = []
    if inputs.get("occupancy_state") == "unknown":
        gaps.append("Hareket sensöründen güncel veri gelmiyor.")
    if inputs.get("lux") is None:
        gaps.append("Işık seviyesi verisi yok.")
    if inputs.get("temperature_c") is None:
        gaps.append("Sıcaklık verisi yok.")
    return {"summary": summary, "reasons": reasons, "data_gaps": gaps}


def _reason(rule: str, action: str, inputs: dict[str, Any], params: dict[str, Any]) -> str:
    minutes = inputs.get("minutes_since_motion")
    since = f"{_num(minutes)} dakikadır hareket yok" if minutes is not None else "hareket yok"
    if rule == "R01":
        timeout = params.get(
            "lecture_vacancy_timeout_min" if inputs.get("in_lecture") else "vacancy_timeout_min"
        )
        return f"{since}, {_num(timeout)} dakikalık süre dolduğu için oda boş sayıldı"
    if rule == "R05":
        lux = _num(inputs.get("lux"))
        if action == "turn_on":
            limit = _num(params["lux_on_below"])
            return f"oda dolu ve ışık seviyesi {lux} lux, {limit} lux altında"
        return f"ışık seviyesi {lux} lux, {_num(params['lux_off_above'])} lux üstünde"
    if rule == "R06":
        if inputs.get("occupancy_state") == "vacant":
            return "oda boş olduğu için fan gerekmiyor"
        temp = _num(inputs.get("temperature_c"))
        if action == "turn_on":
            return f"oda dolu ve sıcaklık {temp} °C, {_num(params['fan_on_above_c'])} °C üstünde"
        return f"sıcaklık {temp} °C, {_num(params['fan_off_below_c'])} °C altında"
    if rule == "R07":
        timeout = _num(params.get("after_hours_timeout_min"))
        return f"ders saati dışında {since}; {timeout} dakikalık süre doldu"
    return "kural koşulu sağlandı"


def _suppression(suppressed_by: str | None, params: dict[str, Any]) -> str:
    if suppressed_by == "override_active":
        return "cihazda etkin bir manuel müdahale var"
    if suppressed_by == "min_toggle_interval":
        interval = params.get("min_toggle_interval_s")
        if interval is None:
            return "fan çok kısa süre önce durum değiştirdi"
        return f"fan en az {_num(interval)} saniye arayla açılıp kapanabilir"
    return "bilinmeyen neden"


def _num(v: Any) -> str:
    if v is None:
        return "bilinmeyen"
    if float(v).is_integer():
        return str(int(v))
    return str(v).replace(".", ",")
