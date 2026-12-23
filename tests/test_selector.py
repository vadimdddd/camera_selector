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
    for variant in rec.variants:
        oriented = (variant.resolution[1], variant.resolution[0]) if variant.rotated else variant.resolution
        pixels_w, pixels_h = cc.pixels_on_required_field(
            oriented[0], oriented[1],
            variant.actual_fov_width_mm, variant.actual_fov_height_mm,
            500, 300,
        )
        assert pixels_w >= 4000
        assert pixels_h >= 2400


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
    assert "СРАВНЕНИЕ" in text
    assert "КОМПЛЕКТОВ" in text
    assert "камера полностью подходит под задачу" in text


def test_comparison_table_shows_all_assembled_kits():
    req = make_req()
    rec = cc.select_camera_system(req)
    rows = cc.build_comparison_rows(rec, req)
    text = cc.format_recommendation_text(rec, req)
    area_cameras = [cam for cam in cc.CAMERA_DATABASE if cam.get("type") != "line"]
    assert len(rows) == len(area_cameras)
    assert len(rec.comparison_kits) == len(area_cameras)
    assert len({row["camera_model"] for row in rows}) == len(rows)
    assert any(row["status"] == "камера полностью подходит под задачу" for row in rows)
    assert any(row["status"] == "камера подходит под задачу с ограничениями" for row in rows)
    assert all(row["price"].startswith("$") for row in rows)
    assert all("актуально на 2026-12-21" in row["price"] for row in rows)
    assert all(row["lens"] for row in rows)
    assert "камера полностью подходит под задачу" in text
    table = cc.comparison_table_data(rec, req)
    assert len(table) == len(rows)
    assert table[0][1] == rows[0]["camera_model"]
    assert table[0][10].startswith("$")


def test_comparison_table_keeps_all_fitting_kits():
    req = make_req(fov_width_mm=200, fov_height_mm=150, working_distance_mm=400)
    rec = cc.select_camera_system(req)
    assert len(rec.variants) > 10
    rows = cc.build_comparison_rows(rec, req)
    full = [row for row in rows if row["status"] == "камера полностью подходит под задачу"]
    assert len(full) == len(rec.variants)
    assert len(rows) > len(rec.variants)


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
    assert len(cc.CAMERA_CATALOG) >= 150
    assert len(cc.CAMERA_DATABASE) >= 70
    assert len(cc.CAMERA_DATABASE) < len(cc.CAMERA_CATALOG)
    assert len(cc.LENS_CATALOG) >= 60
    assert len(cc.LENS_DATABASE) >= 50
    assert len(cc.LENS_DATABASE) < len(cc.LENS_CATALOG)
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
    if rec.variants:
        assert rec.num_cameras_actual >= rec.fov_split_w * rec.fov_split_h
        for variant in rec.variants:
            oriented = (variant.resolution[1], variant.resolution[0]) if variant.rotated else variant.resolution
            tile_w = req.fov_width_mm if rec.fov_split_w == 1 else variant.actual_fov_width_mm
            assert oriented[0] >= 1
            assert variant.actual_fov_width_mm >= tile_w * 0.98 or variant.fov_covers_required
    else:
        assert any("пикселей" in warning or "объектив" in warning for warning in rec.warnings)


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
    if rec.strobe_peak_available_w + 1e-6 < rec.strobe_peak_required_w:
        assert any("Пик строба" in warning for warning in rec.warnings)
    else:
        assert rec.strobe_peak_available_w >= rec.strobe_peak_required_w
    for variant in rec.variants:
        light = next(
            item for item in cc.LIGHTING_DATABASE
            if item["model"] in variant.lighting_model
            and item.get("lighting_type") != "Контроллер строба"
        )
        assert light.get("strobe")
        tile_w, tile_h = req.fov_width_mm, req.fov_height_mm
        if rec.fov_split_w > 1 or rec.fov_split_h > 1:
            overlap = req.overlap_pct / 100.0
            if rec.fov_split_w > 1:
                tile_w = req.fov_width_mm / (rec.fov_split_w - (rec.fov_split_w - 1) * overlap)
            if rec.fov_split_h > 1:
                tile_h = req.fov_height_mm / (rec.fov_split_h - (rec.fov_split_h - 1) * overlap)
        assert cc.light_covers_fov(light, tile_w, tile_h)


def test_tilt_selects_telecentric_when_fov_fits():
    req = make_req(
        fov_width_mm=20,
        fov_height_mm=15,
        defect_size_mm=0.1,
        camera_tilt_deg=15,
        working_distance_mm=67,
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
    if rec.variants:
        assert rec.fov_split_w >= split_w or rec.fov_split_h >= split_h
    else:
        assert any("пикселей" in warning or "объектив" in warning for warning in rec.warnings)


def test_min_ip_filters_catalog():
    req = make_req(min_ip_rating=67)
    rec = cc.select_camera_system(req)
    assert rec.variants
    for variant in rec.variants:
        assert variant.housing_model
        assert variant.station_ip_rating == "IP67"
        if variant.camera_model.startswith("Basler China"):
            assert variant.housing_model.startswith("Basler ")
        camera = next(
            item for item in cc.CAMERA_DATABASE
            if f"{item['vendor']} {item['model']}" == variant.camera_model
        )
        assert cc.parse_ip_rating(camera.get("ip_rating")) < 67
        assert "TOURMALINE 2.0/20" not in variant.lens_model
        lens = next(item for item in cc.LENS_DATABASE if item["model"] in variant.lens_model)
        housing = next(
            item for item in cc.HOUSING_DATABASE
            if f"{item['vendor']} {item['model']}" == variant.housing_model
        )
        if lens.get("diameter_mm"):
            assert float(lens["diameter_mm"]) <= float(housing["max_lens_diameter_mm"]) + 1e-6
        assert lens.get("length_mm") and lens.get("diameter_mm")
        if lens.get("length_mm"):
            max_len = housing.get("max_lens_length_with_rings_mm") or housing.get("max_lens_length_mm")
            assert float(lens["length_mm"]) <= float(max_len) + 1e-6


def test_tiny_defect_800mm_explains_missing_long_lens():
    rec = cc.select_camera_system(make_req(defect_size_mm=0.05, working_distance_mm=800))
    if rec.variants:
        for variant in rec.variants:
            oriented = (variant.resolution[1], variant.resolution[0]) if variant.rotated else variant.resolution
            pixels_w, pixels_h = cc.pixels_on_required_field(
                oriented[0], oriented[1],
                variant.actual_fov_width_mm, variant.actual_fov_height_mm,
                500, 300,
            )
            assert pixels_w + 1e-6 >= rec.required_width_px
            assert pixels_h + 1e-6 >= rec.required_height_px
    else:
        assert any("150 мм" in warning for warning in rec.warnings)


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
    assert all("Не найдено" not in v.lighting_model for v in rec.variants)
    assert all("CXL-" in v.lighting_model or "DRL-" in v.lighting_model for v in rec.variants)
    assert all("строб" in v.lighting_model for v in rec.variants)


def test_kits_require_lens_fov_coverage():
    req = make_req()
    rec = cc.select_camera_system(req)
    assert rec.variants
    assert all(v.fov_covers_required for v in rec.variants)
    assert all(v.actual_fov_width_mm >= req.fov_width_mm for v in rec.variants)
    assert all(v.actual_fov_height_mm >= req.fov_height_mm for v in rec.variants)


def test_kits_keep_pixels_on_required_field():
    req = make_req()
    rec = cc.select_camera_system(req)
    assert rec.variants
    for variant in rec.variants:
        oriented = (variant.resolution[1], variant.resolution[0]) if variant.rotated else variant.resolution
        pixels_w, pixels_h = cc.pixels_on_required_field(
            oriented[0], oriented[1],
            variant.actual_fov_width_mm, variant.actual_fov_height_mm,
            req.fov_width_mm, req.fov_height_mm,
        )
        assert pixels_w + 1e-6 >= rec.required_width_px
        assert pixels_h + 1e-6 >= rec.required_height_px
        camera = next(item for item in cc.CAMERA_DATABASE if f"{item['vendor']} {item['model']}" == variant.camera_model)
        lens = next(item for item in cc.LENS_DATABASE if item["model"] in variant.lens_model)
        width_mm, height_mm = cc.sensor_size_mm(camera)
        if variant.rotated:
            width_mm, height_mm = height_mm, width_mm
        assert cc.lens_covers_sensor(lens, width_mm, height_mm)
        assert "виньетирование" not in " ".join(variant.warnings)


def test_min_ip_40_keeps_confirmed_hikrobot_usb():
    req = make_req(min_ip_rating=40)
    rec = cc.select_camera_system(req)
    assert rec.variants
    for variant in rec.variants:
        camera = next(item for item in cc.CAMERA_DATABASE if f"{item['vendor']} {item['model']}" == variant.camera_model)
        station_ip = cc.parse_ip_rating(variant.station_ip_rating or camera.get("ip_rating"))
        assert station_ip >= 40


def test_catalog_sources_and_verified_date():
    assert cc.CATALOG_META["verified_on"] == "2026-12-21"
    assert cc.CATALOG_META.get("sources")
    assert any(cam.get("source") for cam in cc.CAMERA_DATABASE)
    assert any(light.get("strobe") and light.get("lighting_type") == "Кольцевое белое" for light in cc.LIGHTING_DATABASE)
    hik_usb = [
        cam for cam in cc.CAMERA_DATABASE
        if cam["vendor"] == "Hikrobot" and cam["interface"] == "USB3" and cam["model"].startswith("MV-CS")
    ]
    assert hik_usb
    assert all(cam["ip_rating"] == "IP40" for cam in hik_usb)
    hik_gige_cs = [
        cam for cam in cc.CAMERA_DATABASE
        if cam["vendor"] == "Hikrobot" and cam["interface"] == "GigE" and cam["model"].startswith("MV-CS")
    ]
    assert hik_gige_cs
    assert all(cam["ip_rating"] == "IP40" for cam in hik_gige_cs)
    assert all(cam.get("source") for cam in cc.CAMERA_DATABASE)
    assert all(lens.get("source") for lens in cc.LENS_DATABASE)
    assert all(cam.get("vendor") != "Wuxi Bopixel" for cam in cc.CAMERA_DATABASE)
    assert any(cam.get("vendor") == "Wuxi Bopixel" for cam in cc.CAMERA_CATALOG)
    assert any(cam["model"] == "MER2-503-23GM" for cam in cc.CAMERA_DATABASE)
    assert all(cam["model"] != "MER2-503-23U3M" for cam in cc.CAMERA_DATABASE)
    assert any(cam["model"] == "MER2-503-23U3M" for cam in cc.CAMERA_CATALOG)
    assert any(lens["model"] == "Kowa LM100FC24M" for lens in cc.LENS_DATABASE)
    mp2 = next(lens for lens in cc.LENS_DATABASE if lens["model"] == "Computar M0814-MP2")
    assert mp2["length_mm"] == 28.2
    assert mp2["diameter_mm"] == 33.5
    tourmaline = next(lens for lens in cc.LENS_DATABASE if lens["model"] == "Schneider TOURMALINE 2.0/20 C")
    assert tourmaline["diameter_mm"] == 48.0
    assert tourmaline["length_mm"] == 62.9
    ldr2 = next(light for light in cc.LIGHTING_DATABASE if light["model"] == "LDR2-100-W")
    assert ldr2["source"] == "https://www.ccs-grp.com/products/series/1"
    pd3 = next(light for light in cc.LIGHTING_DATABASE if light["model"] == "PD3-5024-4-PI")
    assert pd3["source"] == "https://www.ccs-grp.com/products/model/3311"
    lnsp = next(light for light in cc.LIGHTING_DATABASE if light["model"] == "LNSP-300-W")
    assert lnsp["source"] == "https://www.ccs-grp.com/products/series/220"
    daheng = [cam for cam in cc.CAMERA_DATABASE if cam["vendor"] == "Daheng Imaging"]
    huaray = [cam for cam in cc.CAMERA_DATABASE if cam["vendor"] == "Huaray"]
    assert daheng and huaray
    assert all(cam["ip_rating"] == "IP30" for cam in daheng + huaray)
    mer2 = next(cam for cam in cc.CAMERA_DATABASE if cam["model"] == "MER2-503-23GM")
    assert mer2["source"] == "https://en.daheng-imaging.com/show-104-1904-1.html"
    a5031 = next(cam for cam in cc.CAMERA_DATABASE if cam["model"] == "A5031MG300E")
    assert a5031["source"] == "https://www.irayple.com/en/productDetail/554"
    assert all(lens["model"] != "Computar M0414-MP2" for lens in cc.LENS_DATABASE)
    assert any(lens["model"] == "Computar M0414-MP2" for lens in cc.LENS_CATALOG)
    assert all(lens["model"] != "Schneider Xenon-Diamond 8mm" for lens in cc.LENS_DATABASE)
    tc = next(lens for lens in cc.LENS_DATABASE if lens["model"] == "Opto TC23009")
    assert tc["magnification"] == 1.0
    assert tc["working_distance_mm"] == 62.2
    hf = next(lens for lens in cc.LENS_DATABASE if lens["model"] == "Fujinon HF12.5HA-1S")
    assert hf["diameter_mm"] == 29.5
    assert hf["length_mm"] == 29.5
    assert "M12" not in cc.AVAILABLE_LENS_MOUNTS
    assert "M58" not in cc.AVAILABLE_LENS_MOUNTS
    assert cc.HOUSING_DATABASE


def test_cli_help_lists_arguments():
    import subprocess
    result = subprocess.run(
        ["python", "check_camera.py", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0
    assert "Размер дефекта" in result.stdout
    assert "--total-area-width" in result.stdout
    assert "--min-ip" in result.stdout


def test_pdf_keeps_cyrillic(tmp_path):
    req = make_req()
    rec = cc.select_camera_system(req)
    pdf_path = tmp_path / "recommendation.pdf"
    cc.export_to_pdf(rec, req, filename=str(pdf_path))
    data = pdf_path.read_bytes()
    assert data.startswith(b"%PDF")
    assert cc._pdf_font_path() is not None
