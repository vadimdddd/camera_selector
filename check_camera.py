"""
Калькулятор подбора камеры, объектива и освещения
для промышленного компьютерного зрения.

Пакет camera_selector читает каталоги из data/*.json и подбирает
USB3/GigE комплекты Hikrobot, Daheng Imaging, Basler China и Huaray.
Неподтверждённые модели Bopixel в основной подбор не входят. Цены указаны в USD.
Для --min-ip 67 камера комплектуется подтверждённым кожухом.

Запуск
  python check_camera.py --help
  python check_camera.py [опции]
  python check_camera.py --gui

Основные режимы
  --scan-mode area|line
  --is-moving
  --lighting auto|on|off
  --min-ip 0|30|40|...
  --total-area-width / --total-area-height / --overlap-pct
  --pdf / --csv / --plots / --all
  --compare / --compare-file / --compare-json

На выдержке 0.5 мс и короче включается строб, и только для светильников
с флагом strobe. Объектив должен закрыть сенсор и требуемое поле;
на требуемом поле должно хватать пикселей под дефект.
"""

from camera_selector.calc import (
    calculate_required_resolution, choose_sensor_rotation, sensor_size_mm,
)
from camera_selector.catalogs import (
    AVAILABLE_LENS_MOUNTS, CAMERA_CATALOG, CAMERA_DATABASE, CATALOG_META,
    HOUSING_DATABASE, LENS_CATALOG, LENS_DATABASE, LIGHTING_DATABASE, SENSOR_WIDTH_MM,
)
from camera_selector.cli import _requirements_from_dict, main
from camera_selector.export import _pdf_font_path, export_to_pdf
from camera_selector.models import (
    BudgetLevel, Contrast, CustomerRequirements, DefectType, LensMount, Material,
    Reflectivity,
)
from camera_selector.report import (
    COMPARISON_HEADERS, build_comparison_rows, comparison_table_data,
    format_recommendation_text,
)
from camera_selector.selection import (
    camera_can_meet_ip, lens_covers_sensor, light_covers_fov, parse_ip_rating,
    pixels_on_required_field, plan_fov_split, select_camera_options,
    select_camera_system, select_housing, select_lighting_type,
)

if __name__ == "__main__":
    main()
