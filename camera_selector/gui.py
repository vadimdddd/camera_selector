"""GUI на Gradio."""
import json
from pathlib import Path

try:
    import gradio as gr
    GRADIO_AVAILABLE = True
except ImportError:
    GRADIO_AVAILABLE = False

from .catalogs import AMBIENT_LIGHT_LUX, AVAILABLE_LENS_MOUNTS, ROOT_DIR
from .export import export_to_csv, export_to_pdf
from .models import (
    BudgetLevel, Contrast, CustomerRequirements, DefectType, LensMount, Material,
    Reflectivity,
)
from .report import (
    COMPARISON_HEADERS, compare_configurations, comparison_table_data,
    format_recommendation_text, visualize_recommendation,
)
from .selection import select_camera_system

# ==============================================================================
# РАЗДЕЛ 12: GUI НА GRADIO
# ==============================================================================

OUTPUT_DIR = ROOT_DIR / "gui_output"


def _requirements_from_ui(
    defect_size_mm, defect_type, material, reflectivity, contrast,
    fov_width_mm, fov_height_mm, working_distance_mm,
    line_speed_mm_s, part_spacing_mm, images_per_part, is_moving,
    min_pixels_per_defect, ambient_light, budget, num_cameras,
    preferred_mount, camera_tilt_deg, server_distance_m,
    task_type, object_speed, shift_ratio, lighting_mode, scan_mode,
    min_ip_rating, total_area_width_m, total_area_height_m, overlap_pct,
):
    area_w = float(total_area_width_m or 0)
    area_h = float(total_area_height_m or 0)
    return CustomerRequirements(
        defect_size_mm=float(defect_size_mm),
        defect_type=DefectType(defect_type),
        material=Material(material),
        reflectivity=Reflectivity(reflectivity),
        contrast=Contrast(contrast),
        fov_width_mm=float(fov_width_mm),
        fov_height_mm=float(fov_height_mm),
        working_distance_mm=float(working_distance_mm),
        line_speed_mm_s=float(line_speed_mm_s),
        part_spacing_mm=float(part_spacing_mm),
        images_per_part=int(images_per_part),
        is_moving=bool(is_moving),
        min_pixels_per_defect=int(min_pixels_per_defect),
        ambient_light=ambient_light,
        budget=BudgetLevel(budget),
        num_cameras=int(num_cameras),
        preferred_mount=LensMount(preferred_mount),
        camera_tilt_deg=float(camera_tilt_deg),
        server_distance_m=float(server_distance_m),
        task_type=task_type,
        object_speed_mm_s=float(object_speed),
        shift_ratio=float(shift_ratio),
        lighting_mode=lighting_mode,
        scan_mode=scan_mode,
        min_ip_rating=int(min_ip_rating or 0),
        total_area_width_m=area_w if area_w > 0 else None,
        total_area_height_m=area_h if area_h > 0 else None,
        overlap_pct=float(overlap_pct or 20.0),
    )


def build_gradio_interface():
    if not GRADIO_AVAILABLE:
        print("Gradio не установлен.")
        return None

    def calculate_ui(*args):
        try:
            req = _requirements_from_ui(*args[:28])
            export_pdf, export_csv, export_plots = bool(args[28]), bool(args[29]), bool(args[30])
            rec = select_camera_system(req)
            text = format_recommendation_text(rec, req)
            table = comparison_table_data(rec, req)
            pdf_path = csv_path = plot_path = None
            if export_pdf or export_csv or export_plots:
                OUTPUT_DIR.mkdir(exist_ok=True)
            if export_plots:
                plot_path = visualize_recommendation(
                    rec, req, filename=str(OUTPUT_DIR / "recommendation_plots.png")
                )
            if export_pdf:
                pdf_path = str(OUTPUT_DIR / "camera_recommendation.pdf")
                export_to_pdf(rec, req, filename=pdf_path, plot_filename=plot_path)
            if export_csv:
                csv_path = str(OUTPUT_DIR / "camera_recommendation.csv")
                export_to_csv(rec, req, filename=csv_path)
            return table, text, pdf_path, csv_path, plot_path
        except Exception as e:
            import traceback
            return [], f"ОШИБКА: {e}\n\n{traceback.format_exc()}", None, None, None

    def compare_ui(compare_file):
        try:
            if compare_file:
                file_path = compare_file if isinstance(compare_file, str) else getattr(compare_file, "name", "")
                payload = json.loads(Path(file_path).read_text(encoding="utf-8"))
            else:
                payload = json.loads((ROOT_DIR / "configs.json").read_text(encoding="utf-8"))
            configs = []
            names = []
            from .cli import _requirements_from_dict
            for index, item in enumerate(payload, 1):
                names.append(item.get("name", f"Сцена {index}"))
                configs.append(select_camera_system(_requirements_from_dict(item)))
            return compare_configurations(configs, names)
        except Exception as e:
            import traceback
            return f"ОШИБКА: {e}\n\n{traceback.format_exc()}"

    with gr.Blocks(title="Camera & Lighting Selector") as interface:
        gr.Markdown("# Подбор камеры и освещения")

        with gr.Row():
            with gr.Column():
                gr.Markdown("### Объект")
                defect_size = gr.Number(label="Размер (мм)", value=0.5)
                defect_type = gr.Dropdown(choices=[d.value for d in DefectType],
                                          label="Тип дефекта", value=DefectType.DISPLACEMENT.value)
                material = gr.Dropdown(choices=[m.value for m in Material],
                                       label="Материал", value=Material.METAL.value)
                reflectivity = gr.Dropdown(choices=[r.value for r in Reflectivity],
                                           label="Отражательность", value=Reflectivity.SEMI_MATTE.value)
                contrast = gr.Dropdown(choices=[c.value for c in Contrast],
                                       label="Контраст", value=Contrast.DARK_ON_LIGHT.value)

            with gr.Column():
                gr.Markdown("### Геометрия")
                fov_w = gr.Number(label="FOV ширина (мм)", value=500)
                fov_h = gr.Number(label="FOV высота (мм)", value=300)
                working_dist = gr.Number(label="Рабочая дистанция (мм)", value=800)
                line_speed = gr.Number(label="Скорость (мм/с)", value=0)
                part_spacing = gr.Number(label="Расстояние (мм)", value=200)
                images_per_part = gr.Number(label="Кадров на объект", value=1)
                is_moving = gr.Checkbox(label="Движется", value=False)
                total_area_w = gr.Number(label="Зона ширина (м)", value=0)
                total_area_h = gr.Number(label="Зона высота (м)", value=0)
                overlap_pct = gr.Number(label="Перекрытие (%)", value=20)

            with gr.Column():
                gr.Markdown("### Требования")
                min_px = gr.Number(label="Мин. пикселей", value=4)
                ambient = gr.Dropdown(choices=list(AMBIENT_LIGHT_LUX.keys()),
                                      label="Свет в цеху", value="обычный цех")
                budget = gr.Dropdown(choices=[b.value for b in BudgetLevel],
                                     label="Бюджет", value=BudgetLevel.MEDIUM.value)
                num_cam = gr.Number(label="Камер", value=1)
                preferred_mount = gr.Dropdown(choices=AVAILABLE_LENS_MOUNTS,
                                              label="Крепление", value="C")
                tilt = gr.Number(label="Наклон (°)", value=0.0)
                server_dist = gr.Number(label="Сервер (м)", value=3.0)

            with gr.Column():
                gr.Markdown("### Свет и тип")
                task_type = gr.Dropdown(choices=["inspection", "tracking", "detection"],
                                        label="Тип задачи", value="inspection")
                object_speed = gr.Number(label="Скорость объекта (мм/с)", value=0)
                shift_ratio = gr.Number(label="Смещение (доля)", value=0.3)
                lighting_mode = gr.Dropdown(choices=["auto", "on", "off"],
                                            label="Режим света", value="auto")
                scan_mode = gr.Dropdown(choices=["area", "line"],
                                        label="Режим камеры", value="area")
                min_ip = gr.Dropdown(choices=[0, 30, 40, 54, 65, 67],
                                     label="Мин. IP камеры", value=0)
                export_pdf = gr.Checkbox(label="Сохранить PDF", value=False)
                export_csv = gr.Checkbox(label="Сохранить CSV", value=False)
                export_plots = gr.Checkbox(label="Сохранить графики", value=False)

        with gr.Row():
            btn = gr.Button("Рассчитать", variant="primary")
            compare_btn = gr.Button("Сравнить сцены")
        compare_file = gr.File(label="JSON сцен для сравнения", file_types=[".json"])
        comparison = gr.Dataframe(
            headers=COMPARISON_HEADERS,
            label="Сравнение всех комплектов",
            interactive=False,
            wrap=True,
        )
        output = gr.Textbox(label="Результат", lines=60)
        pdf_file = gr.File(label="PDF")
        csv_file = gr.File(label="CSV")
        plot_file = gr.Image(label="Графики")
        compare_output = gr.Textbox(label="Сравнение", lines=12)

        btn.click(
            fn=calculate_ui,
            inputs=[defect_size, defect_type, material, reflectivity, contrast,
                    fov_w, fov_h, working_dist, line_speed, part_spacing,
                    images_per_part, is_moving, min_px, ambient, budget,
                    num_cam, preferred_mount, tilt, server_dist,
                    task_type, object_speed, shift_ratio, lighting_mode,
                    scan_mode, min_ip, total_area_w, total_area_h, overlap_pct,
                    export_pdf, export_csv, export_plots],
            outputs=[comparison, output, pdf_file, csv_file, plot_file],
        )
        compare_btn.click(fn=compare_ui, inputs=[compare_file], outputs=compare_output)

    return interface
