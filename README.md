# Camera & Lighting Selector

Camera & Lighting Selector — инструмент для проектирования промышленных CV-систем.
Подбирает камеру, объектив и освещение по требованиям заказчика (размер дефекта, FOV, скорость линии, материал, бюджет).
База: промышленные камеры USB3/GigE (Hikrobot, Daheng Imaging, Basler China, Huaray, Wuxi Bopixel), объективы C/CS/M42/M72, телецентрики и источники освещения CCS / Advanced Illumination / Smart Vision Lights.
Каталоги лежат в `data/cameras.json`, `data/lenses.json` и `data/lighting.json`.
Код разнесён по пакету `camera_selector/`: каталоги, расчёт, свет, подбор, отчёт, экспорт, GUI и CLI.
Точка входа по-прежнему `python check_camera.py`.
Расчёт разрешения идёт по фактическим пикселям FOV и дефекта, без подъёма до сетки «стандартных» сенсоров.
Для портретного FOV сенсор можно повернуть на 90°. Высота сенсора считается из размера пикселя и разрешения.
На короткой выдержке калькулятор переключает свет на строб и сверяет пиковую мощность с каталогом. Свет подбирается и по мощности, и по размеру FOV.
Если одной камеры не хватает по пикселям, поле дробится на несколько камер с перекрытием `--overlap-pct`.
Линейный сканер включается флагом `--scan-mode line` и подбирает линейный свет по ширине ленты.
При наклоне больше 5° калькулятор сначала ищет телецентрический объектив. Камеры можно отфильтровать флагом `--min-ip`.
Для контроля цвета подбираются только цветные камеры. Комплект без объектива или дороже бюджета в выдачу не попадает.
Экспорт PDF/CSV, GUI на Gradio, CLI.

# Установка зависимостей
pip install -r requirements.txt

# Тесты
pip install -r requirements-dev.txt
python -m pytest tests -q

# Без аргументов — подробная справка
python check_camera.py

# Простой расчёт
python check_camera.py --defect-size 0.5 --defect-type displacement \
  --material metal --reflectivity semi_matte --contrast dark_on_light \
  --fov-width 500 --fov-height 300 --working-distance 800

# С движением и экспортом
python check_camera.py --defect-size 0.5 --defect-type displacement \
  --material metal --reflectivity semi_matte --contrast dark_on_light \
  --fov-width 500 --fov-height 300 --working-distance 800 \
  --line-speed 1000 --part-spacing 200 --is-moving \
  --budget medium --all

# С наклоном
python check_camera.py --defect-size 0.3 --defect-type scratch \
  --material glass --reflectivity glossy --contrast dark_on_light \
  --fov-width 300 --fov-height 200 --working-distance 600 \
  --tilt 15 --budget high --pdf --plots

# GUI
python check_camera.py --gui

# Линейный сканер
python check_camera.py --scan-mode line --mount M42 --defect-size 0.5 --defect-type displacement \
  --material metal --reflectivity semi_matte --contrast dark_on_light \
  --fov-width 300 --fov-height 300 --working-distance 800 \
  --line-speed 500 --is-moving

# Сравнение
python check_camera.py --compare

# Сравнение из файла
python check_camera.py --compare-file configs.json
