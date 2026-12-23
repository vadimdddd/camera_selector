"""Пакет подбора камеры, объектива и освещения."""
from .calc import (
    calculate_required_resolution, choose_sensor_rotation, sensor_size_mm,
)
from .catalogs import (
    AVAILABLE_LENS_MOUNTS, CAMERA_CATALOG, CAMERA_DATABASE, CATALOG_META,
    HOUSING_DATABASE, LENS_CATALOG, LENS_DATABASE, LIGHTING_DATABASE, SENSOR_WIDTH_MM,
)
from .cli import _requirements_from_dict, main
from .export import _pdf_font_path, export_to_pdf
from .models import (
    BudgetLevel, Contrast, CustomerRequirements, DefectType, LensMount, Material,
    Reflectivity,
)
from .report import (
    build_comparison_rows, comparison_table_data, format_recommendation_text,
)
from .selection import (
    camera_can_meet_ip, lens_covers_sensor, light_covers_fov, parse_ip_rating,
    pixels_on_required_field, plan_fov_split, select_camera_options,
    select_camera_system, select_housing, select_lighting_type,
)
