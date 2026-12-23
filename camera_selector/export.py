"""Экспорт PDF и CSV."""
import csv
import os
from pathlib import Path

try:
    from fpdf import FPDF
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    print("ВНИМАНИЕ: fpdf2 не установлена. PDF не будет создан.")

from .catalogs import DATA_DIR
from .report import COMPARISON_HEADERS, comparison_table_data, format_catalog_price

# ==============================================================================
# РАЗДЕЛ 10: ЭКСПОРТ PDF
# ==============================================================================

def _pdf_font_path():
    candidates = [
        DATA_DIR / "fonts" / "DejaVuSans.ttf",
        Path(r"C:\Windows\Fonts\DejaVuSans.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def export_to_pdf(rec, req, filename="camera_recommendation.pdf",
                   plot_filename=None):
    if not PDF_AVAILABLE:
        print("PDF не создан: fpdf2 не установлена.")
        return

    font_path = _pdf_font_path()
    pdf = FPDF()
    pdf.add_page()
    if font_path:
        pdf.add_font("Report", "", str(font_path))
        pdf.add_font("Report", "B", str(font_path))
        title_font = ("Report", "B", 16)
        head_font = ("Report", "B", 12)
        body_font = ("Report", "", 10)
    else:
        title_font = ("Arial", "B", 16)
        head_font = ("Arial", "B", 12)
        body_font = ("Arial", "", 10)

    pdf.set_font(*title_font)
    pdf.cell(0, 10, "Рекомендация по камере, объективу и освещению", align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    def section(title, items):
        pdf.set_font(*head_font)
        pdf.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(*body_font)
        for item in items:
            text = str(item)
            if not font_path:
                text = text.encode("latin-1", "replace").decode("latin-1")
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 6, text)
        pdf.ln(3)

    section("Требования", [
        f"Объект: {req.defect_size_mm} мм, {req.defect_type.value}",
        f"FOV: {req.fov_width_mm}x{req.fov_height_mm} мм",
        f"Рабочая дистанция: {req.working_distance_mm} мм",
        f"Задача: {req.task_type}, режим {req.scan_mode}",
        f"Разрешение: {rec.required_width_px}x{rec.required_height_px} px",
        f"Камер: {rec.num_cameras_actual}",
    ])

    lighting_items = [
        f"Решение: {rec.lighting_decision}",
        f"Обоснование: {rec.lighting_reason}",
    ]
    if rec.lighting_mode_used == "strobe":
        lighting_items.append(
            f"Строб: {rec.strobe_pulse_us:.0f} мкс, скважность {rec.strobe_duty_pct:.2f}%, "
            f"пик {rec.strobe_peak_available_w:.0f} Вт "
            f"при требовании {rec.strobe_peak_required_w:.0f} Вт"
        )
    if rec.lighting_count > 1:
        lighting_items.append(f"Светильников: {rec.lighting_count}")
    section("Свет", lighting_items)

    comparison_rows = comparison_table_data(rec, req)
    comparison_items = [" | ".join(COMPARISON_HEADERS)]
    for row in comparison_rows:
        comparison_items.append(" | ".join(str(cell) for cell in row))
    if comparison_rows:
        section("Сравнение похожих камер", comparison_items)

    shown_variants = list(rec.comparison_kits or rec.variants)
    for i, v in enumerate(shown_variants):
        price = format_catalog_price(v.total_price_usd, rec.catalog_verified_on)
        section(f"Вариант {i+1}", [
            f"Камера: {v.camera_model}",
            f"Объектив: {v.lens_model}",
            f"DOF: {v.depth_of_field_mm} мм",
            f"Свет: {v.lighting_model}",
            f"FOV: {v.actual_fov_width_mm}x{v.actual_fov_height_mm} мм",
            *( [f"Кожух: {v.housing_model}, IP {v.station_ip_rating}"] if v.housing_model else [] ),
            f"Соответствие: {v.fit_status}",
            *( [f"Ограничения: {'; '.join(v.limitations)}"] if v.limitations else [] ),
            f"Итого: {price}",
        ])

    if rec.warnings:
        section("Предупреждения", rec.warnings)

    if plot_filename and os.path.exists(plot_filename):
        pdf.add_page()
        pdf.image(plot_filename, x=10, y=30, w=190)

    pdf.output(filename)
    print(f"\nPDF сохранён: {filename}")


# ==============================================================================
# РАЗДЕЛ 11: ЭКСПОРТ CSV
# ==============================================================================

def export_to_csv(rec, req, filename="camera_recommendation.csv"):
    rows = [
        ["Параметр", "Значение", "Единица"],
        ["--- ТРЕБОВАНИЯ ---", "", ""],
        ["Размер объекта", req.defect_size_mm, "мм"],
        ["FOV ширина", req.fov_width_mm, "мм"],
        ["FOV высота", req.fov_height_mm, "мм"],
        ["Рабочая дистанция", req.working_distance_mm, "мм"],
        ["Тип задачи", req.task_type, ""],
        ["Решение о свете", rec.lighting_decision, ""],
        ["Обоснование света", rec.lighting_reason, ""],
        ["Требуемое разрешение", f"{rec.required_width_px}x{rec.required_height_px}", "px"],
        ["Камер для зоны", rec.num_cameras_actual, "шт"],
        ["Заметки по зоне", rec.num_cameras_notes, ""],
        ["Режим света", rec.lighting_mode_used, ""],
        ["Импульс строба", rec.strobe_pulse_us, "мкс"],
        ["Светильников", rec.lighting_count, "шт"],
        ["Пик строба, расчёт", rec.strobe_peak_required_w, "Вт"],
        ["Пик строба, каталог", rec.strobe_peak_available_w, "Вт"],
        ["Дробление FOV", f"{rec.fov_split_w}x{rec.fov_split_h}", ""],
        ["Каталог сверен", rec.catalog_verified_on, ""],
    ]
    for warning in rec.warnings:
        rows.append(["Предупреждение", warning, ""])

    rows.append(["--- СРАВНЕНИЕ КАМЕР ---", "", ""])
    rows.append(COMPARISON_HEADERS)
    for row in comparison_table_data(rec, req):
        rows.append(row)

    shown_variants = list(rec.comparison_kits or rec.variants)
    for i, v in enumerate(shown_variants):
        rows.append([f"--- ВАРИАНТ {i+1} ---", "", ""])
        rows.append(["Камера", v.camera_model, ""])
        rows.append(["Спектр", v.spectrum, ""])
        rows.append(["Разрешение", f"{v.resolution[0]}x{v.resolution[1]}", "px"])
        rows.append(["FPS max", v.fps_max, "кадр/с"])
        rows.append(["Интерфейс", v.interface, ""])
        rows.append(["Трафик", f"{v.bandwidth_mbps:.0f}", "Мбит/с"])
        rows.append(["Объектив", v.lens_model, ""])
        rows.append(["DOF", v.depth_of_field_mm, "мм"])
        rows.append(["Свет", v.lighting_model, ""])
        if v.housing_model:
            rows.append(["Кожух", v.housing_model, ""])
            rows.append(["IP станции", v.station_ip_rating, ""])
        rows.append(["Камер в комплекте", v.num_cameras, "шт"])
        rows.append(["Соответствие", v.fit_status, ""])
        if v.limitations:
            rows.append(["Ограничения", "; ".join(v.limitations), ""])
        rows.append(["Итого", format_catalog_price(v.total_price_usd, rec.catalog_verified_on), "USD"])
        for warning in v.warnings:
            rows.append(["Предупреждение варианта", warning, ""])

    with open(filename, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerows(rows)

    print(f"CSV сохранён: {filename}")


