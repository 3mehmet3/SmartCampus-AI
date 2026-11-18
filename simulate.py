import json
from pathlib import Path


def compare(classroom, scheduled_hours, occupied_hours):
    total_power_kw = sum(device["power_w"] for device in classroom["devices"]) / 1000
    scheduled_kwh = total_power_kw * scheduled_hours
    occupancy_kwh = total_power_kw * occupied_hours
    return {
        "classroom_id": classroom["id"],
        "scheduled_kwh": round(scheduled_kwh, 3),
        "occupancy_kwh": round(occupancy_kwh, 3),
        "estimated_savings_kwh": round(scheduled_kwh - occupancy_kwh, 3),
        "reason": (
            "Ders saatinde doluluk algılanmadı."
            if occupied_hours == 0
            else "Cihazlar yalnızca sınıf doluyken çalıştı."
        ),
    }


if __name__ == "__main__":
    data_path = Path(__file__).parent / "data" / "classrooms.json"
    classrooms = json.loads(data_path.read_text(encoding="utf-8"))
    occupied_hours_by_room = {"A-101": 0, "B-201": 2, "C-301": 3}
    results = [
        compare(classroom, 3, occupied_hours_by_room[classroom["id"]])
        for classroom in classrooms
    ]
    print(json.dumps(results, ensure_ascii=False, indent=2))
