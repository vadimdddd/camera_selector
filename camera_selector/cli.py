"""CLI калькулятора."""
import argparse
import json
import sys

from .catalogs import AVAILABLE_LENS_MOUNTS
from .export import export_to_csv, export_to_pdf
from .gui import GRADIO_AVAILABLE, build_gradio_interface
from .models import (
    BudgetLevel, Contrast, CustomerRequirements, DefectType, LensMount, Material,
    Reflectivity,
)
from .report import (
    compare_configurations, export_comparison_to_csv, print_recommendation,
    visualize_recommendation,
)
from .selection import select_camera_system

# ==============================================================================
# РАЗДЕЛ 13: CLI
# ==============================================================================

def parse_args():
    if len(sys.argv) == 1:
        print("Запустите с --help для справки.")
        sys.exit(0)

    parser = argparse.ArgumentParser(
        prog="check_camera.py",
        description="Калькулятор подбора камеры и освещения (USB3/GigE).",
    )

    parser.add_argument("--defect-size", type=float, default=0.5,
                        help="Размер дефекта, мм.")
    parser.add_argument("--defect-type", type=str, default="displacement",
                        choices=["scratch", "chip", "displacement", "missing", "color", "crack"],
                        help="Тип дефекта.")
    parser.add_argument("--material", type=str, default="metal",
                        choices=["metal", "plastic", "glass", "fabric", "ceramic"],
                        help="Материал объекта.")
    parser.add_argument("--reflectivity", type=str, default="semi_matte",
                        choices=["matte", "semi_matte", "glossy", "mirror"],
                        help="Отражательность поверхности.")
    parser.add_argument("--contrast", type=str, default="dark_on_light",
                        choices=["dark_on_light", "light_on_dark", "color"],
                        help="Контраст дефекта относительно фона.")
    parser.add_argument("--fov-width", type=float, default=500,
                        help="Ширина поля зрения, мм.")
    parser.add_argument("--fov-height", type=float, default=300,
                        help="Высота поля зрения, мм.")
    parser.add_argument("--working-distance", type=float, default=800,
                        help="Рабочая дистанция, мм.")
    parser.add_argument("--line-speed", type=float, default=0,
                        help="Скорость линии, мм/с.")
    parser.add_argument("--part-spacing", type=float, default=200,
                        help="Расстояние между деталями, мм.")
    parser.add_argument("--images-per-part", type=int, default=1,
                        help="Число кадров на одну деталь.")
    parser.add_argument("--is-moving", action="store_true",
                        help="Объект движется: нужен Global Shutter.")
    parser.add_argument("--min-pixels", type=int, default=4,
                        help="Минимум пикселей на дефект.")
    parser.add_argument("--ambient-light", type=str, default="normal",
                        choices=["bright", "normal", "dim", "dark"],
                        help="Освещение цеха.")
    parser.add_argument("--budget", type=str, default="medium",
                        choices=["low", "medium", "high"],
                        help="Бюджет станции: low $3000, medium $10000, high $100000.")
    parser.add_argument("--num-cameras", type=int, default=1,
                        help="Минимальное число камер.")
    parser.add_argument("--mount", type=str, default="C",
                        choices=AVAILABLE_LENS_MOUNTS or ["C", "CS", "M42"],
                        help="Предпочтительное крепление объектива.")
    parser.add_argument("--scan-mode", type=str, default="area",
                        choices=["area", "line"],
                        help="Режим камеры: area или line.")
    parser.add_argument("--min-ip", type=int, default=0,
                        help="Минимальный IP камеры, например 40. 0 — без фильтра.")
    parser.add_argument("--tilt", type=float, default=0.0,
                        help="Наклон камеры, градусы.")
    parser.add_argument("--server-distance", type=float, default=3.0,
                        help="Расстояние до сервера, м.")
    parser.add_argument("--total-area-width", type=float, default=0,
                        help="Ширина зоны покрытия, м. 0 — не задано.")
    parser.add_argument("--total-area-height", type=float, default=0,
                        help="Высота зоны покрытия, м. 0 — не задано.")
    parser.add_argument("--overlap-pct", type=float, default=20.0,
                        help="Перекрытие кадров, проценты.")
    parser.add_argument("--task-type", type=str, default="inspection",
                        choices=["inspection", "tracking", "detection"],
                        help="Тип задачи.")
    parser.add_argument("--object-speed", type=float, default=0,
                        help="Скорость объекта для tracking, мм/с.")
    parser.add_argument("--shift-ratio", type=float, default=0.3,
                        help="Допустимое смещение как доля размера объекта.")
    parser.add_argument("--lighting", type=str, default="auto",
                        choices=["auto", "on", "off"],
                        help="Режим света: auto, on или off.")
    parser.add_argument("--gui", action="store_true",
                        help="Запустить веб-интерфейс Gradio.")
    parser.add_argument("--pdf", action="store_true",
                        help="Сохранить PDF-отчёт.")
    parser.add_argument("--csv", action="store_true",
                        help="Сохранить CSV-отчёт.")
    parser.add_argument("--plots", action="store_true",
                        help="Сохранить графики.")
    parser.add_argument("--all", action="store_true",
                        help="Сохранить PDF, CSV и графики.")
    parser.add_argument("--compare", action="store_true",
                        help="Сравнить встроенные сцены.")
    parser.add_argument("--compare-file", type=str, default="",
                        help="JSON-файл сцен для сравнения.")
    parser.add_argument("--compare-json", type=str, default="",
                        help="JSON-строка сцен для сравнения.")

    return parser.parse_args()


def map_ambient_light(value: str) -> str:
    return {
        "bright": "яркий цех (окна, солнце)",
        "normal": "обычный цех",
        "dim": "тусклый цех",
        "dark": "темнота (кожух)",
    }.get(value, "обычный цех")


def map_defect_type(value: str) -> DefectType:
    return {
        "scratch": DefectType.SCRATCH, "chip": DefectType.CHIP,
        "displacement": DefectType.DISPLACEMENT, "missing": DefectType.MISSING,
        "color": DefectType.COLOR, "crack": DefectType.CRACK,
    }[value]


def map_material(value: str) -> Material:
    return {
        "metal": Material.METAL, "plastic": Material.PLASTIC,
        "glass": Material.GLASS, "fabric": Material.FABRIC,
        "ceramic": Material.CERAMIC,
    }[value]


def map_reflectivity(value: str) -> Reflectivity:
    return {
        "matte": Reflectivity.MATTE, "semi_matte": Reflectivity.SEMI_MATTE,
        "glossy": Reflectivity.GLOSSY, "mirror": Reflectivity.MIRROR,
    }[value]


def map_contrast(value: str) -> Contrast:
    return {
        "dark_on_light": Contrast.DARK_ON_LIGHT,
        "light_on_dark": Contrast.LIGHT_ON_DARK,
        "color": Contrast.COLOR,
    }[value]


def map_budget(value: str) -> BudgetLevel:
    return {
        "low": BudgetLevel.LOW, "medium": BudgetLevel.MEDIUM,
        "high": BudgetLevel.HIGH,
    }[value]


def map_mount(value: str) -> LensMount:
    return {
        "C": LensMount.C, "CS": LensMount.CS, "M12": LensMount.M12,
        "M42": LensMount.M42, "M58": LensMount.M58, "M72": LensMount.M72,
        "F": LensMount.F,
    }[value]


def args_to_requirements(args) -> CustomerRequirements:
    return CustomerRequirements(
        defect_size_mm=args.defect_size,
        defect_type=map_defect_type(args.defect_type),
        material=map_material(args.material),
        reflectivity=map_reflectivity(args.reflectivity),
        contrast=map_contrast(args.contrast),
        fov_width_mm=args.fov_width,
        fov_height_mm=args.fov_height,
        working_distance_mm=args.working_distance,
        line_speed_mm_s=args.line_speed,
        part_spacing_mm=args.part_spacing,
        images_per_part=args.images_per_part,
        is_moving=args.is_moving,
        min_pixels_per_defect=args.min_pixels,
        ambient_light=map_ambient_light(args.ambient_light),
        budget=map_budget(args.budget),
        num_cameras=args.num_cameras,
        preferred_mount=map_mount(args.mount),
        camera_tilt_deg=args.tilt,
        server_distance_m=args.server_distance,
        total_area_width_m=args.total_area_width if args.total_area_width > 0 else None,
        total_area_height_m=args.total_area_height if args.total_area_height > 0 else None,
        overlap_pct=args.overlap_pct,
        task_type=args.task_type,
        object_speed_mm_s=args.object_speed,
        shift_ratio=args.shift_ratio,
        lighting_mode=args.lighting,
        scan_mode=args.scan_mode,
        min_ip_rating=int(args.min_ip or 0),
    )


def run_single_mode(args):
    req = args_to_requirements(args)
    rec = select_camera_system(req)
    print_recommendation(rec, req)

    plot_file = None
    if args.all or args.plots:
        visualize_recommendation(rec, req)
        plot_file = "recommendation_plots.png"

    if args.all or args.pdf:
        export_to_pdf(rec, req, plot_filename=plot_file)

    if args.all or args.csv:
        export_to_csv(rec, req)


def _requirements_from_dict(item) -> CustomerRequirements:
    return CustomerRequirements(
        defect_size_mm=float(item.get("defect_size_mm", 0.5)),
        defect_type=map_defect_type(item.get("defect_type", "displacement")),
        material=map_material(item.get("material", "metal")),
        reflectivity=map_reflectivity(item.get("reflectivity", "semi_matte")),
        contrast=map_contrast(item.get("contrast", "dark_on_light")),
        fov_width_mm=float(item.get("fov_width_mm", 500)),
        fov_height_mm=float(item.get("fov_height_mm", 300)),
        working_distance_mm=float(item.get("working_distance_mm", 800)),
        line_speed_mm_s=float(item.get("line_speed_mm_s", 0)),
        part_spacing_mm=float(item.get("part_spacing_mm", 200)),
        images_per_part=int(item.get("images_per_part", 1)),
        is_moving=bool(item.get("is_moving", False)),
        min_pixels_per_defect=int(item.get("min_pixels_per_defect", 4)),
        ambient_light=item.get("ambient_light", "обычный цех"),
        budget=map_budget(item.get("budget", "medium")),
        num_cameras=int(item.get("num_cameras", 1)),
        preferred_mount=map_mount(item.get("mount", "C")),
        camera_tilt_deg=float(item.get("camera_tilt_deg", 0)),
        server_distance_m=float(item.get("server_distance_m", 3)),
        task_type=item.get("task_type", "inspection"),
        object_speed_mm_s=float(item.get("object_speed_mm_s", 0)),
        shift_ratio=float(item.get("shift_ratio", 0.3)),
        lighting_mode=item.get("lighting_mode", "auto"),
        scan_mode=item.get("scan_mode", "area"),
        min_ip_rating=int(item.get("min_ip_rating", 0) or 0),
        overlap_pct=float(item.get("overlap_pct", 20.0)),
    )


def run_compare_mode(args):
    configs = []
    names = []
    if args.compare_json:
        payload = json.loads(args.compare_json)
    elif args.compare_file:
        with open(args.compare_file, encoding="utf-8") as fh:
            payload = json.load(fh)
    else:
        payload = [
            {"name": "Статика", "is_moving": False, "line_speed_mm_s": 0},
            {"name": "Линия", "is_moving": True, "line_speed_mm_s": 1000},
            {"name": "Цвет", "defect_type": "color", "contrast": "color"},
        ]
    for index, item in enumerate(payload, 1):
        names.append(item.get("name", f"Сцена {index}"))
        req = _requirements_from_dict(item)
        configs.append(select_camera_system(req))
    print(compare_configurations(configs, names))
    export_comparison_to_csv(configs, names)


def main():
    args = parse_args()

    if args.gui:
        if GRADIO_AVAILABLE:
            interface = build_gradio_interface()
            if interface:
                interface.launch()
        return

    if args.compare or args.compare_file or args.compare_json:
        run_compare_mode(args)
        return

    run_single_mode(args)

