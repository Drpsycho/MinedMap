# План извлечения текстур и блоков из модов

## Цель

Создать инструмент для автоматического извлечения информации о блоках из JAR файлов модов и генерации конфигурации для MinedMap.

---

## Что нужно получить

Для каждого мода:
1. **Список блоков** с их ID (например, `techmod:copper_ore`)
2. **Текстуры блоков** в формате PNG
3. **Средний цвет** каждой текстуры
4. **Конфигурация** в формате, аналогичном `blocks.json`

---

## Структура мода (JAR файл)

```
mod.jar
├── META-INF/
│   ├── mods.toml           # Forge/NeoForge метаданные
│   └── MANIFEST.MF
├── fabric.mod.json         # Fabric метаданные
├── assets/
│   └── modid/              # ID мода
│       ├── blockstates/    # Связь блок → модель
│       │   ├── copper_ore.json
│       │   └── machine.json
│       ├── models/
│       │   └── block/      # Модели блоков
│       │       ├── copper_ore.json
│       │       └── machine.json
│       └── textures/
│           └── block/      # Текстуры
│               ├── copper_ore.png
│               └── machine.png
└── data/
    └── modid/
        └── loot_tables/    # Нас не интересует
```

---

## Решение: Python скрипт `extract_mods.py`

### Функциональность

1. **Сканирование JAR файлов**
   - Принимает путь к директории с модами или список JAR файлов
   - Читает метаданные для определения mod_id

2. **Извлечение ресурсов**
   - Находит все файлы в `assets/modid/blockstates/*.json`
   - Для каждого blockstate извлекает модель
   - Из модели получает текстуры
   - Копирует текстуры в выходную директорию

3. **Генерация blocks.json для мода**
   - Создает структуру аналогичную ванильному `blocks.json`
   - Вычисляет средний цвет для каждой текстуры
   - Определяет флаги (opaque, transparent)

4. **Объединение конфигураций**
   - Мерджит все моды в единый `mod_blocks.json`
   - Использует namespace (`modid:blockname`)

### Использование

```bash
# Извлечь из одного мода
./extract_mods.py --mod techmod.jar --output ./mod_resources/

# Извлечь из директории с модами
./extract_mods.py --mods-dir ../mods/ --output ./mod_resources/

# Генерация итогового конфига
./extract_mods.py --mods-dir ../mods/ --output ./mod_resources/ --merge
```

### Выходные файлы

```
mod_resources/
├── blocks.json              # Объединенный список всех блоков модов
├── colors.json              # Вычисленные цвета (для generate.py)
├── textures/
│   ├── techmod/
│   │   └── block/
│   │       ├── copper_ore.png
│   │       └── machine.png
│   └── magicmod/
│       └── block/
│           └── crystal.png
└── mods/
    ├── techmod.json        # Блоки конкретного мода
    └── magicmod.json
```

---

## Алгоритм извлечения

### Шаг 1: Определение mod_id

```python
import zipfile
import json

def get_mod_id(jar_path):
    with zipfile.ZipFile(jar_path, 'r') as z:
        # Попробовать Fabric
        if 'fabric.mod.json' in z.namelist():
            data = json.loads(z.read('fabric.mod.json'))
            return data['id']

        # Попробовать Forge
        if 'META-INF/mods.toml' in z.namelist():
            import tomllib  # Python 3.11+
            data = tomllib.loads(z.read('META-INF/mods.toml').decode())
            return data['mods'][0]['modId']

    # Fallback: имя файла
    return os.path.basename(jar_path).replace('.jar', '')
```

### Шаг 2: Извлечение blockstates

```python
def extract_blockstates(jar_path, mod_id):
    blocks = {}

    with zipfile.ZipFile(jar_path, 'r') as z:
        blockstate_prefix = f'assets/{mod_id}/blockstates/'

        for file_path in z.namelist():
            if file_path.startswith(blockstate_prefix) and file_path.endswith('.json'):
                block_name = os.path.basename(file_path).replace('.json', '')
                block_id = f"{mod_id}:{block_name}"

                # Читаем blockstate
                blockstate = json.loads(z.read(file_path))

                # Извлекаем модель
                model_path = get_model_from_blockstate(blockstate)

                # Получаем текстуру из модели
                texture = extract_texture_from_model(z, mod_id, model_path)

                blocks[block_id] = {
                    'texture': texture,
                    'blockstate_file': file_path
                }

    return blocks
```

### Шаг 3: Парсинг моделей

```python
def get_model_from_blockstate(blockstate):
    """
    Blockstate может быть:
    {
      "variants": {
        "": { "model": "techmod:block/copper_ore" }
      }
    }

    или

    {
      "variants": {
        "facing=north": { "model": "..." },
        "facing=south": { "model": "..." }
      }
    }
    """

    if 'variants' in blockstate:
        # Берем первый вариант
        variants = blockstate['variants']
        first_key = next(iter(variants))
        variant = variants[first_key]

        if isinstance(variant, list):
            variant = variant[0]

        return variant.get('model')

    elif 'multipart' in blockstate:
        # Multipart блоки - берем первую часть
        return blockstate['multipart'][0]['apply']['model']

    return None
```

### Шаг 4: Извлечение текстур из модели

```python
def extract_texture_from_model(jar, mod_id, model_path):
    """
    Модель: "techmod:block/copper_ore"
    -> читаем assets/techmod/models/block/copper_ore.json

    Формат модели:
    {
      "parent": "block/cube_all",
      "textures": {
        "all": "techmod:block/copper_ore"
      }
    }
    """

    if not model_path:
        return None

    # Убрать namespace
    if ':' in model_path:
        namespace, path = model_path.split(':', 1)
    else:
        namespace = 'minecraft'
        path = model_path

    # Построить путь к файлу модели
    model_file = f'assets/{namespace}/models/{path}.json'

    if model_file not in jar.namelist():
        return None

    model = json.loads(jar.read(model_file))

    # Рекурсивно загрузить parent модели если есть
    textures = {}
    if 'parent' in model:
        parent_textures = extract_texture_from_model(jar, mod_id, model['parent'])
        if parent_textures:
            textures.update(parent_textures)

    # Обновить текстурами из текущей модели
    if 'textures' in model:
        textures.update(model['textures'])

    # Определить главную текстуру для вида сверху
    # Приоритет: top -> up -> all -> north -> первая доступная
    for key in ['top', 'up', 'all', 'north', 'side']:
        if key in textures:
            texture_path = textures[key]
            # Убрать namespace из пути текстуры
            if ':' in texture_path:
                return texture_path.split(':', 1)[1]
            return texture_path

    # Вернуть первую текстуру
    if textures:
        first = next(iter(textures.values()))
        if ':' in first:
            return first.split(':', 1)[1]
        return first

    return None
```

### Шаг 5: Извлечение PNG и расчет цвета

```python
def extract_and_calculate_color(jar_path, mod_id, texture_path, output_dir):
    """
    texture_path: "block/copper_ore"
    -> извлекаем assets/modid/textures/block/copper_ore.png
    -> вычисляем средний цвет
    """

    with zipfile.ZipFile(jar_path, 'r') as z:
        png_path = f'assets/{mod_id}/textures/{texture_path}.png'

        if png_path not in z.namelist():
            return None

        # Извлечь PNG
        png_data = z.read(png_path)

        # Сохранить в output
        out_path = os.path.join(output_dir, 'textures', mod_id, f'{texture_path}.png')
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, 'wb') as f:
            f.write(png_data)

        # Вычислить средний цвет (используем логику из extract.py)
        from PIL import Image
        import io

        im = Image.open(io.BytesIO(png_data))
        data = im.convert('RGBA').getdata()

        a_sum = sum([a for (r, g, b, a) in data])
        if a_sum == 0:
            return None

        r = sum([r * a for (r, g, b, a) in data]) / a_sum
        g = sum([g * a for (r, g, b, a) in data]) / a_sum
        b = sum([b * a for (r, g, b, a) in data]) / a_sum

        return {'r': r, 'g': g, 'b': b}
```

### Шаг 6: Генерация blocks.json

```python
def generate_blocks_json(blocks_with_colors, output_path):
    """
    Формат аналогичен ванильному blocks.json:
    {
      "techmod:copper_ore": {
        "texture": "techmod/block/copper_ore"
      },
      "techmod:machine": {}
    }
    """

    result = {}

    for block_id, info in blocks_with_colors.items():
        texture = info.get('texture')

        if texture:
            # Добавить mod_id к пути текстуры
            mod_id = block_id.split(':')[0]
            result[block_id] = {
                'texture': f"{mod_id}/block/{texture}"
            }
        else:
            result[block_id] = {}

    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2)
```

---

## Интеграция с MinedMap

### Изменения в `generate.py`

Текущий `generate.py` работает только с `minecraft:` блоками. Нужно расширить:

```python
# Текущий код
BLOCK_TYPES = [
    BlockType(id='stone', color=..., ...),
    ...
]

# Новый код
def load_blocks(vanilla_colors, mod_colors=None):
    blocks = []

    # Загрузить ванильные блоки
    for name, data in vanilla_colors.items():
        blocks.append(BlockType(
            id=f'minecraft:{name}',
            color=data['color'],
            opaque=data['opaque'],
            ...
        ))

    # Загрузить блоки модов
    if mod_colors:
        for block_id, data in mod_colors.items():
            blocks.append(BlockType(
                id=block_id,  # Уже с namespace
                color=data['color'],
                opaque=data['opaque'],
                ...
            ))

    return blocks
```

### Обновление `resource/generate.py`

```bash
# Новое использование
./generate.py vanilla_colors.json mod_colors.json block_types.rs
```

---

## Пример полного workflow

```bash
# 1. Извлечь текстуры и блоки из модов
cd resource
./extract_mods.py --mods-dir ~/minecraft/mods/ --output ./mod_resources/

# Вывод:
# Found 5 mods:
#   - techreborn (Tech Reborn) - 234 blocks
#   - create (Create) - 512 blocks
#   - biomeoplenty (Biomes O' Plenty) - 156 blocks
#   - botania (Botania) - 189 blocks
#   - thermal (Thermal Expansion) - 278 blocks
#
# Extracted 1369 textures
# Generated mod_resources/blocks.json
# Generated mod_resources/colors.json

# 2. Сгенерировать colors.json с учетом модов
./extract.py blocks.json assets/ vanilla_colors.json
./merge_colors.py vanilla_colors.json mod_resources/colors.json combined_colors.json

# 3. Сгенерировать Rust код
./generate.py combined_colors.json ../crates/resource/src/block_types.rs

# 4. Пересобрать MinedMap
cd ..
cargo build --release

# 5. Использовать
./target/release/minedmap --world ~/minecraft/saves/MyWorld/
```

---

## Обработка edge cases

### 1. Блоки без текстур

Некоторые блоки (воздух, барьеры) не имеют текстур:

```python
if not texture or not color:
    result[block_id] = None  # Аналогично ванильным прозрачным блокам
```

### 2. Анимированные текстуры

`.png.mcmeta` файлы описывают анимацию:

```python
# Проверить наличие .mcmeta
mcmeta_path = png_path + '.mcmeta'
if mcmeta_path in jar.namelist():
    # Загрузить только первый кадр
    # (текстуры анимации вертикально склеены)
    im = im.crop((0, 0, im.width, im.width))
```

### 3. Несколько вариантов blockstate

Для блоков с разными состояниями (направление, включен/выключен):

```python
# Взять первый вариант или наиболее "нейтральный"
# Например, для печи - выключенное состояние
```

### 4. Модели наследующие от родителей

```python
def resolve_texture_recursively(jar, model_path, visited=None):
    if visited is None:
        visited = set()

    if model_path in visited:
        return {}  # Избежать циклов

    visited.add(model_path)

    # ... загрузка и рекурсия по parent
```

---

## Оптимизации

### Кэширование

```python
# Сохранить промежуточные результаты
cache_file = f'mod_resources/.cache/{mod_id}.json'

if os.path.exists(cache_file):
    # Проверить, изменился ли JAR
    jar_mtime = os.path.getmtime(jar_path)
    cache_mtime = os.path.getmtime(cache_file)

    if jar_mtime < cache_mtime:
        # Использовать кэш
        with open(cache_file) as f:
            return json.load(f)
```

### Параллельная обработка

```python
from multiprocessing import Pool

def process_mod(jar_path):
    # ... извлечение
    return blocks

with Pool() as pool:
    results = pool.map(process_mod, jar_files)
```

---

## Альтернатива: Упрощенный подход

Если моды не используют сложные модели, можно просто:

1. **Извлечь все PNG из `assets/*/textures/block/`**
2. **Вычислить цвета для всех текстур**
3. **Вручную создать список нужных блоков**

```bash
# Извлечь все текстуры
unzip -j techmod.jar "assets/*/textures/block/*.png" -d textures/techmod/

# Вычислить цвета
./simple_extract.py textures/ colors.json

# Вручную создать blocks.json с нужными блоками
{
  "techmod:copper_ore": {"texture": "techmod/copper_ore"},
  "techmod:tin_ore": {"texture": "techmod/tin_ore"}
}
```

---

## Структура финального проекта

```
MinedMap/
├── resource/
│   ├── blocks.json              # Ванильные блоки (как сейчас)
│   ├── extract.py               # Существующий скрипт
│   ├── generate.py              # Обновленный для поддержки модов
│   ├── extract_mods.py          # НОВЫЙ: извлечение из JAR
│   ├── merge_colors.py          # НОВЫЙ: объединение vanilla+mods
│   └── mod_resources/           # НОВАЯ директория
│       ├── blocks.json          # Все блоки модов
│       ├── colors.json          # Цвета блоков модов
│       ├── textures/            # Извлеченные текстуры
│       │   ├── techmod/
│       │   └── create/
│       └── mods/                # Конфиги отдельных модов
│           ├── techmod.json
│           └── create.json
└── crates/resource/src/
    └── block_types.rs           # Генерированный с vanilla+mods
```

---

## Минимальный прототип (MVP)

**Цель**: За 1 день создать работающий proof of concept

```bash
# 1. Простой скрипт extract_one_mod.py
# Входные параметры: JAR файл
# Выход: список блоков и текстур в JSON

python extract_one_mod.py techmod.jar > techmod_blocks.json

# 2. Вручную скопировать нужные текстуры
unzip -j techmod.jar "assets/techmod/textures/block/*.png" -d temp/

# 3. Вычислить цвета используя существующий extract.py
# (небольшая модификация для работы с другими путями)

python extract.py techmod_blocks.json temp/ techmod_colors.json

# 4. Вручную добавить в blocks.json
# Открыть blocks.json, добавить записи с "techmod:" prefix

# 5. Пересобрать и протестировать
cargo build --release
./target/release/minedmap --world test_world/
```

---

## Следующие шаги

1. **Выбрать подход**:
   - Полная автоматизация (extract_mods.py) - 3-4 дня
   - Полуавтоматический (извлечение текстур + ручной список) - 1 день
   - Минимальный (ручное извлечение для конкретных модов) - несколько часов

2. **Создать extract_mods.py** (если автоматизация)

3. **Тестировать на одном моде** (например, самый простой из списка)

4. **Расширить generate.py** для поддержки namespace

5. **Обработать все моды из списка**

---

**Вопросы для уточнения:**

1. Сколько модов в списке? Можешь показать список?
2. Предпочитаешь полную автоматизацию или готов часть делать вручную?
3. Какие из модов наиболее важны (приоритет)?
4. Есть ли доступ к JAR файлам модов или нужно их скачивать?

