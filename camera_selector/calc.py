"""Расчёт разрешения, оптики, DOF и полосы."""
import math

from .catalogs import (
    INTERFACE_BANDWIDTH_MBPS, INTERFACE_BANDWIDTH_SAFETY,
    SENSOR_HEIGHT_RATIO, SENSOR_WIDTH_MM,
)
from .models import Contrast, DefectType

# ==============================================================================
# РАЗДЕЛ 4: ФУНКЦИИ РАСЧЁТА
# ==============================================================================

def calculate_fps_for_tracking(object_speed_mm_s, object_size_mm, shift_ratio=0.3):
    if object_size_mm <= 0 or object_speed_mm_s <= 0:
        return 10.0
    max_shift_mm = object_size_mm * shift_ratio
    return object_speed_mm_s / max_shift_mm


def calculate_required_resolution(fov_width_mm, fov_height_mm,
                                   defect_size_mm, min_pixels_per_defect):
    """Возвращает фактическое требуемое разрешение в пикселях.

    Камера проходит отбор, если её сенсор не меньше этих значений.
    Сетка STANDARD_RESOLUTIONS больше не поднимает планку.
    """
    pixels_per_mm = min_pixels_per_defect / defect_size_mm
    required_width_px = math.ceil(fov_width_mm * pixels_per_mm)
    required_height_px = math.ceil(fov_height_mm * pixels_per_mm)
    return required_width_px, required_height_px


def needs_color_camera(req) -> bool:
    """Цветная камера обязательна для контроля цвета."""
    return req.defect_type == DefectType.COLOR or req.contrast == Contrast.COLOR


def sensor_size_mm(camera) -> tuple:
    """Ширина и высота сенсора в мм: из пикселя и разрешения, иначе из формата."""
    res_w, res_h = camera.get("resolution", (0, 0))
    pixel_um = camera.get("pixel_size_um") or 0
    if pixel_um > 0 and res_w > 0 and res_h > 0:
        return res_w * pixel_um / 1000.0, max(res_h, 1) * pixel_um / 1000.0
    width = SENSOR_WIDTH_MM.get(camera.get("sensor_format"), 6.4)
    if width <= 0:
        width = 6.4
    return width, width * SENSOR_HEIGHT_RATIO


def choose_sensor_rotation(res_w, res_h, req_w, req_h):
    """None — камера не проходит; False — без поворота; True — поворот на 90°."""
    native_ok = res_w >= req_w and res_h >= req_h
    rotated_ok = res_h >= req_w and res_w >= req_h
    if not native_ok and not rotated_ok:
        return None
    if native_ok and not rotated_ok:
        return False
    if rotated_ok and not native_ok:
        return True
    req_ratio = req_w / max(req_h, 1)
    native_err = abs((res_w / max(res_h, 1)) - req_ratio)
    rotated_err = abs((res_h / max(res_w, 1)) - req_ratio)
    return rotated_err < native_err


def calculate_max_exposure_time(line_speed_mm_s, fov_width_mm,
                                 sensor_width_px, max_blur_pixels=1.0):
    if line_speed_mm_s <= 0:
        return 1.0
    mm_per_pixel = fov_width_mm / sensor_width_px
    return (max_blur_pixels * mm_per_pixel) / line_speed_mm_s


def calculate_required_fps(req, line_speed_mm_s, part_spacing_mm,
                            images_per_part, is_moving):
    if req.task_type == "tracking":
        fps = calculate_fps_for_tracking(
            req.object_speed_mm_s or line_speed_mm_s,
            req.defect_size_mm,
            req.shift_ratio
        )
        return max(fps, 25.0)

    if not is_moving or part_spacing_mm <= 0:
        return 10.0
    return max(10.0, (line_speed_mm_s / part_spacing_mm) * images_per_part)


def calculate_focal_length(sensor_width_mm, working_distance_mm, fov_width_mm):
    return (sensor_width_mm * working_distance_mm) / fov_width_mm


def calculate_field_of_view_angles(sensor_width_mm, sensor_height_mm, focal_length_mm):
    hfov_rad = 2 * math.atan(sensor_width_mm / (2 * focal_length_mm))
    vfov_rad = 2 * math.atan(sensor_height_mm / (2 * focal_length_mm))
    diagonal_mm = math.sqrt(sensor_width_mm ** 2 + sensor_height_mm ** 2)
    dfov_rad = 2 * math.atan(diagonal_mm / (2 * focal_length_mm))
    return (math.degrees(hfov_rad), math.degrees(vfov_rad), math.degrees(dfov_rad))


def calculate_fov_from_angles(hfov_deg, vfov_deg, working_distance_mm):
    hfov_rad = math.radians(hfov_deg)
    vfov_rad = math.radians(vfov_deg)
    width_mm = 2 * working_distance_mm * math.tan(hfov_rad / 2)
    height_mm = 2 * working_distance_mm * math.tan(vfov_rad / 2)
    return width_mm, height_mm


def check_fov_coverage(hfov_deg, vfov_deg, working_distance_mm,
                        required_fov_w_mm, required_fov_h_mm):
    actual_w, actual_h = calculate_fov_from_angles(
        hfov_deg, vfov_deg, working_distance_mm
    )
    warnings = []
    if actual_w < required_fov_w_mm * 0.95:
        warnings.append(
            f"FOV по ширине: {actual_w:.0f} мм < требуется {required_fov_w_mm:.0f} мм."
        )
    if actual_h < required_fov_h_mm * 0.95:
        warnings.append(
            f"FOV по высоте: {actual_h:.0f} мм < требуется {required_fov_h_mm:.0f} мм."
        )
    return actual_w, actual_h, warnings


def calculate_cameras_for_area(req, hfov_deg, vfov_deg):
    if req.total_area_width_m is None or req.total_area_height_m is None:
        return req.num_cameras, ""

    fov_w_mm, fov_h_mm = calculate_fov_from_angles(
        hfov_deg, vfov_deg, req.working_distance_mm
    )
    fov_w_m = fov_w_mm / 1000.0
    fov_h_m = fov_h_mm / 1000.0

    if fov_w_m <= 0 or fov_h_m <= 0:
        return req.num_cameras, ""

    overlap = 1.0 - (req.overlap_pct / 100.0)
    eff_fov_w = fov_w_m * overlap
    eff_fov_h = fov_h_m * overlap

    n_w = math.ceil(req.total_area_width_m / eff_fov_w)
    n_h = math.ceil(req.total_area_height_m / eff_fov_h)
    total = n_w * n_h

    notes = (
        f"Зона {req.total_area_width_m}×{req.total_area_height_m} м. "
        f"Одна камера покрывает {fov_w_m:.1f}×{fov_h_m:.1f} м. "
        f"С перекрытием {req.overlap_pct}% нужно {n_w}×{n_h} = {total} камер."
    )
    return total, notes


def calculate_tilt_and_perspective(working_distance_mm, fov_width_mm,
                                    camera_tilt_deg, hfov_deg):
    tilt_rad = math.radians(camera_tilt_deg)
    half_fov = fov_width_mm / 2.0
    depth_shift = half_fov * math.tan(tilt_rad)
    dist_near = working_distance_mm - depth_shift
    dist_far = working_distance_mm + depth_shift
    if dist_near > 0:
        fov_near = fov_width_mm * (dist_near / working_distance_mm)
    else:
        fov_near = 0.0
    fov_far = fov_width_mm * (dist_far / working_distance_mm)
    if fov_near > 0:
        perspective_pct = ((fov_far - fov_near) / fov_width_mm) * 100.0
    else:
        perspective_pct = 100.0
    return (fov_width_mm, fov_near, fov_far, perspective_pct)


def calculate_depth_of_field(focal_length_mm, aperture,
                              working_distance_mm, circle_of_confusion_mm=0.005):
    f = focal_length_mm
    N = aperture
    c = circle_of_confusion_mm
    s = working_distance_mm
    hyperfocal_mm = (f ** 2) / (N * c) + f
    near_mm = (hyperfocal_mm * s) / (hyperfocal_mm + (s - f))
    far_mm = (hyperfocal_mm * s) / (hyperfocal_mm - (s - f))
    return abs(far_mm - near_mm)


def calculate_required_illuminance(ambient_lux, reflectivity_coefficient,
                                    sensor_sensitivity, max_exposure_time_s, aperture,
                                    quantum_efficiency=0.6):
    base_lux = (sensor_sensitivity * (aperture ** 2)) / \
               max(max_exposure_time_s * quantum_efficiency, 1e-6)
    reflection_compensation = 1.0 / max(reflectivity_coefficient, 0.2)
    ambient_compensation = max(0.3, 1.0 - ambient_lux / 500.0)
    return base_lux * reflection_compensation * ambient_compensation


def calculate_lighting_power(required_lux, coverage_area_m2,
                              led_efficiency_lm_per_w=120.0,
                              optics_efficiency=0.8,
                              safety_factor=1.5):
    if coverage_area_m2 <= 0 or required_lux <= 0:
        return 0.0
    total_lumens = required_lux * coverage_area_m2
    effective_lm_per_w = led_efficiency_lm_per_w * optics_efficiency
    power_w = total_lumens / effective_lm_per_w * safety_factor
    return power_w


# ------------------------------------------------------------------------------
# ПРОПУСКНАЯ СПОСОБНОСТЬ
# ------------------------------------------------------------------------------

def calculate_bandwidth_mbps(resolution, fps, bit_depth=8):
    """Считает требуемую пропускную способность в Мбит/с."""
    if not resolution or len(resolution) < 2:
        return 0.0
    res_w, res_h = resolution
    if res_h == 2:
        # Линейный сканер — res_h = 2, считаем по line rate
        # bandwidth = ширина × line_rate × bit_depth
        return res_w * fps * bit_depth / 1e6
    return res_w * res_h * fps * bit_depth / 1e6


def check_bandwidth(camera, fps_required):
    """
    Проверяет, хватит ли пропускной способности интерфейса.

    Возвращает:
        (bandwidth_mbps, limit_mbps, ok, note)
    """
    interface = camera.get('interface', '')
    resolution = camera.get('resolution', (0, 0))

    bandwidth = calculate_bandwidth_mbps(resolution, fps_required, bit_depth=8)

    limit = INTERFACE_BANDWIDTH_MBPS.get(interface, 0)
    effective_limit = limit * INTERFACE_BANDWIDTH_SAFETY

    ok = bandwidth <= effective_limit

    note = ""
    if not ok:
        note = (
            f"⚠ {interface}: нужно {bandwidth:.0f} Мбит/с > "
            f"лимит {effective_limit:.0f} Мбит/с. "
            f"Снизьте FPS или разрешение."
        )

    return bandwidth, effective_limit, ok, note


