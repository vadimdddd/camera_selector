"""Подбор камеры, объектива, света и сборка комплекта."""
import math
from typing import Optional

from .calc import (
    calculate_bandwidth_mbps, calculate_cameras_for_area, calculate_depth_of_field,
    calculate_field_of_view_angles, calculate_focal_length,
    calculate_lighting_power, calculate_max_exposure_time, calculate_required_fps,
    calculate_required_illuminance, calculate_required_resolution,
    calculate_tilt_and_perspective, check_bandwidth, check_fov_coverage,
    choose_sensor_rotation, needs_color_camera, sensor_size_mm,
)
from .catalogs import (
    AMBIENT_LIGHT_LUX, AVAILABLE_LENS_MOUNTS, CAMERA_DATABASE, CATALOG_META,
    HOUSING_DATABASE, INTERFACE_MAX_DISTANCE_M, LENS_DATABASE, LIGHTING_DATABASE,
    REFLECTIVITY_COEFFICIENT, SENSOR_HEIGHT_RATIO, SENSOR_SENSITIVITY,
    SENSOR_WIDTH_MM,
)
from .lighting import decide_lighting_needed
from .models import (
    BudgetLevel, CameraRecommendation, CameraVariant, Contrast,
    CustomerRequirements, DefectType, Material, Reflectivity,
)

# ==============================================================================
# РАЗДЕЛ 5: ВЫБОР ОБОРУДОВАНИЯ
# ==============================================================================

SHORT_EXPOSURE_MS = 0.5
TELECENTRIC_WD_TOLERANCE_MM = 20.0
LINE_FOV_MAX_RATIO = 1.25
COVERAGE_TOLERANCE = 1.02

def parse_ip_rating(value) -> int:
    text = str(value or "").upper().replace("IP", "").strip()
    digits = "".join(ch for ch in text if ch.isdigit())
    return int(digits) if digits else 0


def housing_fits_camera(housing, camera) -> bool:
    if camera.get("vendor") not in housing.get("vendors", []):
        return False
    if camera.get("interface") not in housing.get("interfaces", []):
        return False
    if camera.get("mount") not in housing.get("mounts", ["C"]):
        return False
    camera_type = camera.get("type", "area")
    if camera_type not in housing.get("camera_types", ["area"]):
        return False
    return True


def housing_fits_lens(housing, lens) -> bool:
    if not lens:
        return True
    length = float(lens.get("length_mm") or 0)
    diameter = float(lens.get("diameter_mm") or 0)
    max_length = float(
        housing.get("max_lens_length_with_rings_mm")
        or housing.get("max_lens_length_mm")
        or 0
    )
    max_diameter = float(housing.get("max_lens_diameter_mm") or 0)
    if length and max_length and length > max_length + 1e-6:
        return False
    if diameter and max_diameter and diameter > max_diameter + 1e-6:
        return False
    return True


def housings_for_camera(camera, min_ip_rating, lens=None) -> list:
    camera_ip = parse_ip_rating(camera.get("ip_rating"))
    if min_ip_rating and camera_ip >= min_ip_rating:
        return []
    candidates = []
    for housing in HOUSING_DATABASE:
        if parse_ip_rating(housing.get("ip_rating")) < max(min_ip_rating, 1):
            continue
        if not housing_fits_camera(housing, camera):
            continue
        if not housing_fits_lens(housing, lens):
            continue
        candidates.append(housing)
    vendor_alias = {"Basler China": "Basler"}
    preferred_vendor = vendor_alias.get(camera.get("vendor"), camera.get("vendor"))
    candidates.sort(
        key=lambda item: (
            0 if item.get("vendor") == preferred_vendor else 1,
            item.get("price_usd", 0),
        )
    )
    return candidates


def camera_can_meet_ip(camera, min_ip_rating) -> bool:
    if not min_ip_rating:
        return True
    if parse_ip_rating(camera.get("ip_rating")) >= min_ip_rating:
        return True
    return bool(housings_for_camera(camera, min_ip_rating))


def select_housing(camera, min_ip_rating, lens=None):
    options = housings_for_camera(camera, min_ip_rating, lens)
    return options[0] if options else None


def select_camera_options(required_resolution, shutter_type,
                           fps_required, server_distance_m=3.0,
                           preferred_type=None, require_color=False,
                           allow_rotate=True, min_ip_rating=0) -> list:
    """Возвращает ВСЕ подходящие камеры с USB3/GigE, отсортированные по запасу."""
    req_w, req_h = required_resolution
    candidates = []

    for cam in CAMERA_DATABASE:
        res_w, res_h = cam['resolution']

        if preferred_type and cam.get('type') != preferred_type:
            continue
        if require_color and cam.get('mono_color') != 'Color':
            continue
        if min_ip_rating and not camera_can_meet_ip(cam, min_ip_rating):
            continue
        if shutter_type == 'Global' and cam['shutter'] != 'Global':
            continue

        max_dist = INTERFACE_MAX_DISTANCE_M.get(cam['interface'], 999)
        if server_distance_m > max_dist:
            continue

        rotated = False
        if cam.get('type') == 'line':
            if res_w < req_w:
                continue
            res_factor = res_w / req_w
        else:
            rotation = choose_sensor_rotation(res_w, res_h, req_w, req_h)
            if rotation is None:
                continue
            if rotation and not allow_rotate:
                if res_w < req_w or res_h < req_h:
                    continue
                rotation = False
            rotated = bool(rotation)
            if rotated:
                res_factor = min(res_h / req_w, res_w / req_h)
            else:
                res_factor = min(res_w / req_w, res_h / req_h)

        if cam['max_fps'] < fps_required:
            continue
        fps_factor = cam['max_fps'] / max(fps_required, 1.0)

        # Проверка пропускной способности
        bandwidth, limit, bw_ok, bw_note = check_bandwidth(cam, fps_required)
        if not bw_ok:
            continue

        candidates.append({
            'camera': cam,
            'res_factor': res_factor,
            'fps_factor': fps_factor,
            'overall_factor': min(res_factor, fps_factor),
            'bandwidth_mbps': bandwidth,
            'bandwidth_limit_mbps': limit,
            'rotated': rotated,
        })

    candidates.sort(key=lambda c: c['overall_factor'])
    return candidates


def sensor_diagonal_mm(sensor_width_mm, sensor_height_mm) -> float:
    return math.hypot(sensor_width_mm, sensor_height_mm)


def lens_coverage_diagonal_mm(lens: dict) -> float:
    coverage = lens.get("sensor_coverage", '2/3"')
    coverage_width = SENSOR_WIDTH_MM.get(coverage, 8.8)
    if coverage_width <= 0:
        return 0.0
    coverage_height = coverage_width * SENSOR_HEIGHT_RATIO
    return math.hypot(coverage_width, coverage_height)


def lens_covers_sensor(lens: dict, sensor_width_mm: float, sensor_height_mm: float) -> bool:
    """Объектив закрывает сенсор, если диагональ покрытия не меньше диагонали сенсора."""
    coverage_diag = lens_coverage_diagonal_mm(lens)
    if coverage_diag <= 0:
        return False
    return sensor_diagonal_mm(sensor_width_mm, sensor_height_mm) <= coverage_diag * COVERAGE_TOLERANCE


def pixels_on_required_field(oriented_w, oriented_h, actual_fov_w, actual_fov_h,
                             required_fov_w, required_fov_h, scan_mode="area"):
    """Сколько пикселей камеры приходится на требуемое поле, а не на весь FOV объектива."""
    pixels_w = oriented_w * required_fov_w / max(actual_fov_w, 1e-6)
    if scan_mode == "line":
        return pixels_w, float(oriented_h)
    pixels_h = oriented_h * required_fov_h / max(actual_fov_h, 1e-6)
    return pixels_w, pixels_h


def check_camera_lens_compatibility(camera: dict, lens: dict) -> list:
    notes = []
    camera_mount = camera.get('mount', 'C')
    lens_mount = lens.get('mount', 'C')

    if camera_mount != lens_mount:
        if camera_mount == 'CS' and lens_mount == 'C':
            notes.append(f"Крепление: адаптер C→CS (5 мм).")
        elif camera_mount == 'C' and lens_mount == 'CS':
            notes.append(f"Крепление: C-mount камера + CS-объектив — НЕСОВМЕСТИМО.")
        else:
            notes.append(f"Крепление: {lens_mount}-mount vs {camera_mount}-mount — переходник.")

    sensor_width_mm, sensor_height_mm = sensor_size_mm(camera)
    if not lens_covers_sensor(lens, sensor_width_mm, sensor_height_mm):
        notes.append(
            f"Покрытие: объектив {lens.get('sensor_coverage', '?')} не закрывает сенсор "
            f"{sensor_width_mm:.1f}×{sensor_height_mm:.1f} мм. Возможно виньетирование."
        )
    return notes


def check_camera_interface_notes(camera: dict, server_distance_m: float) -> list:
    notes = []
    interface = camera['interface']
    max_dist = INTERFACE_MAX_DISTANCE_M.get(interface, 0)
    if server_distance_m > max_dist * 0.8:
        notes.append(f"⚠ {interface}: сервер на {server_distance_m} м, макс. {max_dist} м.")
    return notes


def lens_fits_required_housing(lens, camera, min_ip_rating) -> bool:
    if not min_ip_rating or not camera:
        return True
    if parse_ip_rating(camera.get("ip_rating")) >= min_ip_rating:
        return True
    if not lens:
        return bool(housings_for_camera(camera, min_ip_rating))
    if not lens.get("length_mm") or not lens.get("diameter_mm"):
        return False
    return bool(housings_for_camera(camera, min_ip_rating, lens))


def select_telecentric_lens(budget_usd, preferred_mount, sensor_width_mm,
                            sensor_height_mm, required_fov_width_mm,
                            required_fov_height_mm, working_distance_mm,
                            camera=None, min_ip_rating=0):
    candidates = []
    for lens in LENS_DATABASE:
        if lens.get("type") != "telecentric":
            continue
        if preferred_mount and lens.get("mount") != preferred_mount:
            continue
        if lens.get("price_usd", 0) > budget_usd:
            continue
        if not lens_covers_sensor(lens, sensor_width_mm, sensor_height_mm):
            continue
        if not lens_fits_required_housing(lens, camera, min_ip_rating):
            continue
        magnification = float(lens.get("magnification") or 0)
        if magnification <= 0:
            continue
        fov_w = sensor_width_mm / magnification
        fov_h = sensor_height_mm / magnification
        if required_fov_width_mm and fov_w < required_fov_width_mm * 0.98:
            continue
        if required_fov_height_mm and fov_h < required_fov_height_mm * 0.98:
            continue
        lens_wd = float(lens.get("working_distance_mm") or working_distance_mm)
        wd_error = abs(lens_wd - working_distance_mm)
        if wd_error > TELECENTRIC_WD_TOLERANCE_MM:
            continue
        candidates.append((wd_error, fov_w * fov_h, lens, fov_w, fov_h))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2]["price_usd"]))
    return candidates[0][2]


def select_lens_from_database(focal_length_target_mm, budget_usd,
                               preferred_mount='C', sensor_format='1/2"',
                               required_fov_width_mm=None,
                               required_fov_height_mm=None,
                               working_distance_mm=None,
                               sensor_width_mm=None,
                               sensor_height_mm=None,
                               camera_resolution=None,
                               required_pixels=None,
                               scan_mode="area",
                               camera=None,
                               min_ip_rating=0,
                               strict=True):
    sensor_width = sensor_width_mm or SENSOR_WIDTH_MM.get(sensor_format, 6.4)
    sensor_height = sensor_height_mm or (sensor_width * SENSOR_HEIGHT_RATIO)
    candidates = []

    for lens in LENS_DATABASE:
        if lens.get("type") == "telecentric":
            continue
        if lens['focal_length_mm'] <= 0:
            continue
        if preferred_mount and lens['mount'] != preferred_mount:
            continue
        covers_sensor = lens_covers_sensor(lens, sensor_width, sensor_height)
        if strict and not covers_sensor:
            continue
        min_wd = float(lens.get("min_working_distance_mm") or 0)
        if working_distance_mm and min_wd and working_distance_mm + 1e-6 < min_wd:
            if strict:
                continue
        if strict and lens['price_usd'] > budget_usd:
            continue
        if strict and not lens_fits_required_housing(lens, camera, min_ip_rating):
            continue

        fov_w_mm = None
        fov_h_mm = None
        if required_fov_width_mm and working_distance_mm:
            f = lens['focal_length_mm']
            hfov_rad = 2 * math.atan(sensor_width / (2 * f))
            fov_w_mm = 2 * working_distance_mm * math.tan(hfov_rad / 2)
            fov_ok = fov_w_mm >= required_fov_width_mm * 0.98
            if required_fov_height_mm:
                vfov_rad = 2 * math.atan(sensor_height / (2 * f))
                fov_h_mm = 2 * working_distance_mm * math.tan(vfov_rad / 2)
                if fov_h_mm < required_fov_height_mm * 0.98:
                    fov_ok = False
            if scan_mode == "line" and fov_w_mm > required_fov_width_mm * LINE_FOV_MAX_RATIO:
                fov_ok = False
            pixels_ok = True
            if camera_resolution and required_pixels and fov_w_mm:
                oriented_w, oriented_h = camera_resolution
                pixels_w, pixels_h = pixels_on_required_field(
                    oriented_w, oriented_h, fov_w_mm, fov_h_mm or fov_w_mm,
                    required_fov_width_mm, required_fov_height_mm or required_fov_width_mm,
                    scan_mode,
                )
                req_w, req_h = required_pixels
                if pixels_w + 1e-6 < req_w:
                    pixels_ok = False
                if scan_mode != "line" and pixels_h + 1e-6 < req_h:
                    pixels_ok = False
            if strict and (not fov_ok or not pixels_ok):
                continue
        else:
            fov_ok = True
            pixels_ok = True

        fov_error = 0.0
        if fov_w_mm and required_fov_width_mm:
            fov_error = abs(fov_w_mm - required_fov_width_mm)
            if fov_h_mm and required_fov_height_mm:
                fov_error += abs(fov_h_mm - required_fov_height_mm)
        candidates.append((
            0 if covers_sensor else 1,
            0 if fov_ok else 1,
            0 if pixels_ok else 1,
            fov_error,
            abs(lens['focal_length_mm'] - focal_length_target_mm),
            lens['price_usd'],
            lens,
        ))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[:-1])
    return candidates[0][-1]


def select_lighting_from_database(lighting_type: str, required_power_w: float,
                                    budget_usd: float, fov_width_mm: float = 0.0,
                                    fov_height_mm: float = 0.0,
                                    scan_mode: str = "area") -> Optional[dict]:
    candidates = []
    for light in lights_of_type(
        lighting_type, budget_usd, fov_width_mm, fov_height_mm, scan_mode
    ):
        if light['power_w'] < required_power_w:
            continue
        candidates.append(light)

    if not candidates:
        return None

    candidates.sort(key=lambda x: x['power_w'])
    return candidates[0]


def light_covers_fov(light: dict, fov_width_mm: float, fov_height_mm: float,
                     scan_mode: str = "area") -> bool:
    """Проверяет, закрывает ли светильник требуемое поле."""
    if scan_mode == "line":
        length = float(light.get("length_mm") or 0)
        return length + 1e-6 >= fov_width_mm
    width = float(light.get("width_mm") or 0)
    height = float(light.get("height_mm") or 0)
    if width > 0 and height > 0:
        return width + 1e-6 >= fov_width_mm and height + 1e-6 >= fov_height_mm
    length = float(light.get("length_mm") or 0)
    if length > 0:
        return length + 1e-6 >= max(fov_width_mm, fov_height_mm)
    diameter = float(light.get("diameter_mm") or 0)
    if diameter > 0:
        return diameter + 1e-6 >= max(fov_width_mm, fov_height_mm)
    return False


def lights_of_type(lighting_type: str, budget_usd: float,
                    fov_width_mm: float = 0.0, fov_height_mm: float = 0.0,
                    scan_mode: str = "area") -> list:
    result = []
    for light in LIGHTING_DATABASE:
        if light.get("lighting_type") != lighting_type:
            continue
        if light.get("price_usd", 0) > budget_usd:
            continue
        if light.get("power_w", 0) <= 0:
            continue
        if fov_width_mm > 0 and not light_covers_fov(
            light, fov_width_mm, fov_height_mm, scan_mode
        ):
            continue
        result.append(light)
    return result


DIFFUSE_LIGHTING_TYPES = {
    "Коаксиальное или диффузный купол",
    "Диффузный купол",
}


def resolve_lighting_type_for_fov(lighting_type: str, budget_usd: float,
                                  fov_width_mm: float, fov_height_mm: float,
                                  scan_mode: str = "area"):
    if scan_mode == "line":
        return lighting_type, None
    if lights_of_type(lighting_type, budget_usd, fov_width_mm, fov_height_mm, scan_mode):
        return lighting_type, None
    if lighting_type in DIFFUSE_LIGHTING_TYPES:
        return lighting_type, (
            f"{lighting_type} не закрывает FOV {fov_width_mm:.0f}×{fov_height_mm:.0f} мм. "
            f"Для зеркал и бликующих поверхностей барный свет не подставляется."
        )
    if lights_of_type("Барный свет", budget_usd, fov_width_mm, fov_height_mm, scan_mode):
        return (
            "Барный свет",
            f"{lighting_type} не закрывает FOV {fov_width_mm:.0f}×{fov_height_mm:.0f} мм, "
            f"выбран барный свет.",
        )
    return lighting_type, (
        f"В каталоге нет света типа «{lighting_type}», который закрывает "
        f"FOV {fov_width_mm:.0f}×{fov_height_mm:.0f} мм."
    )


def select_strobe_array(lighting_type: str, required_peak_w: float,
                         budget_usd: float, overdrive: float,
                         fov_width_mm: float = 0.0, fov_height_mm: float = 0.0,
                         scan_mode: str = "area"):
    """Подбирает один или несколько стробов, чтобы пиковая мощность закрыла расчёт."""
    typed = [
        light for light in lights_of_type(
            lighting_type, budget_usd, fov_width_mm, fov_height_mm, scan_mode
        )
        if light.get("strobe")
    ]
    if not typed:
        return None, 0, 0.0

    sufficient = [
        light for light in typed
        if light["power_w"] * overdrive >= required_peak_w
        and light["price_usd"] <= budget_usd
    ]
    if sufficient:
        sufficient.sort(key=lambda item: (item["power_w"], item["price_usd"]))
        light = sufficient[0]
        return light, 1, light["power_w"] * overdrive

    typed.sort(key=lambda item: item["power_w"], reverse=True)
    strongest = typed[0]
    peak_one = strongest["power_w"] * overdrive
    if peak_one <= 0:
        return None, 0, 0.0
    count = math.ceil(required_peak_w / peak_one)
    if strongest["price_usd"] * count > budget_usd:
        max_count = int(budget_usd // strongest["price_usd"])
        if max_count <= 0:
            return None, 0, 0.0
        return strongest, max_count, peak_one * max_count
    return strongest, count, peak_one * count


def select_lighting_type(req):
    if req.task_type in ("tracking", "detection"):
        if req.reflectivity == Reflectivity.MIRROR:
            return ("Коаксиальное или диффузный купол",
                    "Зеркальная поверхность.")
        return ("Кольцевое белое",
                "Белый свет для детекции объектов.")

    if req.reflectivity == Reflectivity.MIRROR:
        return ("Коаксиальное или диффузный купол",
                "Зеркальная поверхность: избегать бликов.")
    if req.defect_type in (DefectType.SCRATCH, DefectType.CHIP, DefectType.CRACK):
        return ("Тёмное поле (низкоугловое)",
                "Низкоугловой свет подчёркивает неровности.")
    if req.defect_type == DefectType.MISSING or req.material == Material.GLASS:
        return ("Контровое (backlight)",
                "Контровой свет для силуэта, отверстия или прозрачного объекта.")
    if req.defect_type == DefectType.DISPLACEMENT:
        return ("Кольцевое белое",
                "Фронтальный свет для контроля положения и смещения.")
    if req.defect_type == DefectType.COLOR:
        return ("Кольцевое белое", "Белый свет для цветопередачи.")
    return ("Диффузный купол", "Стандартный вариант.")


def select_lighting_type_for_scan(req):
    if req.scan_mode == "line":
        return ("Линейный свет",
                "Линейный свет вдоль ширины ленты.")
    return select_lighting_type(req)


def max_continuous_power_w(lighting_type: str) -> float:
    powers = [
        light["power_w"]
        for light in LIGHTING_DATABASE
        if light.get("lighting_type") == lighting_type
    ]
    return max(powers) if powers else 0.0


def needs_strobe(req, exposure_ms, lighting_power_w, lighting_type) -> bool:
    """Строб нужен на короткой выдержке или если постоянного света нет в каталоге."""
    if req.lighting_mode == "off":
        return False
    if req.scan_mode == "line":
        if exposure_ms <= SHORT_EXPOSURE_MS:
            return True
        return lighting_power_w > max_continuous_power_w(lighting_type)
    if req.is_moving and exposure_ms <= SHORT_EXPOSURE_MS:
        return True
    return lighting_power_w > max_continuous_power_w(lighting_type)


def strobe_overdrive(pulse_s: float) -> float:
    if pulse_s <= 0.0005:
        return 5.0
    if pulse_s <= 0.002:
        return 3.0
    return 2.0


def select_line_light(fov_width_mm: float, required_power_w: float, budget_usd: float):
    """Подбирает линейный свет не короче ширины ленты."""
    typed = lights_of_type("Линейный свет", budget_usd)
    if not typed:
        return None, 0, 0.0, False

    covering = [
        light for light in typed
        if light.get("length_mm", 0) + 1e-6 >= fov_width_mm
    ]
    pool = covering or typed
    sufficient = [light for light in pool if light["power_w"] >= required_power_w]
    if sufficient:
        sufficient.sort(key=lambda item: (item.get("length_mm", 0), item["power_w"], item["price_usd"]))
        light = sufficient[0]
        return light, 1, light["power_w"], bool(covering)

    pool.sort(key=lambda item: item["power_w"], reverse=True)
    strongest = pool[0]
    count = max(1, math.ceil(required_power_w / max(strongest["power_w"], 1e-6)))
    if strongest["price_usd"] * count > budget_usd:
        count = max(1, int(budget_usd // strongest["price_usd"]))
    return strongest, count, strongest["power_w"] * count, bool(covering)


def select_strobe_controller(budget_usd: float):
    controllers = [
        light for light in LIGHTING_DATABASE
        if light.get("lighting_type") == "Контроллер строба"
        and light.get("price_usd", 0) <= budget_usd
    ]
    if not controllers:
        return None
    controllers.sort(key=lambda item: item["price_usd"])
    return controllers[0]


def max_area_pixel_span():
    long_side = 0
    short_side = 0
    for camera in CAMERA_DATABASE:
        if camera.get("type") == "line":
            continue
        width, height = camera["resolution"]
        long_side = max(long_side, max(width, height))
        short_side = max(short_side, min(width, height))
    return long_side, short_side


def plan_fov_split(fov_width_mm, fov_height_mm, req_w, req_h, overlap_pct=20.0):
    """Делит поле, если одной area-камеры не хватает по пикселям."""
    long_px, short_px = max_area_pixel_span()
    if fov_width_mm >= fov_height_mm:
        cap_w, cap_h = long_px, short_px
    else:
        cap_w, cap_h = short_px, long_px
    split_w = max(1, math.ceil(req_w / max(cap_w, 1)))
    split_h = max(1, math.ceil(req_h / max(cap_h, 1)))
    overlap = min(max(overlap_pct, 0.0), 80.0) / 100.0

    def tile_size(fov_mm, count):
        if count <= 1:
            return fov_mm
        return fov_mm / (count - (count - 1) * overlap)

    for _ in range(12):
        tile_w = tile_size(fov_width_mm, split_w)
        tile_h = tile_size(fov_height_mm, split_h)
        tile_req_w = math.ceil(req_w * tile_w / max(fov_width_mm, 1e-6))
        tile_req_h = math.ceil(req_h * tile_h / max(fov_height_mm, 1e-6))
        need_w = tile_req_w > cap_w
        need_h = tile_req_h > cap_h
        if not need_w and not need_h:
            return split_w, split_h, tile_w, tile_h, tile_req_w, tile_req_h
        if need_w:
            split_w += 1
        if need_h:
            split_h += 1

    tile_w = tile_size(fov_width_mm, split_w)
    tile_h = tile_size(fov_height_mm, split_h)
    tile_req_w = math.ceil(req_w * tile_w / max(fov_width_mm, 1e-6))
    tile_req_h = math.ceil(req_h * tile_h / max(fov_height_mm, 1e-6))
    return split_w, split_h, tile_w, tile_h, tile_req_w, tile_req_h


def tiles_for_split(fov_width_mm, fov_height_mm, req_w, req_h, split_w, split_h, overlap_pct=20.0):
    overlap = min(max(overlap_pct, 0.0), 80.0) / 100.0

    def tile_size(fov_mm, count):
        if count <= 1:
            return fov_mm
        return fov_mm / (count - (count - 1) * overlap)

    tile_w = tile_size(fov_width_mm, split_w)
    tile_h = tile_size(fov_height_mm, split_h)
    tile_req_w = math.ceil(req_w * tile_w / max(fov_width_mm, 1e-6))
    tile_req_h = math.ceil(req_h * tile_h / max(fov_height_mm, 1e-6))
    return tile_w, tile_h, tile_req_w, tile_req_h


def line_rate_hz(line_speed_mm_s, defect_size_mm, min_pixels_per_defect) -> float:
    if line_speed_mm_s <= 0:
        return 1000.0
    pixel_mm = defect_size_mm / max(min_pixels_per_defect, 1)
    return line_speed_mm_s / max(pixel_mm, 1e-6)


FIT_FULL = "камера полностью подходит под задачу"
FIT_LIMITED = "камера подходит под задачу с ограничениями"


def _working_fov_for_rec(req, rec):
    scan_mode = req.scan_mode if req.scan_mode in ("area", "line") else "area"
    if scan_mode == "line":
        return req.fov_width_mm, req.fov_height_mm, rec.required_width_px, 2
    work_w, work_h, select_w, select_h = tiles_for_split(
        req.fov_width_mm, req.fov_height_mm,
        rec.required_width_px, rec.required_height_px,
        rec.fov_split_w, rec.fov_split_h, req.overlap_pct,
    )
    return work_w, work_h, select_w, select_h


def assemble_comparison_kit(camera, req, rec, work_fov_w, work_fov_h, select_w, select_h):
    """Собирает комплект и считает параметры даже если есть ограничения."""
    limitations = []
    scan_mode = req.scan_mode if req.scan_mode in ("area", "line") else "area"
    camera_model = f"{camera['vendor']} {camera['model']}"
    camera_type = camera.get("type", "area")
    res_w, res_h = camera["resolution"]
    rotated = False
    if scan_mode != "line":
        rotation = choose_sensor_rotation(res_w, res_h, select_w, select_h)
        if rotation is None:
            limitations.append(
                f"разрешение {res_w}×{res_h}, нужно {select_w}×{select_h}"
            )
        else:
            rotated = bool(rotation)
    elif res_w < select_w:
        limitations.append(f"разрешение {res_w} px по ширине, нужно {select_w}")

    if camera["max_fps"] < rec.fps_required:
        limitations.append(
            f"FPS {camera['max_fps']:.0f} ниже требуемых {rec.fps_required:.0f}"
        )
    if needs_color_camera(req) and camera.get("mono_color") != "Color":
        limitations.append("нужна цветная камера")
    if (scan_mode == "line" or (req.is_moving and req.line_speed_mm_s > 0)) and camera.get("shutter") != "Global":
        limitations.append("нужен Global Shutter")
    bandwidth, bandwidth_limit, bandwidth_ok, _ = check_bandwidth(
        camera, rec.fps_required
    )
    if not bandwidth_ok:
        limitations.append(f"{camera['interface']} не тянет трафик")
    if req.min_ip_rating and not camera_can_meet_ip(camera, req.min_ip_rating):
        limitations.append(f"нет IP{req.min_ip_rating}")

    native_w_mm, native_h_mm = sensor_size_mm(camera)
    if rotated:
        sensor_width_mm, sensor_height_mm = native_h_mm, native_w_mm
        oriented_res = (res_h, res_w)
    else:
        sensor_width_mm, sensor_height_mm = native_w_mm, native_h_mm
        oriented_res = (res_w, res_h)

    preferred_mount = req.preferred_mount.value
    if camera_type == "line":
        preferred_mount = camera.get("mount", "M42")
    budget_limits = {
        BudgetLevel.LOW: 3000,
        BudgetLevel.MEDIUM: 10000,
        BudgetLevel.HIGH: 100000,
    }
    station_budget = budget_limits[req.budget]
    focal_length_target = calculate_focal_length(
        sensor_width_mm, req.working_distance_mm, work_fov_w
    )
    lens = None
    if req.camera_tilt_deg > 5 and camera_type != "line":
        lens = select_telecentric_lens(
            station_budget, preferred_mount, sensor_width_mm, sensor_height_mm,
            work_fov_w, work_fov_h if scan_mode != "line" else None,
            req.working_distance_mm, camera=camera, min_ip_rating=req.min_ip_rating,
        )
        if lens is None:
            limitations.append("нет телецентрика под рабочую дистанцию")
    if lens is None:
        lens = select_lens_from_database(
            focal_length_target, station_budget,
            preferred_mount=preferred_mount,
            sensor_format=camera["sensor_format"],
            required_fov_width_mm=work_fov_w,
            required_fov_height_mm=work_fov_h if scan_mode != "line" else None,
            working_distance_mm=req.working_distance_mm,
            sensor_width_mm=sensor_width_mm,
            sensor_height_mm=sensor_height_mm,
            camera_resolution=oriented_res,
            required_pixels=(select_w, select_h),
            scan_mode=scan_mode,
            camera=camera,
            min_ip_rating=req.min_ip_rating,
            strict=True,
        )
    if lens is None:
        lens = select_lens_from_database(
            focal_length_target, station_budget,
            preferred_mount=preferred_mount,
            sensor_format=camera["sensor_format"],
            required_fov_width_mm=work_fov_w,
            required_fov_height_mm=work_fov_h if scan_mode != "line" else None,
            working_distance_mm=req.working_distance_mm,
            sensor_width_mm=sensor_width_mm,
            sensor_height_mm=sensor_height_mm,
            camera_resolution=oriented_res,
            required_pixels=(select_w, select_h),
            scan_mode=scan_mode,
            camera=camera,
            min_ip_rating=0,
            strict=False,
        )
        if lens is None:
            limitations.append("объектив не найден")

    lens_price = float(lens["price_usd"]) if lens else 0.0
    if lens and lens.get("type") == "telecentric":
        magnification = float(lens["magnification"])
        lens_model = (
            f"{lens['model']} (телецентрик {magnification:.3f}x, f/{lens['max_aperture']})"
        )
        actual_fov_w = sensor_width_mm / magnification
        actual_fov_h = sensor_height_mm / magnification
        focal_length = 0.0
        aperture = float(lens["max_aperture"])
        dof_mm = max(actual_fov_w, actual_fov_h) * 0.05
        hfov = math.degrees(2 * math.atan(actual_fov_w / (2 * max(req.working_distance_mm, 1e-6))))
        vfov = math.degrees(2 * math.atan(actual_fov_h / (2 * max(req.working_distance_mm, 1e-6))))
        dfov = math.degrees(2 * math.atan(
            math.hypot(actual_fov_w, actual_fov_h) / (2 * max(req.working_distance_mm, 1e-6))
        ))
    elif lens:
        lens_model = f"{lens['model']} ({lens['focal_length_mm']} мм, f/{lens['max_aperture']})"
        focal_length = float(lens["focal_length_mm"])
        aperture = float(lens["max_aperture"])
        dof_mm = calculate_depth_of_field(focal_length, aperture, req.working_distance_mm)
        hfov, vfov, dfov = calculate_field_of_view_angles(
            sensor_width_mm, sensor_height_mm, focal_length
        )
        actual_fov_w, actual_fov_h, _ = check_fov_coverage(
            hfov, vfov, req.working_distance_mm, work_fov_w, work_fov_h
        )
        if not lens_covers_sensor(lens, sensor_width_mm, sensor_height_mm):
            limitations.append("объектив не закрывает сенсор")
        if req.min_ip_rating and not lens_fits_required_housing(lens, camera, req.min_ip_rating):
            limitations.append("объектив не входит в кожух")
    else:
        lens_model = "не найден"
        focal_length = 0.0
        aperture = 0.0
        dof_mm = 0.0
        hfov = vfov = dfov = 0.0
        actual_fov_w = actual_fov_h = 0.0

    if scan_mode == "line":
        fov_covers = actual_fov_w >= work_fov_w
    else:
        fov_covers = actual_fov_w >= work_fov_w and actual_fov_h >= work_fov_h
    if lens and not fov_covers:
        limitations.append("объектив не закрывает FOV")
    if scan_mode == "line" and actual_fov_w > work_fov_w * LINE_FOV_MAX_RATIO:
        limitations.append("поле объектива шире ленты")
    if lens:
        pixels_w, pixels_h = pixels_on_required_field(
            oriented_res[0], oriented_res[1], actual_fov_w, actual_fov_h,
            work_fov_w, work_fov_h, scan_mode,
        )
        if pixels_w + 1e-6 < select_w or (scan_mode != "line" and pixels_h + 1e-6 < select_h):
            limitations.append("на поле не хватает пикселей")

    housing = None
    housing_model = ""
    housing_price = 0.0
    station_ip = camera.get("ip_rating", "")
    if req.min_ip_rating and parse_ip_rating(camera.get("ip_rating")) < req.min_ip_rating:
        housing = select_housing(camera, req.min_ip_rating, lens)
        if housing is None:
            limitations.append(f"нет подходящего кожуха IP{req.min_ip_rating}")
        else:
            housing_model = f"{housing['vendor']} {housing['model']}"
            housing_price = float(housing.get("price_usd") or 0)
            station_ip = housing.get("ip_rating", station_ip)

    lighting_price = float(rec.lighting_price_usd or 0)
    station_price = float(camera["price_usd"]) + lens_price + lighting_price + housing_price
    if station_price > station_budget:
        limitations.append("комплект дороже бюджета")

    area_cameras, _ = calculate_cameras_for_area(req, hfov or 1.0, vfov or 1.0)
    num_cameras_v = max(area_cameras, 1) * rec.fov_split_w * rec.fov_split_h
    total_price = station_price * num_cameras_v
    fov_reserve_w = ((actual_fov_w / max(work_fov_w, 1e-6)) - 1.0) * 100.0 if actual_fov_w else 0.0
    fov_reserve_h = 0.0 if scan_mode == "line" else (
        ((actual_fov_h / max(work_fov_h, 1e-6)) - 1.0) * 100.0 if actual_fov_h else 0.0
    )
    res_factor = (
        oriented_res[0] / max(select_w, 1)
        if scan_mode == "line"
        else min(oriented_res[0] / max(select_w, 1), oriented_res[1] / max(select_h, 1))
    )
    fps_factor = camera["max_fps"] / max(rec.fps_required, 1.0)
    unique_limits = []
    for item in limitations:
        if item not in unique_limits:
            unique_limits.append(item)

    return CameraVariant(
        label=camera_model,
        overall_factor=round(min(res_factor, fps_factor), 2),
        camera_model=camera_model,
        camera_price_usd=camera["price_usd"],
        resolution=camera["resolution"],
        sensor_format=camera["sensor_format"],
        shutter_type=camera.get("shutter", ""),
        fps_max=camera["max_fps"],
        interface=camera["interface"],
        camera_type=camera_type,
        camera_notes=camera.get("notes", ""),
        focal_length_mm=round(focal_length, 1),
        aperture=aperture,
        lens_model=lens_model,
        lens_price_usd=lens_price,
        lens_mount=lens["mount"] if lens else preferred_mount,
        lens_sensor_coverage=lens["sensor_coverage"] if lens else "",
        depth_of_field_mm=round(dof_mm, 1),
        hfov_deg=round(hfov, 1),
        vfov_deg=round(vfov, 1),
        dfov_deg=round(dfov, 1),
        actual_fov_width_mm=round(actual_fov_w, 1),
        actual_fov_height_mm=round(actual_fov_h, 1),
        fov_covers_required=fov_covers,
        lighting_type=rec.lighting_notes or "",
        lighting_model=rec.lighting_model or "Не требуется",
        lighting_price_usd=lighting_price,
        lighting_power_w=round(rec.lighting_power_w or 0.0, 1),
        lighting_needed=(rec.lighting_decision == "needed"),
        lighting_note=rec.lighting_reason,
        spectrum=camera.get("mono_color", ""),
        rotated=rotated,
        fov_reserve_width_pct=round(fov_reserve_w, 1),
        fov_reserve_height_pct=round(fov_reserve_h, 1),
        housing_model=housing_model,
        housing_price_usd=housing_price,
        station_ip_rating=station_ip,
        num_cameras=num_cameras_v,
        total_price_usd=round(total_price, 0),
        budget_ok=station_price <= station_budget,
        bandwidth_mbps=round(bandwidth, 0),
        bandwidth_ok=bandwidth_ok,
        bandwidth_limit_mbps=round(bandwidth_limit, 0),
        warnings=unique_limits,
        fit_status=FIT_FULL if not unique_limits else FIT_LIMITED,
        limitations=unique_limits,
    )


def build_all_comparison_kits(req, rec) -> list:
    work_fov_w, work_fov_h, select_w, select_h = _working_fov_for_rec(req, rec)
    scan_mode = req.scan_mode if req.scan_mode in ("area", "line") else "area"
    valid = {variant.camera_model: variant for variant in rec.variants}
    kits = []
    for camera in CAMERA_DATABASE:
        camera_type = camera.get("type", "area")
        if scan_mode == "line" and camera_type != "line":
            continue
        if scan_mode != "line" and camera_type == "line":
            continue
        model = f"{camera['vendor']} {camera['model']}"
        if model in valid:
            variant = valid[model]
            variant.fit_status = FIT_FULL
            variant.limitations = []
            kits.append(variant)
            continue
        kits.append(
            assemble_comparison_kit(
                camera, req, rec, work_fov_w, work_fov_h, select_w, select_h
            )
        )
    kits.sort(key=lambda item: (
        0 if item.fit_status == FIT_FULL else 1,
        item.total_price_usd,
        item.camera_model,
    ))
    return kits


# ==============================================================================
# РАЗДЕЛ 6: ГЛАВНАЯ ФУНКЦИЯ
# ==============================================================================

def select_camera_system(req: CustomerRequirements, _split_boost: int = 0) -> CameraRecommendation:
    warnings = []
    compatibility_notes = []

    # Шаг 1: Разрешение — фактические пиксели FOV и дефекта
    req_w, req_h = calculate_required_resolution(
        req.fov_width_mm, req.fov_height_mm,
        req.defect_size_mm, req.min_pixels_per_defect
    )
    require_color = needs_color_camera(req)
    if require_color:
        warnings.append("Для контроля цвета подбираются только цветные камеры.")

    scan_mode = req.scan_mode if req.scan_mode in ("area", "line") else "area"
    fov_split_w = 1
    fov_split_h = 1
    work_fov_w = req.fov_width_mm
    work_fov_h = req.fov_height_mm
    select_w, select_h = req_w, req_h

    if scan_mode == "line":
        select_h = 2
        req_h = 2
        warnings.append("Режим линейного сканера: камера закрывает ширину ленты, кадр собирается по ходу движения.")
    else:
        fov_split_w, fov_split_h, work_fov_w, work_fov_h, select_w, select_h = plan_fov_split(
            req.fov_width_mm, req.fov_height_mm, req_w, req_h, req.overlap_pct
        )
        if _split_boost:
            for _ in range(_split_boost):
                if work_fov_w >= work_fov_h:
                    fov_split_w += 1
                else:
                    fov_split_h += 1
                work_fov_w, work_fov_h, select_w, select_h = tiles_for_split(
                    req.fov_width_mm, req.fov_height_mm, req_w, req_h,
                    fov_split_w, fov_split_h, req.overlap_pct
                )
            warnings.append(
                f"Поле дополнительно раздроблено до {fov_split_w}×{fov_split_h}: "
                f"объектив давал слишком широкий FOV для требуемых пикселей."
            )
        if fov_split_w > 1 or fov_split_h > 1:
            warnings.append(
                f"Одной камеры не хватает по разрешению: поле делится на "
                f"{fov_split_w}×{fov_split_h}, плитка {work_fov_w:.0f}×{work_fov_h:.0f} мм "
                f"с перекрытием {req.overlap_pct:.0f}%, {select_w}×{select_h} px."
            )

    # Шаг 2: Выдержка
    max_exposure_s = calculate_max_exposure_time(
        req.line_speed_mm_s, work_fov_w, select_w
    )
    max_exposure_ms = max_exposure_s * 1000

    # Шаг 3: FPS
    if scan_mode == "line":
        fps_required = line_rate_hz(
            req.line_speed_mm_s, req.defect_size_mm, req.min_pixels_per_defect
        )
    else:
        fps_required = calculate_required_fps(
            req, req.line_speed_mm_s, req.part_spacing_mm,
            req.images_per_part, req.is_moving
        )

    # Шаг 4: Затвор
    if scan_mode == "line" or (req.is_moving and req.line_speed_mm_s > 0):
        shutter_type = 'Global'
        shutter_text = "Global Shutter"
    else:
        shutter_type = 'Rolling'
        shutter_text = "Rolling Shutter"

    # Шаг 5: Решение о свете
    ambient_lux = AMBIENT_LIGHT_LUX.get(req.ambient_light, 300)
    lighting_decision, lighting_reason = decide_lighting_needed(
        req, max_exposure_ms, ambient_lux
    )

    lighting_mode_used = "none"
    strobe_pulse_us = 0.0
    strobe_duty_pct = 0.0
    lighting_count = 1
    strobe_peak_required_w = 0.0
    strobe_peak_available_w = 0.0
    if lighting_decision == "not_needed":
        lighting_type = "Рабочий свет цеха"
        lighting_model = "Не требуется"
        lighting_price = 0
        lighting_power_w = 0.0
        required_lux = 0
        lighting_notes = lighting_reason
        lighting_count = 0
    else:
        lighting_type, lighting_notes = select_lighting_type_for_scan(req)
        light_budget_preview = {
            BudgetLevel.LOW: 3000,
            BudgetLevel.MEDIUM: 10000,
            BudgetLevel.HIGH: 100000,
        }[req.budget] * 0.2
        lighting_type, coverage_note = resolve_lighting_type_for_fov(
            lighting_type, light_budget_preview, work_fov_w, work_fov_h, scan_mode
        )
        if coverage_note:
            lighting_notes = f"{lighting_notes} {coverage_note}"
            warnings.append(coverage_note)
        reflectivity_coef = REFLECTIVITY_COEFFICIENT.get(req.reflectivity.value, 0.4)
        sensor_sens = SENSOR_SENSITIVITY.get(
            'Global Shutter CMOS' if shutter_type == 'Global' else 'Rolling Shutter CMOS', 2.0
        )
        required_lux = calculate_required_illuminance(
            ambient_lux, reflectivity_coef, sensor_sens, max_exposure_s, 1.4
        )
        required_lux = max(required_lux, 500.0)
        if scan_mode == "line":
            # Линейный свет освещает узкую полосу, а не всё поле кадра.
            coverage_area_m2 = (work_fov_w / 1000.0) * 0.03
        else:
            coverage_area_m2 = (work_fov_w / 1000) * (work_fov_h / 1000)
        lighting_power_w = calculate_lighting_power(required_lux, coverage_area_m2)

        light_budget = {
            BudgetLevel.LOW: 3000,
            BudgetLevel.MEDIUM: 10000,
            BudgetLevel.HIGH: 100000,
        }[req.budget] * 0.2
        lighting_mode_used = "continuous"
        strobe_pulse_us = 0.0
        strobe_duty_pct = 0.0
        lighting_count = 1
        strobe_peak_required_w = 0.0
        strobe_peak_available_w = 0.0
        if needs_strobe(req, max_exposure_ms, lighting_power_w, lighting_type):
            lighting_mode_used = "strobe"
            pulse_s = max(max_exposure_s, 1e-6)
            strobe_pulse_us = pulse_s * 1e6
            strobe_duty_pct = min(100.0, pulse_s * max(fps_required, 1.0) * 100.0)
            overdrive = strobe_overdrive(pulse_s)
            if strobe_duty_pct > 10.0:
                overdrive = min(overdrive, 1.5)
                warnings.append(
                    "Скважность строба выше 10%: допустимый перегруз светодиодов снижен."
                )
            strobe_peak_required_w = lighting_power_w
            lighting_reason = (
                f"{lighting_reason} Постоянный свет недостаточен, нужен строб: "
                f"импульс {strobe_pulse_us:.0f} мкс, скважность {strobe_duty_pct:.2f}%, "
                f"пик ~{strobe_peak_required_w:.0f} Вт."
            )
            controller = select_strobe_controller(light_budget)
            if controller and "PD3" in str(controller.get("model", "")):
                overdrive = 1.0
                warnings.append(
                    "Контроллер CCS PD3 работает в стробе без перегруза: "
                    "пик равен номинальной мощности светильника."
                )
            light, lighting_count, strobe_peak_available_w = select_strobe_array(
                lighting_type, strobe_peak_required_w, light_budget, overdrive,
                work_fov_w, work_fov_h, scan_mode
            )
            if (
                light is None
                and lighting_type != "Барный свет"
                and lighting_type not in DIFFUSE_LIGHTING_TYPES
                and scan_mode != "line"
            ):
                lighting_type = "Барный свет"
                light, lighting_count, strobe_peak_available_w = select_strobe_array(
                    lighting_type, strobe_peak_required_w, light_budget, overdrive,
                    work_fov_w, work_fov_h, scan_mode
                )
                if light:
                    warnings.append(
                        "Для строба выбран барный свет: исходный тип не закрыл пик или FOV."
                    )
            if light:
                prefix = f"{lighting_count}× " if lighting_count > 1 else ""
                lighting_model = (
                    f"{prefix}{light['vendor']} {light['model']} "
                    f"({light['power_w']} Вт, строб, пик {strobe_peak_available_w:.0f} Вт)"
                )
                lighting_price = light['price_usd'] * lighting_count
                lighting_power_w = strobe_peak_available_w
                if strobe_peak_available_w + 1e-6 < strobe_peak_required_w:
                    warnings.append(
                        f"Пик строба {strobe_peak_available_w:.0f} Вт меньше расчёта "
                        f"{strobe_peak_required_w:.0f} Вт: нужна проверка яркости на образце."
                    )
                if controller:
                    lighting_model += f" + {controller['vendor']} {controller['model']}"
                    lighting_price += controller['price_usd']
                else:
                    warnings.append("Контроллер строба в каталоге не найден.")
            else:
                lighting_model = (
                    f"Не найдено: постоянный свет ~{lighting_power_w:.0f} Вт, "
                    f"строб ~{strobe_peak_required_w:.0f} Вт пик"
                )
                lighting_price = 0
                warnings.append(
                    "Постоянный свет для этой выдержки недостаточен, подходящий строб не найден."
                )
                strobe_capable = [
                    item for item in LIGHTING_DATABASE
                    if item.get("lighting_type") == lighting_type and item.get("strobe")
                ]
                if not strobe_capable:
                    warnings.append(
                        f"Для типа «{lighting_type}» в каталоге нет стробоскопического светильника."
                    )
        elif scan_mode == "line":
            required_line_power_w = lighting_power_w
            light, lighting_count, available, length_ok = select_line_light(
                work_fov_w, required_line_power_w, light_budget
            )
            if light:
                prefix = f"{lighting_count}× " if lighting_count > 1 else ""
                length_mm = light.get("length_mm", 0)
                lighting_model = (
                    f"{prefix}{light['vendor']} {light['model']} "
                    f"({light['power_w']} Вт, {length_mm:.0f} мм)"
                )
                lighting_price = light['price_usd'] * lighting_count
                lighting_power_w = available
                if not length_ok:
                    warnings.append(
                        f"Линейный свет {length_mm:.0f} мм короче ширины ленты "
                        f"{work_fov_w:.0f} мм."
                    )
                if available + 1e-6 < required_line_power_w:
                    warnings.append(
                        f"Каталожный линейный свет {available:.0f} Вт слабее расчёта "
                        f"{required_line_power_w:.0f} Вт: нужна проверка яркости на образце."
                    )
            else:
                lighting_model = f"Не найдено (нужно ~{lighting_power_w:.0f} Вт)"
                lighting_price = 0
                warnings.append("Подходящий линейный свет не найден.")
        else:
            light = select_lighting_from_database(
                lighting_type, lighting_power_w, light_budget,
                work_fov_w, work_fov_h, scan_mode
            )
            if light is None:
                typed = lights_of_type(
                    lighting_type, light_budget, work_fov_w, work_fov_h, scan_mode
                )
                if typed:
                    typed.sort(key=lambda item: item["power_w"], reverse=True)
                    strongest = typed[0]
                    lighting_count = max(1, math.ceil(lighting_power_w / strongest["power_w"]))
                    if strongest["price_usd"] * lighting_count > light_budget:
                        lighting_count = max(1, int(light_budget // strongest["price_usd"]))
                    light = strongest
                    available = strongest["power_w"] * lighting_count
                    if available + 1e-6 < lighting_power_w:
                        warnings.append(
                            f"Каталожный свет {available:.0f} Вт слабее расчёта "
                            f"{lighting_power_w:.0f} Вт: нужна проверка яркости на образце."
                        )
            if light:
                prefix = f"{lighting_count}× " if lighting_count > 1 else ""
                lighting_model = (
                    f"{prefix}{light['vendor']} {light['model']} ({light['power_w']} Вт)"
                )
                lighting_price = light['price_usd'] * lighting_count
            else:
                lighting_model = f"Не найдено (нужно ~{lighting_power_w:.0f} Вт)"
                lighting_price = 0
                warnings.append("Подходящий источник постоянного света не найден.")

    # Шаг 6: Интерфейс
    bit_depth = 8
    bandwidth_required = calculate_bandwidth_mbps((select_w, select_h), fps_required, bit_depth)
    if bandwidth_required < 950:
        interface = "GigE Vision"
    else:
        interface = "USB3 Vision"

    # Шаг 7: Бюджет (для совместимости)
    budget_limits = {
        BudgetLevel.LOW: 3000,
        BudgetLevel.MEDIUM: 10000,
        BudgetLevel.HIGH: 100000,
    }
    total_budget = budget_limits[req.budget] * req.num_cameras

    # Шаг 8: Выбор камер
    preferred_type = 'line' if scan_mode == 'line' else 'area'
    camera_options_list = select_camera_options(
        (select_w, select_h), shutter_type, fps_required,
        server_distance_m=req.server_distance_m,
        preferred_type=preferred_type,
        require_color=require_color,
        allow_rotate=(scan_mode != 'line'),
        min_ip_rating=req.min_ip_rating,
    )

    if not camera_options_list:
        warnings.append("Не найдено ни одной камеры под требования.")
        if require_color:
            warnings.append("Нет цветной камеры под разрешение, FPS и затвор.")
        if req.min_ip_rating:
            warnings.append(
                f"Нет камеры или кожуха с IP{req.min_ip_rating} под остальные требования."
            )

    # Шаг 9: Собираем варианты
    variants = []
    skipped_no_lens = 0
    skipped_budget = 0
    skipped_fov = 0
    skipped_pixels = 0
    skipped_vignette = 0
    skip_notes = {}
    coverage_hfov = coverage_vfov = None
    for i, entry in enumerate(camera_options_list):
        camera = entry['camera']
        factor = entry['overall_factor']
        bandwidth_mbps = entry['bandwidth_mbps']
        bandwidth_limit = entry['bandwidth_limit_mbps']
        rotated = bool(entry.get('rotated'))

        camera_model = f"{camera['vendor']} {camera['model']}"
        camera_price = camera['price_usd']
        sensor_format = camera['sensor_format']
        camera_type = camera.get('type', 'area')
        camera_notes = camera.get('notes', '')

        # Объектив: размер сенсора из пикселя, при повороте стороны меняются местами
        native_w_mm, native_h_mm = sensor_size_mm(camera)
        if rotated:
            sensor_width_mm, sensor_height_mm = native_h_mm, native_w_mm
        else:
            sensor_width_mm, sensor_height_mm = native_w_mm, native_h_mm
        focal_length_target = calculate_focal_length(
            sensor_width_mm, req.working_distance_mm, work_fov_w
        )

        preferred_mount = req.preferred_mount.value
        if camera_type == 'line':
            preferred_mount = camera.get('mount', 'M42')
        if preferred_mount not in AVAILABLE_LENS_MOUNTS and camera_type != 'line':
            skipped_no_lens += 1
            skip_notes[camera_model] = f"нет объективов {preferred_mount}"
            continue

        station_budget = budget_limits[req.budget]
        housing_reserve = 0.0
        if req.min_ip_rating and parse_ip_rating(camera.get("ip_rating")) < req.min_ip_rating:
            preview = housings_for_camera(camera, req.min_ip_rating)
            if not preview:
                skip_notes[camera_model] = f"нет кожуха IP{req.min_ip_rating}"
                continue
            housing_reserve = float(preview[0].get("price_usd") or 0)
        if camera_price + housing_reserve > station_budget:
            skipped_budget += 1
            skip_notes[camera_model] = "камера дороже бюджета"
            continue

        lens_budget = max(station_budget - camera_price - housing_reserve, 0)
        lens = None
        telecentric = None
        if req.camera_tilt_deg > 5 and camera_type != 'line':
            telecentric = select_telecentric_lens(
                lens_budget, preferred_mount, sensor_width_mm, sensor_height_mm,
                work_fov_w, work_fov_h if scan_mode != 'line' else None,
                req.working_distance_mm,
                camera=camera,
                min_ip_rating=req.min_ip_rating,
            )
        if telecentric:
            lens = telecentric
        else:
            cam_res = camera['resolution']
            oriented_res = (cam_res[1], cam_res[0]) if rotated else cam_res
            lens = select_lens_from_database(
                focal_length_target, lens_budget,
                preferred_mount=preferred_mount,
                sensor_format=sensor_format,
                required_fov_width_mm=work_fov_w,
                required_fov_height_mm=work_fov_h if scan_mode != 'line' else None,
                working_distance_mm=req.working_distance_mm,
                sensor_width_mm=sensor_width_mm,
                sensor_height_mm=sensor_height_mm,
                camera_resolution=oriented_res,
                required_pixels=(select_w, select_h),
                scan_mode=scan_mode,
                camera=camera,
                min_ip_rating=req.min_ip_rating,
            )

        if lens is None:
            skipped_no_lens += 1
            skip_notes[camera_model] = "нет объектива под FOV и пиксели"
            continue
        if not lens_covers_sensor(lens, sensor_width_mm, sensor_height_mm):
            skipped_vignette += 1
            skip_notes[camera_model] = "объектив не закрывает сенсор"
            continue

        lens_price = lens['price_usd']
        focal_length = lens['focal_length_mm']
        aperture = lens['max_aperture']
        lens_mount = lens['mount']
        lens_sensor_coverage = lens['sensor_coverage']
        if lens.get("type") == "telecentric":
            magnification = float(lens["magnification"])
            lens_model = (
                f"{lens['model']} (телецентрик {magnification:.3f}x, f/{lens['max_aperture']})"
            )
            actual_fov_w = sensor_width_mm / magnification
            actual_fov_h = sensor_height_mm / magnification
            hfov = math.degrees(2 * math.atan(actual_fov_w / (2 * max(req.working_distance_mm, 1e-6))))
            vfov = math.degrees(2 * math.atan(actual_fov_h / (2 * max(req.working_distance_mm, 1e-6))))
            dfov = math.degrees(2 * math.atan(
                math.hypot(actual_fov_w, actual_fov_h) / (2 * max(req.working_distance_mm, 1e-6))
            ))
            dof_mm = max(actual_fov_w, actual_fov_h) * 0.05
            fov_warnings = []
            lens_wd = float(lens.get("working_distance_mm") or req.working_distance_mm)
            if abs(lens_wd - req.working_distance_mm) > 20:
                fov_warnings.append(
                    f"Телецентрик рассчитан на {lens_wd:.0f} мм, в задаче {req.working_distance_mm:.0f} мм."
                )
        else:
            lens_model = f"{lens['model']} ({lens['focal_length_mm']} мм, f/{lens['max_aperture']})"
            dof_mm = calculate_depth_of_field(focal_length, aperture, req.working_distance_mm)
            if focal_length > 0:
                hfov, vfov, dfov = calculate_field_of_view_angles(
                    sensor_width_mm, sensor_height_mm, focal_length
                )
            else:
                hfov, vfov, dfov = 0.0, 0.0, 0.0
            actual_fov_w, actual_fov_h, fov_warnings = check_fov_coverage(
                hfov, vfov, req.working_distance_mm,
                work_fov_w, work_fov_h
            )
        if scan_mode == 'line':
            fov_warnings = [w for w in fov_warnings if "высоте" not in w]
            fov_covers = actual_fov_w >= work_fov_w
        else:
            fov_covers = actual_fov_w >= work_fov_w and actual_fov_h >= work_fov_h
        if not fov_covers:
            skipped_fov += 1
            skip_notes[camera_model] = "объектив не закрывает FOV"
            continue
        if scan_mode == "line" and actual_fov_w > work_fov_w * LINE_FOV_MAX_RATIO:
            skipped_fov += 1
            skip_notes[camera_model] = "поле объектива шире ленты"
            continue
        cam_res = camera['resolution']
        oriented_w, oriented_h = (cam_res[1], cam_res[0]) if rotated else cam_res
        pixels_w, pixels_h = pixels_on_required_field(
            oriented_w, oriented_h, actual_fov_w, actual_fov_h,
            work_fov_w, work_fov_h, scan_mode,
        )
        if pixels_w + 1e-6 < select_w or (scan_mode != 'line' and pixels_h + 1e-6 < select_h):
            skipped_pixels += 1
            skip_notes[camera_model] = "на поле не хватает пикселей"
            continue
        fov_reserve_w = ((actual_fov_w / max(work_fov_w, 1e-6)) - 1.0) * 100.0
        fov_reserve_h = 0.0 if scan_mode == 'line' else (
            (actual_fov_h / max(work_fov_h, 1e-6)) - 1.0
        ) * 100.0
        if (fov_split_w > 1 or fov_split_h > 1) and scan_mode != 'line':
            if actual_fov_w > work_fov_w * 1.25 or actual_fov_h > work_fov_h * 1.25:
                fov_warnings.append(
                    f"FOV объектива {actual_fov_w:.0f}×{actual_fov_h:.0f} мм шире плитки "
                    f"{work_fov_w:.0f}×{work_fov_h:.0f} мм и может захватить соседнюю плитку."
                )

        # Проверка пропорций уже с учётом выбранного поворота сенсора
        req_ratio = work_fov_w / max(work_fov_h, 1)
        cam_ratio = oriented_w / max(oriented_h, 1)

        ratio_diff = abs(req_ratio - cam_ratio)
        warnings_local = []
        if scan_mode == 'line':
            ratio_diff = 0
        if rotated:
            warnings_local.append(
                f"Сенсор повёрнут на 90°: {cam_res[0]}×{cam_res[1]} → "
                f"{oriented_w}×{oriented_h}."
            )
        if ratio_diff > 0.3:
            warnings_local.append(
                f"⚠ Пропорции FOV и сенсора различаются "
                f"({req_ratio:.2f} vs {cam_ratio:.2f})."
            )

        area_cameras, _ = calculate_cameras_for_area(req, hfov, vfov)
        num_cameras_v = max(area_cameras, 1) * fov_split_w * fov_split_h
        housing = None
        housing_model = ""
        housing_price = 0.0
        station_ip = camera.get("ip_rating", "")
        if req.min_ip_rating and parse_ip_rating(camera.get("ip_rating")) < req.min_ip_rating:
            housing = select_housing(camera, req.min_ip_rating, lens)
            if housing is None:
                skipped_no_lens += 1
                skip_notes[camera_model] = "объектив не входит в кожух"
                warnings_local_housing = (
                    f"Для IP{req.min_ip_rating} нужен кожух, но выбранный объектив "
                    f"не проходит по длине или диаметру."
                )
                if warnings_local_housing not in warnings:
                    warnings.append(warnings_local_housing)
                continue
            housing_model = f"{housing['vendor']} {housing['model']}"
            housing_price = float(housing.get("price_usd") or 0)
            station_ip = housing.get("ip_rating", station_ip)
        station_price = camera_price + lens_price + lighting_price + housing_price
        total_price = station_price * num_cameras_v
        if station_price > station_budget:
            skipped_budget += 1
            skip_notes[camera_model] = "комплект дороже бюджета"
            continue
        coverage_hfov, coverage_vfov = hfov, vfov

        variant_warnings = list(warnings) + fov_warnings + warnings_local
        if lighting_decision != "not_needed" and lighting_price == 0:
            variant_warnings.append(lighting_model)
        if lens is not None:
            compat = check_camera_lens_compatibility(camera, lens)
            if any("виньетирование" in note for note in compat):
                skipped_vignette += 1
                skip_notes[camera_model] = "объектив не закрывает сенсор"
                continue
            if compat:
                variant_warnings.extend(compat)
        if housing:
            variant_warnings.append(
                f"IP станции {station_ip} за счёт кожуха {housing_model}."
            )
            max_len = housing.get("max_lens_length_mm")
            if max_len and not lens.get("length_mm"):
                variant_warnings.append(
                    f"Проверьте посадку объектива в кожух: длина до {max_len:.0f} мм, "
                    f"диаметр до {housing.get('max_lens_diameter_mm', 0):.0f} мм."
                )
            elif (
                lens.get("length_mm")
                and housing.get("max_lens_length_mm")
                and float(lens["length_mm"]) > float(housing["max_lens_length_mm"])
            ):
                variant_warnings.append(
                    "Для этой длины объектива нужны дополнительные кольца кожуха."
                )
            if camera.get("vendor") in ("Hikrobot", "Huaray") and housing.get("vendor") == "VA Imaging":
                variant_warnings.append(
                    "Совместимость кожуха VA Imaging с этой камерой нужно проверить по габаритам."
                )
        iface_notes = check_camera_interface_notes(camera, req.server_distance_m)
        if iface_notes:
            variant_warnings.extend(iface_notes)

        variants.append(CameraVariant(
            label=f"Вариант {i+1}",
            overall_factor=round(factor, 2),
            camera_model=camera_model,
            camera_price_usd=camera_price,
            resolution=camera['resolution'],
            sensor_format=sensor_format,
            shutter_type=shutter_text,
            fps_max=camera['max_fps'],
            interface=camera['interface'],
            camera_type=camera_type,
            camera_notes=camera_notes,
            focal_length_mm=round(focal_length, 1),
            aperture=aperture,
            lens_model=lens_model,
            lens_price_usd=lens_price,
            lens_mount=lens_mount,
            lens_sensor_coverage=lens_sensor_coverage,
            depth_of_field_mm=round(dof_mm, 1),
            hfov_deg=round(hfov, 1),
            vfov_deg=round(vfov, 1),
            dfov_deg=round(dfov, 1),
            actual_fov_width_mm=round(actual_fov_w, 1),
            actual_fov_height_mm=round(actual_fov_h, 1),
            fov_covers_required=fov_covers,
            lighting_type=lighting_type,
            lighting_model=lighting_model,
            lighting_price_usd=lighting_price,
            lighting_power_w=round(lighting_power_w, 1),
            lighting_needed=(lighting_decision == "needed"),
            lighting_note=lighting_reason,
            spectrum=camera.get("mono_color", ""),
            rotated=rotated,
            fov_reserve_width_pct=round(fov_reserve_w, 1),
            fov_reserve_height_pct=round(fov_reserve_h, 1),
            housing_model=housing_model,
            housing_price_usd=housing_price,
            station_ip_rating=station_ip,
            num_cameras=num_cameras_v,
            total_price_usd=round(total_price, 0),
            budget_ok=station_price <= station_budget,
            bandwidth_mbps=round(bandwidth_mbps, 0),
            bandwidth_ok=True,
            bandwidth_limit_mbps=round(bandwidth_limit, 0),
            warnings=variant_warnings,
        ))

    if camera_options_list and not variants:
        if skipped_no_lens:
            warnings.append(
                f"Для {skipped_no_lens} камер не найден объектив "
                f"под крепление {req.preferred_mount.value} и покрытие FOV."
            )
        if skipped_budget:
            warnings.append(
                f"{skipped_budget} комплектов отброшены: цена станции выше бюджета "
                f"${budget_limits[req.budget]:.0f}."
            )
        if skipped_fov:
            warnings.append(
                f"{skipped_fov} комплектов отброшены: объектив не подходит по FOV."
            )
        if skipped_pixels:
            warnings.append(
                f"{skipped_pixels} комплектов отброшены: на требуемом поле не хватает пикселей."
            )
        if skipped_vignette:
            warnings.append(
                f"{skipped_vignette} комплектов отброшены: объектив не закрывает сенсор."
            )
        if (
            not variants
            and req.defect_size_mm <= 0.05
            and req.working_distance_mm >= 800
            and scan_mode != "line"
        ):
            warnings.append(
                "Для дефекта 0.05 мм на 800 мм нужен C-объектив около 150 мм "
                "с покрытием 1\" и рабочей дистанцией до 800 мм. "
                "В каталоге такого объектива нет: 100 мм даёт слишком широкое поле, "
                "а найденные 150 мм имеют слишком большую минимальную дистанцию "
                "или не закрывают сенсор 1\"."
            )

    # Перспектива
    if variants:
        first = variants[0]
        fov_center, fov_near, fov_far, perspective_pct = calculate_tilt_and_perspective(
            req.working_distance_mm, req.fov_width_mm,
            req.camera_tilt_deg, first.hfov_deg
        )
    else:
        fov_center, fov_near, fov_far, perspective_pct = (0, 0, 0, 0)

    if variants:
        num_cameras_actual, num_cameras_notes = calculate_cameras_for_area(
            req, variants[0].hfov_deg, variants[0].vfov_deg
        )
    elif coverage_hfov and coverage_vfov:
        num_cameras_actual, num_cameras_notes = calculate_cameras_for_area(
            req, coverage_hfov, coverage_vfov
        )
    else:
        num_cameras_actual, num_cameras_notes = req.num_cameras, ""

    if fov_split_w > 1 or fov_split_h > 1:
        num_cameras_actual *= fov_split_w * fov_split_h
        split_note = (
            f"Дробление FOV {fov_split_w}×{fov_split_h}: "
            f"плитка {work_fov_w:.0f}×{work_fov_h:.0f} мм, "
            f"перекрытие {req.overlap_pct:.0f}%."
        )
        num_cameras_notes = f"{num_cameras_notes} {split_note}".strip()

    if req.camera_tilt_deg > 5:
        if variants and any("телецентрик" in v.lens_model for v in variants):
            warnings.append(
                "Наклон больше 5°: в комплектах есть телецентрический объектив."
            )
        else:
            warnings.append(
                "Наклон больше 5°: для измерений лучше телецентрический объектив."
            )
    if req.preferred_mount.value not in AVAILABLE_LENS_MOUNTS and scan_mode != "line":
        warnings.append(
            f"В каталоге нет объективов {req.preferred_mount.value}. "
            f"Доступны: {', '.join(AVAILABLE_LENS_MOUNTS)}."
        )

    rec = CameraRecommendation(
        variants=variants,
        fps_required=round(fps_required, 1),
        max_exposure_time_ms=round(max_exposure_ms, 3),
        required_illuminance_lux=round(required_lux, 0),
        lighting_notes=lighting_notes,
        lighting_decision=lighting_decision,
        lighting_reason=lighting_reason,
        num_cameras_actual=num_cameras_actual,
        num_cameras_notes=num_cameras_notes,
        perspective_distortion_pct=round(perspective_pct, 1),
        fov_edge_near_mm=round(fov_near, 1),
        fov_edge_far_mm=round(fov_far, 1),
        fov_center_mm=round(fov_center, 1),
        camera_tilt_deg=req.camera_tilt_deg,
        required_width_px=req_w,
        required_height_px=req_h,
        lighting_mode_used=lighting_mode_used,
        strobe_pulse_us=round(strobe_pulse_us, 1),
        strobe_duty_pct=round(strobe_duty_pct, 3),
        fov_split_w=fov_split_w,
        fov_split_h=fov_split_h,
        catalog_verified_on=str(CATALOG_META.get("verified_on", "")),
        lighting_count=lighting_count,
        strobe_peak_required_w=round(strobe_peak_required_w, 1),
        strobe_peak_available_w=round(strobe_peak_available_w, 1),
        compatibility_notes=compatibility_notes,
        warnings=warnings,
        skip_notes=skip_notes,
        lighting_model=lighting_model,
        lighting_price_usd=lighting_price,
        lighting_power_w=lighting_power_w,
    )
    rec.comparison_kits = build_all_comparison_kits(req, rec)
    if (
        scan_mode != "line"
        and not rec.variants
        and _split_boost < 6
        and (skipped_pixels or skipped_no_lens or skipped_fov)
    ):
        retry = select_camera_system(req, _split_boost=_split_boost + 1)
        if retry.variants:
            return retry
    return rec


