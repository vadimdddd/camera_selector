"""Визуализация, сравнение и текстовый отчёт."""
import csv
import math

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False

from .calc import (
    calculate_depth_of_field, check_bandwidth, choose_sensor_rotation, needs_color_camera,
)
from .catalogs import CAMERA_DATABASE
from .selection import (
    FIT_FULL, FIT_LIMITED, camera_can_meet_ip, select_camera_system,
)

COMPARISON_HEADERS = [
    "#", "Камера", "Разрешение", "FPS", "Интерфейс", "Сенсор",
    "Объектив", "FOV", "DOF", "Свет", "Цена", "Соответствие", "Ограничения",
]

# ==============================================================================
# РАЗДЕЛ 7: ВИЗУАЛИЗАЦИЯ
# ==============================================================================

def visualize_recommendation(rec, req, filename="recommendation_plots.png"):
    if not MATPLOTLIB_AVAILABLE or not rec.variants:
        return None

    variant = rec.variants[len(rec.variants) // 2]

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    ax1 = axes[0, 0]
    angles = ['HFOV', 'VFOV', 'DFOV']
    values = [variant.hfov_deg, variant.vfov_deg, variant.dfov_deg]
    bars = ax1.bar(angles, values, color=['#4C72B0', '#55A868', '#C44E52'])
    ax1.set_ylabel('Угол (°)')
    ax1.set_title('Углы обзора')
    for bar, val in zip(bars, values):
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
                 f'{val:.1f}°', ha='center', fontsize=10)

    ax2 = axes[0, 1]
    distances = np.linspace(req.working_distance_mm * 0.5,
                            req.working_distance_mm * 2.0, 50)
    dofs = [calculate_depth_of_field(variant.focal_length_mm, variant.aperture, d)
            for d in distances]
    ax2.plot(distances, dofs, color='#4C72B0', linewidth=2)
    ax2.axvline(req.working_distance_mm, color='red', linestyle='--',
                label=f'Рабочая: {req.working_distance_mm} мм')
    ax2.axhline(variant.depth_of_field_mm, color='green', linestyle=':',
                label=f'DOF: {variant.depth_of_field_mm} мм')
    ax2.set_xlabel('Дистанция (мм)')
    ax2.set_ylabel('DOF (мм)')
    ax2.set_title('DOF')
    ax2.legend(fontsize=8)
    ax2.grid(True, alpha=0.3)

    ax3 = axes[1, 0]
    labels = ['Камера', 'Объектив']
    sizes = [variant.camera_price_usd, variant.lens_price_usd]
    if variant.lighting_price_usd > 0:
        labels.append('Освещение')
        sizes.append(variant.lighting_price_usd)
    if variant.housing_price_usd > 0:
        labels.append('Кожух')
        sizes.append(variant.housing_price_usd)
    if sum(sizes) > 0:
        ax3.pie(sizes, labels=labels, autopct='%1.1f%%', startangle=90)
        ax3.set_title(
            f"Цена: {format_catalog_price(variant.total_price_usd, rec.catalog_verified_on)}"
        )
    else:
        ax3.text(0.5, 0.5, 'Нет данных', ha='center', va='center')

    ax4 = axes[1, 1]
    ax4.set_xlim(-req.fov_width_mm, req.fov_width_mm)
    ax4.set_ylim(0, req.working_distance_mm * 1.2)
    ax4.axhline(y=0, color='black', linewidth=2)
    tilt_rad = math.radians(rec.camera_tilt_deg)
    cam_x = req.working_distance_mm * math.tan(tilt_rad)
    cam_y = req.working_distance_mm
    ax4.plot(cam_x, cam_y, 'ro', markersize=12)
    ax4.plot([cam_x, -rec.fov_edge_near_mm / 2], [cam_y, 0], 'b--', alpha=0.5)
    ax4.plot([cam_x, rec.fov_edge_far_mm / 2], [cam_y, 0], 'r--', alpha=0.5)
    ax4.set_xlabel('Ширина (мм)')
    ax4.set_ylabel('Дистанция (мм)')
    ax4.set_title(f'Наклон: {rec.camera_tilt_deg}°, искажения: {rec.perspective_distortion_pct:.1f}%')
    ax4.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(filename, dpi=100, bbox_inches='tight')
    plt.close()
    print(f"Графики сохранены: {filename}")
    return filename


# ==============================================================================
# РАЗДЕЛ 8: СРАВНЕНИЕ КОНФИГУРАЦИЙ
# ==============================================================================

def compare_configurations(configs, names):
    if not configs:
        return "Нет конфигураций."

    lines = ["=" * 110, "СРАВНЕНИЕ КОНФИГУРАЦИЙ", "=" * 110]

    header = f"{'Параметр':<28}"
    for name in names:
        header += f"{name:<25}"
    lines.append(header)
    lines.append("-" * 110)

    def mid(c):
        return c.variants[len(c.variants) // 2] if c.variants else None

    rows = [
        ("Камера", [(mid(c).camera_model[:22] if mid(c) else "—") for c in configs]),
        ("FPS", [str(c.fps_required) for c in configs]),
        ("Свет", ["не нужен" if c.lighting_decision == "not_needed" else "нужен" for c in configs]),
        ("Итого", [(
            format_catalog_price(mid(c).total_price_usd, c.catalog_verified_on)
            if mid(c) else "—"
        ) for c in configs]),
    ]

    for label, values in rows:
        line = f"{label:<28}"
        for val in values:
            line += f"{val:<25}"
        lines.append(line)

    lines.append("=" * 110)
    return "\n".join(lines)


def export_comparison_to_csv(configs, names, filename="comparison.csv"):
    if not configs:
        return

    def mid(c):
        return c.variants[len(c.variants) // 2] if c.variants else None

    with open(filename, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Параметр"] + names)
        writer.writerow(["Камера"] + [(mid(c).camera_model if mid(c) else "—") for c in configs])
        writer.writerow(["FPS"] + [str(c.fps_required) for c in configs])
        writer.writerow(["Итого"] + [(
            format_catalog_price(mid(c).total_price_usd, c.catalog_verified_on)
            if mid(c) else "—"
        ) for c in configs])
    print(f"Сравнение сохранено: {filename}")


# ==============================================================================
# РАЗДЕЛ 9: ВЫВОД
# ==============================================================================

def _oriented_resolution(camera, req_w, req_h, allow_rotate=True):
    res_w, res_h = camera["resolution"]
    if camera.get("type") == "line" or not allow_rotate:
        return res_w, res_h, False
    rotation = choose_sensor_rotation(res_w, res_h, req_w, req_h)
    if rotation:
        return res_h, res_w, True
    return res_w, res_h, False


def _camera_meets_task(camera, req, rec) -> bool:
    req_w, req_h = rec.required_width_px, rec.required_height_px
    scan_mode = req.scan_mode if req.scan_mode in ("area", "line") else "area"
    if scan_mode == "line":
        if camera.get("type") != "line" or camera["resolution"][0] < req_w:
            return False
    else:
        if camera.get("type") == "line":
            return False
        if choose_sensor_rotation(camera["resolution"][0], camera["resolution"][1], req_w, req_h) is None:
            return False
    if camera["max_fps"] < rec.fps_required:
        return False
    if needs_color_camera(req) and camera.get("mono_color") != "Color":
        return False
    if (scan_mode == "line" or (req.is_moving and req.line_speed_mm_s > 0)) and camera.get("shutter") != "Global":
        return False
    _, _, bandwidth_ok, _ = check_bandwidth(camera, rec.fps_required)
    if not bandwidth_ok:
        return False
    if req.min_ip_rating and not camera_can_meet_ip(camera, req.min_ip_rating):
        return False
    return True


def _camera_similarity_key(camera, req, rec):
    req_w = max(rec.required_width_px, 1)
    req_h = max(rec.required_height_px, 1)
    scan_mode = req.scan_mode if req.scan_mode in ("area", "line") else "area"
    oriented_w, oriented_h, _ = _oriented_resolution(
        camera, req_w, req_h, allow_rotate=(scan_mode != "line")
    )
    if scan_mode == "line":
        res_factor = oriented_w / req_w
    else:
        res_factor = min(oriented_w / req_w, oriented_h / req_h)
    fps_factor = camera["max_fps"] / max(rec.fps_required, 1.0)
    meets = _camera_meets_task(camera, req, rec)
    return (
        0 if meets else 1,
        abs(res_factor - 1.0),
        abs(min(fps_factor, 4.0) - 1.0),
        camera.get("price_usd", 0),
    )


def _kit_similarity_key(variant, rec):
    req_w = max(rec.required_width_px, 1)
    req_h = max(rec.required_height_px, 1)
    res_w, res_h = variant.resolution
    if variant.rotated:
        res_w, res_h = res_h, res_w
    if variant.camera_type == "line":
        res_factor = res_w / req_w
    else:
        res_factor = min(res_w / req_w, res_h / max(req_h, 1))
    fov_gap = abs(variant.fov_reserve_width_pct) + abs(variant.fov_reserve_height_pct)
    return (abs(res_factor - 1.0), fov_gap, variant.total_price_usd)


def _short_lens_name(lens_model: str) -> str:
    return (lens_model or "—").split(" (")[0]


def format_catalog_price(amount, verified_on="") -> str:
    """Цена каталога с датой, на которую она записана."""
    date = verified_on or "2026-12-21"
    return f"${float(amount):.0f}, актуально на {date}"


def _camera_status(camera, rec, req) -> str:
    model = f"{camera['vendor']} {camera['model']}"
    if model in rec.skip_notes:
        return rec.skip_notes[model]
    req_w, req_h = rec.required_width_px, rec.required_height_px
    scan_mode = req.scan_mode if req.scan_mode in ("area", "line") else "area"
    if scan_mode == "line" and camera.get("type") != "line":
        return "нужна линейная камера"
    if scan_mode != "line" and camera.get("type") == "line":
        return "нужна area-камера"
    if needs_color_camera(req) and camera.get("mono_color") != "Color":
        return "нужна цветная камера"
    if (scan_mode == "line" or (req.is_moving and req.line_speed_mm_s > 0)) and camera.get("shutter") != "Global":
        return "нужен Global Shutter"
    oriented_w, oriented_h, _ = _oriented_resolution(
        camera, req_w, req_h, allow_rotate=(scan_mode != "line")
    )
    if scan_mode == "line":
        if oriented_w < req_w:
            return f"разрешение {oriented_w} px по ширине, нужно {req_w}"
    elif oriented_w < req_w or oriented_h < req_h:
        return f"разрешение {oriented_w}×{oriented_h}, нужно {req_w}×{req_h}"
    if camera["max_fps"] < rec.fps_required:
        return f"FPS {camera['max_fps']:.0f} ниже требуемых {rec.fps_required:.0f}"
    _, _, bandwidth_ok, _ = check_bandwidth(camera, rec.fps_required)
    if not bandwidth_ok:
        return f"{camera['interface']} не тянет трафик"
    if req.min_ip_rating and not camera_can_meet_ip(camera, req.min_ip_rating):
        return f"нет IP{req.min_ip_rating}"
    return "нет полного комплекта"


def _kit_fov_text(variant) -> str:
    if variant.camera_type == "line":
        return f"{variant.actual_fov_width_mm:.0f} мм"
    return f"{variant.actual_fov_width_mm:.0f}×{variant.actual_fov_height_mm:.0f}"


def build_comparison_rows(rec, req) -> list:
    """Все собранные комплекты: сначала полностью подходящие, затем с ограничениями."""
    kits = list(rec.comparison_kits or rec.variants)
    rows = []
    for variant in kits:
        limitations = list(variant.limitations or [])
        fit_status = variant.fit_status or (FIT_FULL if not limitations else FIT_LIMITED)
        rows.append({
            "camera_model": variant.camera_model,
            "resolution": f"{variant.resolution[0]}×{variant.resolution[1]}",
            "fps": f"{variant.fps_max:.0f}",
            "interface": variant.interface,
            "sensor": variant.sensor_format,
            "lens": _short_lens_name(variant.lens_model),
            "fov": _kit_fov_text(variant),
            "dof": f"{variant.depth_of_field_mm:.1f}",
            "light": variant.lighting_model or "—",
            "price": format_catalog_price(variant.total_price_usd, rec.catalog_verified_on),
            "status": fit_status,
            "limitations": "; ".join(limitations) if limitations else "—",
            "variant": variant,
        })
    return rows


def comparison_table_data(rec, req) -> list:
    table = []
    for index, row in enumerate(build_comparison_rows(rec, req), 1):
        table.append([
            index,
            row["camera_model"],
            row["resolution"],
            row["fps"],
            row["interface"],
            row["sensor"],
            row["lens"],
            row["fov"],
            row["dof"],
            row["light"],
            row["price"],
            row["status"],
            row["limitations"],
        ])
    return table


def format_comparison_table(rec, req) -> str:
    rows = build_comparison_rows(rec, req)
    lines = [
        "",
        f"СРАВНЕНИЕ {len(rows)} КОМПЛЕКТОВ",
        "-" * 180,
        (
            f"{'#':<3} {'Камера':<32} {'Разрешение':<12} {'FPS':<5} "
            f"{'Интерф.':<7} {'Сенсор':<7} {'Объектив':<26} {'FOV':<11} "
            f"{'DOF':<6} {'Цена':<32} {'Соответствие'}"
        ),
        "-" * 180,
    ]
    if not rows:
        lines.append("Нет комплектов для сравнения.")
        return "\n".join(lines)
    for index, row in enumerate(rows, 1):
        lines.append(
            f"{index:<3} {row['camera_model'][:32]:<32} {row['resolution']:<12} {row['fps']:<5} "
            f"{row['interface']:<7} {row['sensor']:<7} {row['lens'][:26]:<26} {row['fov']:<11} "
            f"{row['dof']:<6} {row['price']:<32} {row['status']}"
        )
        lines.append(f"     Свет: {row['light']} | Ограничения: {row['limitations']}")
    full = sum(1 for row in rows if row["status"] == FIT_FULL)
    limited = len(rows) - full
    lines.append("-" * 180)
    lines.append(
        f"Полностью подходят: {full}. С ограничениями: {limited}. Всего комплектов: {len(rows)}."
    )
    return "\n".join(lines)


def format_recommendation_text(rec, req) -> str:
    lines = []
    lines.append("=" * 90)
    lines.append("РЕКОМЕНДАЦИЯ ПО КАМЕРЕ, ОБЪЕКТИВУ И ОСВЕЩЕНИЮ")
    lines.append("=" * 90)

    lines.append(f"\nВХОДНЫЕ ТРЕБОВАНИЯ:")
    lines.append(f"  Размер объекта/дефекта: {req.defect_size_mm} мм, {req.defect_type.value}")
    lines.append(f"  Материал: {req.material.value}, {req.reflectivity.value}")
    lines.append(f"  FOV: {req.fov_width_mm}×{req.fov_height_mm} мм")
    lines.append(f"  Рабочая дистанция: {req.working_distance_mm} мм")
    lines.append(f"  Скорость: {req.line_speed_mm_s} мм/с")
    lines.append(f"  Движение: {'да' if req.is_moving else 'нет'}")
    lines.append(f"  Тип задачи: {req.task_type}")
    if req.task_type == "tracking":
        lines.append(f"  Скорость объекта: {req.object_speed_mm_s} мм/с")
        lines.append(f"  Допустимое смещение: {req.shift_ratio} × размера")
    lines.append(f"  Угол наклона камеры: {req.camera_tilt_deg}°")
    lines.append(f"  Дистанция сервера: {req.server_distance_m} м")
    lines.append(f"  Освещение в цеху: {req.ambient_light}")
    lines.append(f"  Режим света: {req.lighting_mode}")
    if req.min_ip_rating:
        lines.append(f"  Мин. IP камеры: IP{req.min_ip_rating}")

    lines.append(f"\n--- ОБЩИЕ ПАРАМЕТРЫ ---")
    lines.append(
        f"  Требуемое разрешение: {rec.required_width_px}×{rec.required_height_px} px"
    )
    lines.append(f"  Требуемый FPS: {rec.fps_required}")
    lines.append(f"  Макс. выдержка: {rec.max_exposure_time_ms} мс")
    lines.append(f"  Камер для зоны: {rec.num_cameras_actual}")
    if rec.num_cameras_notes:
        lines.append(f"  {rec.num_cameras_notes}")
    if rec.fov_split_w > 1 or rec.fov_split_h > 1:
        lines.append(f"  Дробление FOV: {rec.fov_split_w}×{rec.fov_split_h}")
    if rec.catalog_verified_on:
        lines.append(f"  Каталог сверен: {rec.catalog_verified_on}")
        lines.append(
            f"  Цены каталога актуальны на {rec.catalog_verified_on}."
        )

    lines.append(f"\n--- РЕШЕНИЕ О СВЕТЕ ---")
    if rec.lighting_decision == "not_needed":
        lines.append(f"  ✅ Дополнительный свет: НЕ ТРЕБУЕТСЯ")
        lines.append(f"  Обоснование: {rec.lighting_reason}")
    elif rec.lighting_decision == "borderline":
        lines.append(f"  ⚠️ Свет на грани: {rec.lighting_reason}")
        lines.append(f"  Требуемая освещённость: {rec.required_illuminance_lux} лк")
    else:
        lines.append(f"  💡 Дополнительный свет: НУЖЕН")
        lines.append(f"  Обоснование: {rec.lighting_reason}")
        lines.append(f"  Требуемая освещённость: {rec.required_illuminance_lux} лк")
        lines.append(f"  Тип: {rec.lighting_notes}")
    if rec.lighting_mode_used == "strobe":
        lines.append(
            f"  Строб: импульс {rec.strobe_pulse_us:.0f} мкс, "
            f"скважность {rec.strobe_duty_pct:.2f}%, "
            f"пик {rec.strobe_peak_available_w:.0f} Вт "
            f"при требовании {rec.strobe_peak_required_w:.0f} Вт"
        )
    if rec.lighting_count > 1:
        lines.append(f"  Светильников: {rec.lighting_count}")

    lines.append(f"\n{'=' * 100}")
    lines.append(f"ВАРИАНТЫ КОМПЛЕКТОВ ({len(rec.variants)})")
    lines.append(f"{'=' * 100}")
    lines.append(format_comparison_table(rec, req))

    # Если ничего не найдено — подсказки
    if not rec.variants:
        lines.append("")
        lines.append("⚠️  НЕ НАЙДЕНО НИ ОДНОЙ КАМЕРЫ ПОД ТРЕБОВАНИЯ")
        lines.append("")
        lines.append("ВОЗМОЖНЫЕ ПРИЧИНЫ:")

        req_w = rec.required_width_px
        req_h = rec.required_height_px
        if rec.warnings:
            lines.append("ПРЕДУПРЕЖДЕНИЯ:")
            for warning in rec.warnings:
                lines.append(f"  - {warning}")
            lines.append("")

        # Максимум среди area-камер в базе
        max_area_res_w = max(
            (c['resolution'][0] for c in CAMERA_DATABASE
             if c.get('type') != 'line'),
            default=0
        )
        max_area_res_h = max(
            (c['resolution'][1] for c in CAMERA_DATABASE
             if c.get('type') != 'line'),
            default=0
        )

        if req_w > max_area_res_w or req_h > max_area_res_h:
            lines.append(f"  1. Требуемое разрешение {req_w}×{req_h} px")
            lines.append(f"     превышает максимум базы {max_area_res_w}×"
                         f"{max_area_res_h} px")
            lines.append(f"     Решение: уменьшите FOV или увеличьте "
                         f"размер дефекта")

        # Проверяем FOV
        if req.defect_size_mm < 0.5:
            # Реальный максимум FOV = макс. разрешение / (пикс на мм)
            px_per_mm = req.min_pixels_per_defect / max(req.defect_size_mm, 0.001)
            max_fov_w = int(max_area_res_w / px_per_mm) if px_per_mm > 0 else 0
            max_fov_h = int(max_area_res_h / px_per_mm) if px_per_mm > 0 else 0

            # Сохраняем пропорции как в задаче
            if max_fov_w > 0 and max_fov_h > 0:
                aspect = req.fov_width_mm / max(req.fov_height_mm, 1)
                if aspect > 1:
                    max_fov_h = int(max_fov_w / aspect)
                else:
                    max_fov_w = int(max_fov_h * aspect)

            lines.append(f"  2. Дефект {req.defect_size_mm} мм — очень мелкий")
            lines.append(f"     Для FOV {req.fov_width_mm}×{req.fov_height_mm} мм")
            if max_fov_w > 0 and max_fov_h > 0:
                lines.append(f"     рекомендуем уменьшить FOV до "
                             f"{max_fov_w}×{max_fov_h} мм")
            lines.append(f"     (макс. разрешение area-камер {max_area_res_w}×"
                         f"{max_area_res_h} px)")

        # Проверяем свет
        if rec.required_illuminance_lux > 50000:
            lines.append(f"  3. Требуется свет {rec.required_illuminance_lux:.0f} лк —")
            lines.append(f"     это очень много (прямое солнце ~100 000 лк)")
            lines.append(f"     Решение: импульсный стробоскоп ИЛИ "
                         f"уменьшение FOV")

        # Проверяем FPS
        if rec.fps_required > 200:
            lines.append(f"  4. Требуемый FPS {rec.fps_required:.0f} — очень высокий")
            lines.append(f"     Решение: снизить скорость объекта или "
                         f"увеличить часть кадра между кадрами")

        lines.append("")
        lines.append("ЧТО ПОПРОБОВАТЬ:")
        lines.append(f"  • Уменьшить FOV: --fov-width {int(req.fov_width_mm/2)} "
                     f"--fov-height {int(req.fov_height_mm/2)}")
        lines.append(f"  • Увеличить размер дефекта: --defect-size "
                     f"{req.defect_size_mm * 2}")
        lines.append(f"  • Уменьшить мин. пикселей: --min-pixels "
                     f"{max(2, req.min_pixels_per_defect - 1)}")

    shown_variants = list(rec.variants)

    # Определяем группы
    group1 = [v for v in shown_variants if v.overall_factor <= 1.10]
    group2 = [v for v in shown_variants if 1.10 < v.overall_factor <= 1.20]
    group3 = [v for v in shown_variants if v.overall_factor > 1.20]

    # Сортируем по цене
    group1.sort(key=lambda v: v.total_price_usd)
    group2.sort(key=lambda v: v.total_price_usd)
    group3.sort(key=lambda v: v.total_price_usd)

    def print_group(title, group, emoji):
        if not group:
            return
        lines.append(f"\n{emoji} {title} ({len(group)} камер)")
        lines.append("-" * 100)

        header = (
            f"{'#':<4} "
            f"{'Модель':<30} "
            f"{'Разр.':<11} "
            f"{'FPS':<6} "
            f"{'Запас':<8} "
            f"{'Интерфейс':<10} "
            f"{'Трафик':<10} "
            f"{'Цена':<32} "
            f"{'FOV':<4} "
            f"{'Цвет':<6}"
        )
        lines.append(header)
        lines.append("-" * 110)

        for i, v in enumerate(group, 1):
            res_str = f"{v.resolution[0]}×{v.resolution[1]}"
            fov_ok = "да" if v.fov_covers_required else "мало"
            model_short = v.camera_model[:30]

            line = (
                f"{i:<4} "
                f"{model_short:<30} "
                f"{res_str:<11} "
                f"{v.fps_max:<6.0f} "
                f"×{v.overall_factor:<7.2f} "
                f"{v.interface:<10} "
                f"{f'{int(v.bandwidth_mbps)}M':<10} "
                f"{format_catalog_price(v.total_price_usd, rec.catalog_verified_on):<32} "
                f"{fov_ok:<4} "
                f"{v.spectrum:<6}"
            )
            lines.append(line)
            lines.append(
                f"     Объектив: {v.lens_model} | "
                f"DOF {v.depth_of_field_mm:.1f} мм | "
                f"камер {v.num_cameras}"
            )
            rotate_note = " | поворот 90°" if v.rotated else ""
            if v.camera_type == "line":
                fov_text = (
                    f"FOV факт {v.actual_fov_width_mm:.0f} мм по ширине | "
                    f"запас {v.fov_reserve_width_pct:+.0f}%"
                )
            else:
                fov_text = (
                    f"FOV факт {v.actual_fov_width_mm:.0f}×{v.actual_fov_height_mm:.0f} мм | "
                    f"запас {v.fov_reserve_width_pct:+.0f}% / {v.fov_reserve_height_pct:+.0f}%"
                )
            lines.append(
                f"     Свет: {v.lighting_model} | "
                f"{fov_text}"
                f"{rotate_note}"
            )
            if v.housing_model:
                lines.append(
                    f"     Кожух: {v.housing_model} | IP станции {v.station_ip_rating}"
                )
            for warning in v.warnings:
                if warning not in rec.warnings:
                    lines.append(f"     ! {warning}")

    print_group("МИНИМАЛЬНЫЙ ЗАПАС (до ×1.10)", group1, "🟢")
    print_group("УМЕРЕННЫЙ ЗАПАС (×1.11–1.20)", group2, "🟡")
    print_group("С ЗАПАСОМ (>×1.20)", group3, "🔴")

    if rec.variants and rec.warnings:
        lines.append("\nПРЕДУПРЕЖДЕНИЯ:")
        for warning in rec.warnings:
            lines.append(f"  - {warning}")

    lines.append("\n" + "=" * 100)
    return "\n".join(lines)


def print_recommendation(rec, req):
    print(format_recommendation_text(rec, req))


