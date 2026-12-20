"""Эталонные сцены калькулятора: разрешение, цвет, бюджет, объектив, отчёт."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import check_camera as cc


def make_req(**kwargs):
    data = dict(
        defect_size_mm=0.5,
        defect_type=cc.DefectType.DISPLACEMENT,
        material=cc.Material.METAL,
        reflectivity=cc.Reflectivity.SEMI_MATTE,
        contrast=cc.Contrast.DARK_ON_LIGHT,
        fov_width_mm=500,
        fov_height_mm=300,
        working_distance_mm=800,
        line_speed_mm_s=0,
        part_spacing_mm=200,
        images_per_part=1,
        is_moving=False,
    )
    data.update(kwargs)
    return cc.CustomerRequirements(**data)


def test_required_resolution_uses_actual_pixels():
    width_px, height_px = cc.calculate_required_resolution(500, 300, 0.5, 4)
    assert (width_px, height_px) == (4000, 2400)


def test_stationary_scene_keeps_4096x3000_cameras():
    rec = cc.select_camera_system(make_req())
    assert rec.required_width_px == 4000
    assert rec.required_height_px == 2400
    options = cc.select_camera_options((4000, 2400), "Rolling", 10.0)
    resolutions = {tuple(item["camera"]["resolution"]) for item in options}
    assert (4096, 3000) in resolutions
    assert rec.variants, "ожидались комплекты под 4000x2400"
    assert any(v.resolution[0] >= 4000 and v.resolution[1] >= 2400 for v in rec.variants)


def test_portrait_fov_uses_actual_height():
    rec = cc.select_camera_system(
        make_req(fov_width_mm=200, fov_height_mm=400, defect_size_mm=0.5)
    )
    assert (rec.required_width_px, rec.required_height_px) == (1600, 3200)
    assert rec.variants, "портрет 1600x3200 должен находить камеры"
    assert any(v.rotated for v in rec.variants), "для портрета нужен поворот сенсора"
    for variant in rec.variants:
        width, height = variant.resolution
        if variant.rotated:
            assert height >= 1600 and width >= 3200
        else:
            assert width >= 1600 and height >= 3200


def test_color_defect_selects_only_color_cameras():
    rec = cc.select_camera_system(
        make_req(defect_type=cc.DefectType.COLOR, contrast=cc.Contrast.COLOR)
    )
    assert rec.variants, "для цвета должны найтись цветные камеры"
    assert all(v.spectrum == "Color" for v in rec.variants)


def test_m12_without_lens_returns_no_kits():
    rec = cc.select_camera_system(make_req(preferred_mount=cc.LensMount.M12))
    assert rec.variants == []
    text = cc.format_recommendation_text(rec, make_req(preferred_mount=cc.LensMount.M12))
    assert "объектив" in text.lower() or "M12" in text
    assert "Не найдено" not in "".join(v.lens_model for v in rec.variants)


def test_low_budget_filters_kits():
    rec = cc.select_camera_system(make_req(budget=cc.BudgetLevel.LOW))
    assert rec.variants, "в низком бюджете должны остаться дешёвые комплекты"
    assert all(v.total_price_usd <= 3000 for v in rec.variants)
    assert all(v.budget_ok for v in rec.variants)


def test_report_shows_kit_fields():
    req = make_req()
    rec = cc.select_camera_system(req)
    text = cc.format_recommendation_text(rec, req)
    assert rec.variants
    first = rec.variants[0]
    assert "Объектив:" in text
    assert "DOF" in text
    assert "Свет:" in text
    assert "Камер для зоны:" in text
    assert first.lens_model.split(" (")[0] in text
    assert "4000×2400" in text
    assert "запас" in text


def test_area_coverage_is_printed():
    req = make_req(total_area_width_m=3.0, total_area_height_m=2.0, overlap_pct=25)
    rec = cc.select_camera_system(req)
    text = cc.format_recommendation_text(rec, req)
    assert rec.num_cameras_actual > 1
    assert f"Камер для зоны: {rec.num_cameras_actual}" in text
    assert rec.num_cameras_notes
    assert rec.num_cameras_notes in text


def test_catalogs_loaded_from_json():
    assert (ROOT / "data" / "cameras.json").is_file()
    assert len(cc.CAMERA_DATABASE) >= 150
    assert len(cc.LENS_DATABASE) >= 40
    assert len(cc.LIGHTING_DATABASE) >= 20
    huaray = [c for c in cc.CAMERA_DATABASE if c["vendor"] == "Huaray"]
    assert huaray
    assert all(not c["model"].startswith("MV-") for c in huaray)
    assert any(c["model"] == "A7500MG20E" for c in huaray)
    basler = {c["model"]: c for c in cc.CAMERA_DATABASE if c["vendor"] == "Basler China"}
    assert basler["a2A1920-51gmPRO-CN"]["resolution"] == (1920, 1200)
    assert basler["a2A1920-51gmPRO-CN"]["sensor_format"] == '1/2.3"'
    assert basler["acA1920-40gm-CN"]["max_fps"] == 42
    assert '1/2.3"' in cc.SENSOR_WIDTH_MM


def test_sensor_size_uses_pixel_and_resolution():
    camera = {
        "resolution": (2848, 2848),
        "pixel_size_um": 2.74,
        "sensor_format": '2/3"',
        "type": "area",
    }
    width_mm, height_mm = cc.sensor_size_mm(camera)
    assert abs(width_mm - 7.80352) < 1e-6
    assert abs(height_mm - width_mm) < 1e-9


def test_rotation_choice_for_portrait():
    assert cc.choose_sensor_rotation(4096, 3000, 1600, 3200) is True
    assert cc.choose_sensor_rotation(4096, 3000, 4000, 2400) is False
    assert cc.choose_sensor_rotation(1920, 1200, 1600, 3200) is None


def test_moving_line_uses_strobe():
    req = make_req(is_moving=True, line_speed_mm_s=1000)
    rec = cc.select_camera_system(req)
    text = cc.format_recommendation_text(rec, req)
    assert rec.lighting_mode_used == "strobe"
    assert rec.strobe_pulse_us > 0
    assert "Строб:" in text
    assert rec.variants
    assert all("Не найдено" not in v.lighting_model for v in rec.variants)
    lighting_type, _ = cc.select_lighting_type(req)
    assert lighting_type == "Кольцевое белое"
    assert rec.strobe_peak_required_w > 0
    assert rec.strobe_peak_available_w > 0
    assert "пик" in text
    if rec.strobe_peak_available_w + 1e-6 < rec.strobe_peak_required_w:
        assert any("Пик строба" in warning for warning in rec.warnings)
    else:
        assert rec.strobe_peak_available_w >= rec.strobe_peak_required_w


def test_tiny_defect_splits_fov():
    req = make_req(defect_size_mm=0.05)
    rec = cc.select_camera_system(req)
    assert rec.required_width_px > 5472
    assert rec.fov_split_w > 1 or rec.fov_split_h > 1
    assert rec.variants, "после дробления FOV должны найтись камеры"
    assert rec.num_cameras_actual >= rec.fov_split_w * rec.fov_split_h


def test_line_scan_selects_line_cameras():
    req = make_req(
        scan_mode="line",
        is_moving=True,
        line_speed_mm_s=500,
        preferred_mount=cc.LensMount.M42,
        fov_width_mm=300,
        fov_height_mm=300,
    )
    rec = cc.select_camera_system(req)
    assert rec.variants, "линейный режим должен находить line-камеры"
    assert all(v.camera_type == "line" for v in rec.variants)
    assert rec.fps_required > 1000
    assert rec.max_exposure_time_ms < 0.5
    assert rec.lighting_mode_used == "strobe"
    assert rec.strobe_pulse_us > 0
    assert all(v.lighting_type == "Линейный свет" for v in rec.variants)
    assert all("Не найдено" not in v.lighting_model for v in rec.variants)
    assert all("LNSP-" in v.lighting_model for v in rec.variants)
    assert all("строб" in v.lighting_model for v in rec.variants)
    assert all(v.actual_fov_width_mm <= req.fov_width_mm * 1.25 for v in rec.variants)
    assert any(light.get("lighting_type") == "Линейный свет" for light in cc.LIGHTING_DATABASE)


def test_m12_warns_about_missing_lenses():
    req = make_req(preferred_mount=cc.LensMount.M12)
    rec = cc.select_camera_system(req)
    text = cc.format_recommendation_text(rec, req)
    assert rec.variants == []
    assert "M12" in text
    assert "M12" not in cc.AVAILABLE_LENS_MOUNTS


def test_compare_file_example_exists():
    path = ROOT / "configs.json"
    assert path.is_file()
    payload = __import__("json").loads(path.read_text(encoding="utf-8"))
    assert len(payload) >= 3
    rec = cc.select_camera_system(cc._requirements_from_dict(payload[0]))
    assert rec.required_width_px == 4000


def test_area_light_covers_fov():
    req = make_req(lighting_mode="on")
    rec = cc.select_camera_system(req)
    assert rec.variants
    for variant in rec.variants:
        light = next(
            item for item in cc.LIGHTING_DATABASE
            if item["model"] in variant.lighting_model
            and item.get("lighting_type") != "Контроллер строба"
        )
        assert cc.light_covers_fov(light, req.fov_width_mm, req.fov_height_mm)


def test_moving_strobe_can_use_bar_light():
    req = make_req(is_moving=True, line_speed_mm_s=1000)
    rec = cc.select_camera_system(req)
    assert rec.lighting_mode_used == "strobe"
    assert rec.variants
    assert rec.strobe_peak_available_w >= rec.strobe_peak_required_w
    for variant in rec.variants:
        light = next(
            item for item in cc.LIGHTING_DATABASE
            if item["model"] in variant.lighting_model
            and item.get("lighting_type") != "Контроллер строба"
        )
        assert light.get("strobe")
        assert cc.light_covers_fov(light, req.fov_width_mm, req.fov_height_mm)


def test_tilt_selects_telecentric_when_fov_fits():
    req = make_req(
        fov_width_mm=20,
        fov_height_mm=15,
        defect_size_mm=0.1,
        camera_tilt_deg=15,
        working_distance_mm=110,
    )
    rec = cc.select_camera_system(req)
    assert rec.variants
    assert any("телецентрик" in v.lens_model for v in rec.variants)


def test_telecentric_requires_matching_working_distance():
    req = make_req(
        fov_width_mm=20,
        fov_height_mm=15,
        defect_size_mm=0.1,
        camera_tilt_deg=15,
        working_distance_mm=800,
    )
    rec = cc.select_camera_system(req)
    assert rec.variants
    assert all("телецентрик" not in v.lens_model for v in rec.variants)
    assert any("телецентрический объектив" in warning for warning in rec.warnings)


def test_m72_line_camera_gets_m72_lens():
    req = make_req(
        scan_mode="line",
        is_moving=True,
        line_speed_mm_s=500,
        fov_width_mm=300,
        fov_height_mm=300,
        preferred_mount=cc.LensMount.M42,
    )
    rec = cc.select_camera_system(req)
    m72 = [v for v in rec.variants if "L5082MG170E" in v.camera_model]
    assert m72, "камера M72 должна остаться в линейной выдаче"
    assert all(v.lens_mount == "M72" for v in m72)
    assert all("переходник" not in " ".join(v.warnings) for v in m72)
    assert all(v.actual_fov_width_mm <= req.fov_width_mm * 1.25 for v in m72)


def test_fov_split_uses_overlap():
    req = make_req(defect_size_mm=0.05, overlap_pct=20)
    rec = cc.select_camera_system(req)
    assert rec.fov_split_w > 1 or rec.fov_split_h > 1
    split_w, split_h, tile_w, tile_h, _, _ = cc.plan_fov_split(
        req.fov_width_mm, req.fov_height_mm,
        rec.required_width_px, rec.required_height_px, req.overlap_pct
    )
    if split_w > 1:
        assert tile_w > req.fov_width_mm / split_w
    if split_h > 1:
        assert tile_h > req.fov_height_mm / split_h
    assert rec.variants


def test_min_ip_filters_catalog():
    req = make_req(min_ip_rating=67)
    rec = cc.select_camera_system(req)
    assert rec.variants == []
    assert any("IP67" in warning for warning in rec.warnings)


def test_mirror_large_fov_keeps_diffuse_light():
    req = make_req(
        defect_size_mm=2.0,
        defect_type=cc.DefectType.MISSING,
        reflectivity=cc.Reflectivity.MIRROR,
        lighting_mode="on",
    )
    rec = cc.select_camera_system(req)
    assert rec.fov_split_w == 1 and rec.fov_split_h == 1
    assert rec.variants
    assert all(v.lighting_type == "Коаксиальное или диффузный купол" for v in rec.variants)
    assert all("LBAR-" not in v.lighting_model for v in rec.variants)
    assert all("CXL-600" in v.lighting_model or "DRL-600" in v.lighting_model for v in rec.variants)


def test_half_ms_exposure_uses_strobe():
    req = make_req(
        defect_size_mm=2.0,
        defect_type=cc.DefectType.MISSING,
        reflectivity=cc.Reflectivity.MIRROR,
        lighting_mode="on",
        is_moving=True,
        line_speed_mm_s=1000,
    )
    rec = cc.select_camera_system(req)
    assert rec.max_exposure_time_ms == 0.5
    assert rec.lighting_mode_used == "strobe"
    assert rec.variants
    assert all(v.lighting_type == "Коаксиальное или диффузный купол" for v in rec.variants)
    assert all("LBAR-" not in v.lighting_model for v in rec.variants)
    assert any("стробоскопического светильника" in warning for warning in rec.warnings)


def test_kits_require_lens_fov_coverage():
    req = make_req()
    rec = cc.select_camera_system(req)
    assert rec.variants
    assert all(v.fov_covers_required for v in rec.variants)
    assert all(v.actual_fov_width_mm >= req.fov_width_mm for v in rec.variants)
    assert all(v.actual_fov_height_mm >= req.fov_height_mm for v in rec.variants)


def test_pdf_keeps_cyrillic(tmp_path):
    req = make_req()
    rec = cc.select_camera_system(req)
    pdf_path = tmp_path / "recommendation.pdf"
    cc.export_to_pdf(rec, req, filename=str(pdf_path))
    data = pdf_path.read_bytes()
    assert data.startswith(b"%PDF")
    assert cc._pdf_font_path() is not None
