"""
================================================================================
КАЛЬКУЛЯТОР ПОДБОРА КАМЕРЫ, ОБЪЕКТИВА И ОСВЕЩЕНИЯ
ДЛЯ ПРОМЫШЛЕННОГО КОМПЬЮТЕРНОГО ЗРЕНИЯ
================================================================================

ВОЗМОЖНОСТИ
--------------------------------------------------------------------------------
  - Подбор камеры по разрешению, затвору, FPS, интерфейсу, бюджету
    (только USB3 Vision и GigE Vision — CoaXPress, 10GigE и прочее исключены)
  - Ограничение по брендам: только проверенные промышленные производители
    (Hikrobot, Daheng Imaging, Basler China, Huaray, Wuxi Bopixel)
  - Автоматическая дедупликация базы камер по (vendor, model)
  - Подбор объектива с проверкой:
      * совместимости крепления (C / CS / M12 / M42 / M58 / F)
      * покрытия сенсора (виньетирование)
      * покрытия FOV по ширине И по высоте
  - Расчёт угла обзора (HFOV, VFOV, DFOV)
  - Проверка фактического FOV на рабочей дистанции против требуемого
  - Расчёт угла наклона камеры (tilt) и компенсации перспективы
  - Расчёт глубины резкости (DOF) через гиперфокальное расстояние
  - Расчёт требуемой освещённости (люкс) и мощности света (Вт)
  - Логика автоопределения необходимости света:
      * "needed"      — свет обязателен
      * "borderline"  — на грани, желателен
      * "not_needed"  — достаточно рабочего света цеха
      * режимы: auto / on / off (--lighting)
  - Подбор конкретной модели света из базы (CCS, Advanced Illumination,
    Smart Vision Lights)
  - Проверка пропускной способности интерфейса (Мбит/с) с запасом 80%
  - Проверка максимальной длины кабеля (USB3 ≈ 4.6 м, GigE ≈ 100 м)
  - Проверка пропорций FOV vs сенсора (landscape/portrait)
  - Расчёт количества камер для покрытия зоны (--total-area-width/height)
    с учётом перекрытия (--overlap-pct)
  - Мультивариантный вывод: все подходящие камеры группируются по запасу
      * 🟢 минимальный запас (до ×1.10) — оптимум по цене
      * 🟡 умеренный запас (×1.11–1.20) — компромисс
      * 🔴 с запасом (> ×1.20) — на вырост
  - Подсказки при отсутствии решений (что уменьшить/увеличить)
  - Сравнение нескольких конфигураций (предустановки / JSON-файл / JSON-строка)
  - Визуализация (FOV, DOF, бюджет, наклон) через matplotlib
  - Экспорт в PDF (со встроенными PNG) и CSV
  - GUI на Gradio
  - CLI через argparse

РЕЖИМЫ РАБОТЫ
--------------------------------------------------------------------------------
  inspection  — инспекция дефектов (по умолчанию)
  tracking    — трекинг движущихся объектов (FPS от скорости и допустимого
                смещения: fps = object_speed / (defect_size × shift_ratio),
                минимум 25 FPS)
  detection   — детекция объектов (крупные объекты, мягкие требования к свету)

АВТООПРЕДЕЛЕНИЕ СВЕТА (--lighting auto | on | off)
--------------------------------------------------------------------------------
  off  — свет принудительно отключён
  on   — свет принудительно включён
  auto — эвристика:
           * tracking/detection + крупный объект + светлый цех → не нужен
           * tracking/detection + тёмный цех                → нужен
           * очень короткая выдержка (< 0.5 мс)              → нужен
           * зеркальная поверхность                          → нужен
           * мелкий дефект (< 0.5 мм)                        → нужен
           * мелкий дефект + короткая выдержка               → нужен
           * тёмный цех (< 100 лк)                           → нужен
           * крупный дефект + длинная выдержка + светлый цех → не нужен
           * промежуточные случаи                            → borderline

ПРОВЕРКА ПРОПУСКНОЙ СПОСОБНОСТИ
--------------------------------------------------------------------------------
  Требуемая полоса (Мбит/с):
      area-камеры:     width × height × fps × bit_depth / 1e6
      линейные:        width × line_rate × bit_depth / 1e6

  Лимиты интерфейсов (с запасом 80%):
      USB3 : 5000 Мбит/с → эффективно ~4000 Мбит/с
      GigE : 1000 Мбит/с → эффективно ~800  Мбит/с

  Камеры, не проходящие по полосе, автоматически исключаются из вариантов.

ГРУППИРОВКА ВАРИАНТОВ
--------------------------------------------------------------------------------
  overall_factor = min(разрешение / требуемое, макс.FPS / требуемый FPS)

  Чем ближе к 1.0, тем плотнее камера «сидит» на требованиях (дешевле).
  Чем больше запас, тем дороже, но устойчивее к росту задачи.

  Группы:
      🟢 ≤ 1.10 — минимальный запас (обычно лучший выбор по цене)
      🟡 1.11–1.20 — умеренный запас
      🔴 > 1.20 — с большим запасом (на будущее)

УСТАНОВКА
--------------------------------------------------------------------------------
  pip install fpdf2 gradio matplotlib numpy

ЗАПУСК
--------------------------------------------------------------------------------
  python check_camera.py                  # краткая подсказка
  python check_camera.py --help           # справка argparse
  python check_camera.py [ОПЦИИ]          # одиночный расчёт
  python check_camera.py --gui            # веб-интерфейс Gradio
  python check_camera.py --pdf --csv --plots
  python check_camera.py --all            # PDF + CSV + графики

ОСНОВНЫЕ АРГУМЕНТЫ CLI
--------------------------------------------------------------------------------
  Объект и дефект:
    --defect-size FLOAT        размер дефекта, мм (по умолчанию 0.5)
    --defect-type {scratch,chip,displacement,missing,color,crack}
    --material {metal,plastic,glass,fabric,ceramic}
    --reflectivity {matte,semi_matte,glossy,mirror}
    --contrast {dark_on_light,light_on_dark,color}

  Геометрия:
    --fov-width FLOAT          ширина FOV, мм (500)
    --fov-height FLOAT         высота FOV, мм (300)
    --working-distance FLOAT   рабочая дистанция, мм (800)
    --tilt FLOAT               угол наклона камеры, ° (0)
    --server-distance FLOAT    расстояние до сервера, м (3.0)
    --mount {C,CS,M12,M42,M58,F}

  Движение:
    --line-speed FLOAT         скорость линии, мм/с (0)
    --part-spacing FLOAT       расстояние между деталями, мм (200)
    --images-per-part INT      кадров на деталь (1)
    --is-moving                флаг: объект движется

  Задача:
    --task-type {inspection,tracking,detection}   (inspection)
    --object-speed FLOAT       скорость объекта для tracking, мм/с (0)
    --shift-ratio FLOAT        допустимое смещение (доля размера) (0.3)

  Требования:
    --min-pixels INT           мин. пикселей на дефект (4)
    --ambient-light {bright,normal,dim,dark}      (normal)
    --budget {low,medium,high}                    (medium)
    --num-cameras INT                             (1)
    --lighting {auto,on,off}                      (auto)

  Зона покрытия (опционально):
    --total-area-width FLOAT   ширина зоны, м (0 — не задано)
    --total-area-height FLOAT  высота зоны, м (0 — не задано)
    --overlap-pct FLOAT        перекрытие кадров, % (20)

  Экспорт:
    --pdf / --csv / --plots / --all

  GUI:
    --gui

ПРИМЕРЫ
--------------------------------------------------------------------------------
  1) Простой расчёт:
     python check_camera.py --defect-size 0.5 --defect-type displacement \\
       --material metal --reflectivity semi_matte --contrast dark_on_light \\
       --fov-width 500 --fov-height 300 --working-distance 800

  2) С движением и полным экспортом:
     python check_camera.py --defect-size 0.5 --defect-type displacement \\
       --material metal --reflectivity semi_matte --contrast dark_on_light \\
       --fov-width 500 --fov-height 300 --working-distance 800 \\
       --line-speed 1000 --part-spacing 200 --is-moving \\
       --budget medium --all

  3) Трекинг объекта:
     python check_camera.py --task-type tracking --object-speed 2000 \\
       --shift-ratio 0.3 --defect-size 5 --fov-width 400 --fov-height 300 \\
       --working-distance 600 --line-speed 2000 --is-moving

  4) С наклоном камеры:
     python check_camera.py --defect-size 0.3 --defect-type scratch \\
       --material glass --reflectivity glossy --contrast dark_on_light \\
       --fov-width 300 --fov-height 200 --working-distance 600 \\
       --tilt 15 --budget high --pdf --plots

  5) Свет принудительно включён:
     python check_camera.py ... --lighting on

  6) Зона покрытия 3×2 м, перекрытие 25%:
     python check_camera.py ... --total-area-width 3 --total-area-height 2 \\
       --overlap-pct 25

  7) GUI:
     python check_camera.py --gui

СТРУКТУРА КОДА
--------------------------------------------------------------------------------
  Раздел 1   Справочники (сенсоры, свет) и каталоги из data/*.json
  Раздел 2   Перечисления (DefectType, Material, Reflectivity, Contrast,
             BudgetLevel, LensMount, TaskType)
  Раздел 3   Структуры данных (CustomerRequirements, CameraVariant,
             CameraRecommendation)
  Раздел 4   Функции расчёта (разрешение, выдержка, FPS, фокус, FOV, DOF,
             освещённость, мощность света, пропускная способность)
  Раздел 4b  Логика автоопределения света (decide_lighting_needed)
  Раздел 5   Выбор оборудования (камеры, объективы, свет, совместимость)
  Раздел 6   Главная функция (select_camera_system)
  Раздел 7   Визуализация (matplotlib)
  Раздел 8   Сравнение конфигураций
  Раздел 9   Форматирование текстового вывода
  Раздел 10  Экспорт PDF
  Раздел 11  Экспорт CSV
  Раздел 12  GUI на Gradio
  Раздел 13  CLI через argparse

ОГРАНИЧЕНИЯ
--------------------------------------------------------------------------------
  - База камер ограничена USB3 и GigE. CoaXPress, 10GigE, Camera Link
    и другие высокоскоростные интерфейсы не поддерживаются.
  - База камер ограничена проверенными промышленными брендами
    (см. ALLOWED_VENDORS). Любительские и полупромышленные бренды
    отфильтрованы.
  - Расчёт освещённости — оценочный, основан на упрощённой модели
    (чувствительность сенсора, диафрагма, выдержка, отражательность,
    фоновая засветка). Реальные условия могут требовать поправок.
  - Расчёт DOF использует кружок рассеяния 0.005 мм по умолчанию.
  - Перспективные искажения оцениваются упрощённо (через tan угла наклона),
    без полной проективной геометрии.
================================================================================
"""

from camera_selector.calc import (
    calculate_required_resolution, choose_sensor_rotation, sensor_size_mm,
)
from camera_selector.catalogs import (
    AVAILABLE_LENS_MOUNTS, CAMERA_DATABASE, LENS_DATABASE, LIGHTING_DATABASE,
    SENSOR_WIDTH_MM,
)
from camera_selector.cli import _requirements_from_dict, main
from camera_selector.export import _pdf_font_path, export_to_pdf
from camera_selector.models import (
    BudgetLevel, Contrast, CustomerRequirements, DefectType, LensMount, Material,
    Reflectivity,
)
from camera_selector.report import format_recommendation_text
from camera_selector.selection import (
    light_covers_fov, plan_fov_split, select_camera_options, select_camera_system,
    select_lighting_type,
)

if __name__ == "__main__":
    main()
