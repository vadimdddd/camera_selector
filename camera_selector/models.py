"""Перечисления и структуры данных."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

# ==============================================================================
# РАЗДЕЛ 2: ПЕРЕЧИСЛЕНИЯ
# ==============================================================================

class DefectType(str, Enum):
    SCRATCH = "царапина"
    CHIP = "скол"
    DISPLACEMENT = "смещение"
    MISSING = "отсутствие"
    COLOR = "цвет"
    CRACK = "трещина"


class Material(str, Enum):
    METAL = "металл"
    PLASTIC = "пластик"
    GLASS = "стекло"
    FABRIC = "ткань"
    CERAMIC = "керамика"


class Reflectivity(str, Enum):
    MATTE = "матовая (резина, ткань)"
    SEMI_MATTE = "полуматовая (пластик, краска)"
    GLOSSY = "глянцевая (металл, стекло)"
    MIRROR = "зеркальная (полировка, хром)"


class Contrast(str, Enum):
    DARK_ON_LIGHT = "тёмный на светлом"
    LIGHT_ON_DARK = "светлый на тёмном"
    COLOR = "цветной"


class BudgetLevel(str, Enum):
    LOW = "низкий"
    MEDIUM = "средний"
    HIGH = "высокий"


class LensMount(str, Enum):
    C = "C"
    CS = "CS"
    M12 = "M12"
    M42 = "M42"
    M58 = "M58"
    M72 = "M72"
    F = "F"


class TaskType(str, Enum):
    INSPECTION = "inspection"
    TRACKING = "tracking"
    DETECTION = "detection"


# ==============================================================================
# РАЗДЕЛ 3: СТРУКТУРЫ ДАННЫХ
# ==============================================================================

@dataclass
class CustomerRequirements:
    defect_size_mm: float
    defect_type: DefectType
    material: Material
    reflectivity: Reflectivity
    contrast: Contrast
    fov_width_mm: float
    fov_height_mm: float
    working_distance_mm: float
    line_speed_mm_s: float
    part_spacing_mm: float
    images_per_part: int
    is_moving: bool
    min_pixels_per_defect: int = 4
    ambient_light: str = "обычный цех"
    budget: BudgetLevel = BudgetLevel.MEDIUM
    num_cameras: int = 1
    preferred_mount: LensMount = LensMount.C
    camera_tilt_deg: float = 0.0
    server_distance_m: float = 3.0
    total_area_width_m: Optional[float] = None
    total_area_height_m: Optional[float] = None
    overlap_pct: float = 20.0
    task_type: str = "inspection"
    object_speed_mm_s: float = 0.0
    shift_ratio: float = 0.3
    lighting_mode: str = "auto"
    scan_mode: str = "area"
    min_ip_rating: int = 0


@dataclass
class CameraVariant:
    label: str
    overall_factor: float
    camera_model: str
    camera_price_usd: float
    resolution: tuple
    sensor_format: str
    shutter_type: str
    fps_max: float
    interface: str
    camera_type: str
    camera_notes: str
    focal_length_mm: float
    aperture: float
    lens_model: str
    lens_price_usd: float
    lens_mount: str
    lens_sensor_coverage: str
    depth_of_field_mm: float
    hfov_deg: float
    vfov_deg: float
    dfov_deg: float
    actual_fov_width_mm: float
    actual_fov_height_mm: float
    fov_covers_required: bool
    lighting_type: str
    lighting_model: str
    lighting_price_usd: float
    lighting_power_w: float
    lighting_needed: bool
    lighting_note: str
    num_cameras: int
    total_price_usd: float
    budget_ok: bool
    bandwidth_mbps: float = 0.0
    bandwidth_ok: bool = True
    bandwidth_limit_mbps: float = 0.0
    spectrum: str = ""
    rotated: bool = False
    fov_reserve_width_pct: float = 0.0
    fov_reserve_height_pct: float = 0.0
    housing_model: str = ""
    housing_price_usd: float = 0.0
    station_ip_rating: str = ""
    warnings: list = field(default_factory=list)
    fit_status: str = "камера полностью подходит под задачу"
    limitations: list = field(default_factory=list)


@dataclass
class CameraRecommendation:
    variants: list = field(default_factory=list)
    fps_required: float = 0
    max_exposure_time_ms: float = 0
    required_illuminance_lux: float = 0
    lighting_notes: str = ""
    lighting_decision: str = ""
    lighting_reason: str = ""
    num_cameras_actual: int = 1
    num_cameras_notes: str = ""
    perspective_distortion_pct: float = 0
    fov_edge_near_mm: float = 0
    fov_edge_far_mm: float = 0
    fov_center_mm: float = 0
    camera_tilt_deg: float = 0
    required_width_px: int = 0
    required_height_px: int = 0
    lighting_mode_used: str = "continuous"
    strobe_pulse_us: float = 0.0
    strobe_duty_pct: float = 0.0
    fov_split_w: int = 1
    fov_split_h: int = 1
    catalog_verified_on: str = ""
    lighting_count: int = 1
    strobe_peak_required_w: float = 0.0
    strobe_peak_available_w: float = 0.0
    compatibility_notes: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    skip_notes: dict = field(default_factory=dict)
    lighting_model: str = ""
    lighting_price_usd: float = 0.0
    lighting_power_w: float = 0.0
    comparison_kits: list = field(default_factory=list)


