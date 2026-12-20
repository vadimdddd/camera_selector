"""Решение о свете и подбор источников."""
from .models import Contrast, DefectType, Material, Reflectivity

# ==============================================================================
# РАЗДЕЛ 4b: ЛОГИКА АВТООПРЕДЕЛЕНИЯ СВЕТА
# ==============================================================================

def decide_lighting_needed(req, exposure_ms, ambient_lux):
    if req.lighting_mode == "off":
        return ("not_needed",
                "Свет отключён пользователем (--lighting off).")
    if req.lighting_mode == "on":
        return ("needed",
                "Свет принудительно включён (--lighting on).")

    if req.task_type in ("tracking", "detection"):
        if req.defect_size_mm >= 10 and ambient_lux >= 200:
            return ("not_needed",
                    f"Задача {req.task_type} для крупного объекта "
                    f"({req.defect_size_mm} мм) при рабочем свете "
                    f"({ambient_lux} лк) — свет не требуется.")
        if req.defect_size_mm >= 10 and ambient_lux < 200:
            return ("needed",
                    f"Задача {req.task_type}, но цех тёмный "
                    f"({ambient_lux} лк) — нужен прожектор.")
        if req.defect_size_mm < 10:
            return ("borderline",
                    f"Объект мелкий ({req.defect_size_mm} мм) — свет желателен.")

    if exposure_ms < 0.5:
        return ("needed",
                f"Очень короткая выдержка ({exposure_ms:.2f} мс) — нужен яркий свет.")

    if req.reflectivity.value == 'зеркальная (полировка, хром)':
        return ("needed",
                "Зеркальная поверхность — нужен купол или коаксиальный свет.")

    if req.defect_size_mm < 0.5:
        return ("needed",
                f"Мелкий дефект ({req.defect_size_mm} мм) — нужен контролируемый свет.")

    if req.defect_size_mm < 2.0 and exposure_ms < 2.0:
        return ("needed",
                f"Мелкий дефект ({req.defect_size_mm} мм) + короткая выдержка "
                f"({exposure_ms:.2f} мс) — нужен свет.")

    if ambient_lux < 100:
        return ("needed",
                f"Тёмный цех ({ambient_lux} лк) — нужен дополнительный свет.")

    if req.defect_size_mm >= 2.0 and exposure_ms >= 2.0 and ambient_lux >= 200:
        return ("not_needed",
                f"Дефект {req.defect_size_mm} мм, выдержка {exposure_ms:.2f} мс, "
                f"рабочий свет {ambient_lux} лк — достаточно.")

    if 0.5 <= req.defect_size_mm < 2.0 and ambient_lux >= 200:
        return ("borderline",
                "На грани — свет желателен, но не обязателен.")

    return ("not_needed",
            "Параметры задачи не требуют дополнительного света.")


