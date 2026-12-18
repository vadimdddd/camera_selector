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
    assert "объектив" in text.lower()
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
