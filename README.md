# Camera & Lighting Selector

Инструмент для проектирования промышленных CV-систем. По требованиям заказчика подбирает камеру, объектив и освещение: размер дефекта, FOV, скорость линии, материал, бюджет.

Репозиторий: [github.com/vadimdddd/camera_selector](https://github.com/vadimdddd/camera_selector)

Каталог сверен **2026-12-21**. Цены указаны в **USD** и актуальны на **2026-12-21**.

## Возможности

- Area- и line-scan камеры USB3 / GigE: Hikrobot, Daheng Imaging, Basler China, Huaray. Неподтверждённый Bopixel в основной подбор не входит
- Разрешение считается по фактическим пикселям FOV и дефекта
- Поворот сенсора на 90° для портретного поля
- Объективы C / CS / M42 / M72 и телецентрики; комплект без покрытия FOV в выдачу не попадает
- В каталоге есть длинные C-объективы 100 мм, включая Kowa LM100FC24M для 1.1"
- M12 и M58 в выборе нет: в каталоге нет камер и объективов с этими креплениями
- На требуемом поле должно хватать пикселей: слишком широкий FOV объектива отбрасывается
- Объектив должен закрывать сенсор по фактическим миллиметрам, иначе комплект отбрасывается
- Линейный объектив не должен давать поле шире ленты больше чем на 25%
- Телецентрик выбирается только если его рабочая дистанция близка к задаче
- Свет подбирается по мощности и размеру поля; на выдержке 0.5 мс и короче включается строб
- В строб попадают только светильники с флагом `strobe`, включая кольца, купола и коаксиал CCS
- Контроллер CCS PD3 даёт строб без перегруза: пик равен номинальной мощности
- Для зеркал купол или коаксиал не заменяется барным светом
- Дробление FOV с перекрытием, фильтр `--min-ip`, только цветные камеры для контроля цвета
- Для `--min-ip 67` камера комплектуется подтверждённым кожухом Basler или VA Imaging
- Для `--min-ip 67` объектив без известных длины и диаметра не выбирается; если габариты не входят в кожух, комплект отбрасывается
- Неподтверждённые модели Bopixel, часть Hikrobot, модели Daheng вне текущих официальных списков и неподтверждённые объективы в основной подбор не входят. У подтверждённых камер в каталоге стоит ссылка на страницу модели или серии
- CLI, GUI на Gradio, экспорт PDF / CSV / графиков, сравнение сцен из `configs.json` или своего JSON
- В отчёте таблица всех собранных комплектов с ценой и столбцом соответствия: полностью подходит или подходит с ограничениями

## Структура

```text
check_camera.py              точка входа
camera_selector/
  catalogs.py                загрузка JSON-каталогов
  models.py                  требования, варианты, перечисления
  calc.py                    разрешение, FOV, DOF, свет, трафик
  lighting.py                решение, нужен ли дополнительный свет
  selection.py               подбор камеры, объектива, света и комплекта
  report.py                  текстовый отчёт, графики, сравнение
  export.py                  PDF и CSV
  gui.py                     Gradio
  cli.py                     argparse
data/
  cameras.json               171 камера, из них 77 в основном подборе
  lenses.json                64 объектива, из них 52 в основном подборе
  lighting.json              37 источников света
  housings.json              кожухи IP67
  catalog_meta.json          дата сверки, источники и политика IP
  fonts/DejaVuSans.ttf       шрифт для PDF с кириллицей
configs.json                 пример сцен для --compare-file
tests/test_selector.py       эталонные сцены
```

## Установка

```bash
pip install -r requirements.txt
```

Для тестов:

```bash
pip install -r requirements-dev.txt
```

## Тесты

```bash
python -m pytest tests -q
```

CI гоняет те же тесты на Python 3.12.

## Запуск

Без аргументов скрипт печатает краткую подсказку. Полная справка:

```bash
python check_camera.py --help
```

### Простой расчёт

```bash
python check_camera.py --defect-size 0.5 --defect-type displacement --material metal --reflectivity semi_matte --contrast dark_on_light --fov-width 500 --fov-height 300 --working-distance 800
```

### Движение и полный экспорт

```bash
python check_camera.py --defect-size 0.5 --defect-type displacement --material metal --reflectivity semi_matte --contrast dark_on_light --fov-width 500 --fov-height 300 --working-distance 800 --line-speed 1000 --part-spacing 200 --is-moving --budget medium --all
```

`--all` сохраняет PDF, CSV и графики:

```text
camera_recommendation.pdf
camera_recommendation.csv
recommendation_plots.png
```

### Наклон камеры

При `--tilt` больше 5° калькулятор сначала ищет телецентрический объектив.

```bash
python check_camera.py --defect-size 0.3 --defect-type scratch --material glass --reflectivity glossy --contrast dark_on_light --fov-width 300 --fov-height 200 --working-distance 600 --tilt 15 --budget high --pdf --plots
```

### Зеркальная поверхность

```bash
python check_camera.py --defect-size 2.0 --defect-type missing --material metal --reflectivity mirror --contrast dark_on_light --fov-width 500 --fov-height 300 --working-distance 800 --lighting on
```

### Линейный сканер

```bash
python check_camera.py --scan-mode line --mount M42 --defect-size 0.5 --defect-type displacement --material metal --reflectivity semi_matte --contrast dark_on_light --fov-width 300 --fov-height 300 --working-distance 800 --line-speed 500 --is-moving
```

### Зона покрытия

```bash
python check_camera.py --defect-size 0.5 --defect-type displacement --material metal --reflectivity semi_matte --contrast dark_on_light --fov-width 500 --fov-height 300 --working-distance 800 --total-area-width 3 --total-area-height 2 --overlap-pct 25
```

### GUI

```bash
python check_camera.py --gui
```

В GUI доступны те же поля, что и в CLI: зона покрытия, перекрытие, `--min-ip`, экспорт PDF/CSV/графиков и сравнение `configs.json` или своего JSON. По умолчанию сцена стационарная, как в CLI.

### Сравнение сцен

Встроенные пресеты:

```bash
python check_camera.py --compare
```

Сцены из файла:

```bash
python check_camera.py --compare-file configs.json
```

JSON-строка:

```bash
python check_camera.py --compare-json "[{\"name\":\"Статика\",\"is_moving\":false}]"
```

## Python API

```python
from camera_selector.models import (
    Contrast,
    CustomerRequirements,
    DefectType,
    Material,
    Reflectivity,
)
from camera_selector.report import format_recommendation_text
from camera_selector.selection import select_camera_system

req = CustomerRequirements(
    defect_size_mm=0.5,
    defect_type=DefectType.DISPLACEMENT,
    material=Material.METAL,
    reflectivity=Reflectivity.SEMI_MATTE,
    contrast=Contrast.DARK_ON_LIGHT,
    fov_width_mm=500,
    fov_height_mm=300,
    working_distance_mm=800,
    line_speed_mm_s=0,
    part_spacing_mm=200,
    images_per_part=1,
    is_moving=False,
)

rec = select_camera_system(req)
print(format_recommendation_text(rec, req))
```

## Основные аргументы CLI

| Аргумент | Назначение | По умолчанию |
| --- | --- | --- |
| `--defect-size` | Размер дефекта, мм | `0.5` |
| `--defect-type` | `scratch`, `chip`, `displacement`, `missing`, `color`, `crack` | `displacement` |
| `--material` | `metal`, `plastic`, `glass`, `fabric`, `ceramic` | `metal` |
| `--reflectivity` | `matte`, `semi_matte`, `glossy`, `mirror` | `semi_matte` |
| `--contrast` | `dark_on_light`, `light_on_dark`, `color` | `dark_on_light` |
| `--fov-width` / `--fov-height` | Поле зрения, мм | `500` / `300` |
| `--working-distance` | Рабочая дистанция, мм | `800` |
| `--line-speed` | Скорость линии, мм/с | `0` |
| `--is-moving` | Объект движется | выкл. |
| `--scan-mode` | `area` или `line` | `area` |
| `--mount` | `C`, `CS`, `M42`, `M72` | `C` |
| `--budget` | `low`, `medium`, `high` | `medium` |
| `--lighting` | `auto`, `on`, `off` | `auto` |
| `--min-ip` | Минимальный IP камеры, `0` — без фильтра | `0` |
| `--tilt` | Наклон камеры, ° | `0` |
| `--overlap-pct` | Перекрытие кадров, % | `20` |
| `--pdf` / `--csv` / `--plots` / `--all` | Экспорт | выкл. |
| `--gui` | Веб-интерфейс | выкл. |

Бюджет станции: `low` = $3000, `medium` = $10000, `high` = $100000. На свет отводится 20% бюджета.

## Как принимается решение

1. Считаются требуемые пиксели: `FOV / дефект × мин. пикселей на дефект`.
2. Если одной area-камеры не хватает, поле дробится с перекрытием `--overlap-pct`.
3. Для движения и line-scan нужен Global Shutter. На выдержке 0.5 мс и короче свет переключается на строб, и только на светильники с флагом `strobe`.
4. Объектив обязан закрыть сенсор и требуемый FOV. На требуемом поле должно остаться нужное число пикселей. Линейный комплект с полем шире ленты больше чем на 25% отбрасывается. Телецентрик с рабочей дистанцией дальше 20 мм от задачи не выбирается.
5. Для цвета остаются только цветные камеры. Комплект дороже бюджета станции тоже отбрасывается.
6. Варианты группируются по запасу: до ×1.10, ×1.11–1.20 и выше ×1.20.
7. Для сравнения собираются все комплекты выбранного типа камеры. В таблице есть цена и столбец соответствия: «камера полностью подходит под задачу» или «камера подходит под задачу с ограничениями».

## Каталоги

```json
{
  "verified_on": "2026-12-21",
  "note": "Цены каталога указаны в USD. IP обновлён только там, где рейтинг есть в даташите. Неподтверждённые модели BOP-*, часть Hikrobot, модели Daheng и неподтверждённые объективы в основной подбор не входят. У Daheng и Huaray официальный IP не опубликован, оставлено консервативное IP30. Телецентрики Opto TC23009/16/24 сверены с официальными страницами."
}
```

Файлы каталога:

```text
data/cameras.json
data/lenses.json
data/lighting.json
data/housings.json
data/catalog_meta.json
```

Пример сцены для сравнения:

```json
{
  "name": "Линия",
  "defect_size_mm": 0.5,
  "defect_type": "displacement",
  "fov_width_mm": 500,
  "fov_height_mm": 300,
  "working_distance_mm": 800,
  "is_moving": true,
  "line_speed_mm_s": 1000,
  "budget": "medium"
}
```

## Ограничения

- Только USB3 Vision и GigE Vision. CoaXPress, 10GigE и Camera Link не поддерживаются.
- IP взят из даташитов только для подтверждённых моделей: Basler IP30, Hikrobot CA/CE IP30, Hikrobot USB CS/CU, GigE CS с даташитом и MV-CL042 IP40. У Hikrobot CH IP40 стоит только там, где даташит однозначен; у MV-CH089 оставлено IP30. У Daheng и Huaray официальный IP не подтверждён, оставлено консервативное IP30.
- `--min-ip 67` собирает станцию с кожухом Basler или VA Imaging. Объектив без известных длины и диаметра для IP67 не выбирается; если габариты не входят в кожух, комплект отбрасывается. Линейные камеры M42/M72 кожухом из каталога не закрываются.
- Для дефекта 0.05 мм на 800 мм нужен C-объектив около 150 мм с покрытием 1" и рабочей дистанцией до 800 мм. В каталоге такого объектива нет, поэтому комплект без нужных пикселей на поле не выдаётся.
- Расчёт освещённости оценочный: нужна проверка яркости на образце.
- DOF считается с кружком рассеяния 0.005 мм.
- Перспектива оценивается упрощённо, без полной проективной геометрии.
- Для M12 и M58 в каталоге нет камер и объективов, эти крепления в CLI и GUI не предлагаются.

## Лицензия

MIT. См. файл [LICENSE](LICENSE).
