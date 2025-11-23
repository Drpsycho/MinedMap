# MinedMap: Архитектура проекта

## Что это за проект?

**MinedMap** — это генератор интерактивных карт из сохранений Minecraft Java Edition (версии 1.8-1.21.10). Проект написан на Rust и является полным переписыванием предыдущей версии на C++.

### Основные характеристики:
- **Быстрота**: Обрабатывает 3GB сохранение за ~5 минут в однопотоке
- **Память**: <100MB RAM в однопотоке
- **Параллелизм**: Поддержка многопоточности через `-j N`
- **Инкрементальность**: Обновляет только изменённые регионы
- **Форматы**: PNG/WebP для тайлов карты

### Объём кода:
- **~38,600 строк** Rust кода
- Модульная структура с workspace
- 4 внутренних крейта + основной бинарник

---

## Структура workspace

Проект использует **Cargo workspace** — это позволяет разбить код на переиспользуемые библиотеки:

```
MinedMap/
├── Cargo.toml                    # Workspace root
├── src/                          # Основной бинарник
│   ├── main.rs                   # Точка входа
│   ├── core/                     # Pipeline обработки
│   ├── world/                    # Minecraft структуры данных
│   ├── io/                       # Файловые операции
│   └── util.rs                   # Утилиты
├── crates/
│   ├── types/                    # Система координат
│   ├── nbt/                      # NBT парсер
│   ├── resource/                 # Блоки, биомы, цвета
│   └── default-alloc/            # jemalloc аллокатор
└── viewer/                       # Web-интерфейс (JavaScript)
```

### Зачем такая структура?

1. **Переиспользование**: Крейты `types`, `nbt`, `resource` можно использовать отдельно
2. **Изоляция**: Каждый крейт компилируется независимо
3. **Тестирование**: Юнит-тесты на уровне крейтов
4. **Versioning**: Каждый крейт имеет свою версию

---

## Pipeline обработки данных

MinedMap работает как **конвейер из 5 этапов**:

```
┌─────────────────────────────────────────────────────────────┐
│ 1. RegionProcessor                                          │
│    • Читает .mca файлы (регионы Minecraft)                 │
│    • Парсит NBT данные                                      │
│    • Извлекает блоки, биомы, освещение                     │
│    • Сохраняет в ProcessedRegion (bincode+zstd)            │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. TileRenderer                                             │
│    • Загружает ProcessedRegion файлы                        │
│    • Проецирует 3D мир в 2D тайлы (вид сверху)             │
│    • Применяет цвета биомов (трава, вода, листва)          │
│    • Рендерит дневной и ночной слои                        │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. TileMipmapper                                            │
│    • Создаёт пирамиду уровней детализации (LOD)            │
│    • Downsampling: 4 тайла → 1 тайл уровнем выше           │
│    • Генерирует уровни для зума в браузере                 │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 4. EntityCollector                                          │
│    • Извлекает текст с табличек (signs)                    │
│    • Фильтрует по regex/prefix                             │
│    • Создаёт JSON с маркерами для карты                    │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 5. MetadataWriter                                           │
│    • Генерирует JSON метаданные                            │
│    • Описывает доступные слои и зумы                       │
│    • Конфигурация для Leaflet.js viewer                   │
└─────────────────────────────────────────────────────────────┘
```

### Важно:
- Каждый этап **независим** — можно переписать один, не трогая другие
- Данные между этапами передаются через **файлы** (не память)
- Это позволяет делать **инкрементальные обновления**

---

## Координатная система Minecraft

Minecraft имеет **иерархическую систему координат**. Это критически важно для понимания кода.

### Единицы измерения:

```
Region (32×32 чанка)
  ├── Chunk (16×16 блоков по X/Z)
  │   ├── Section (16×16×16 блоков, вертикальный слой)
  │   │   └── Block (1×1×1 вокс ел)
```

### Размеры в битах:

| Единица | Размер | Биты для индекса |
|---------|--------|------------------|
| Block   | 1 блок | 4 бита (0-15)   |
| Chunk   | 16 блоков | 5 бит (0-31 в регионе) |
| Section | 16 блоков по Y | Переменно |
| Region  | 32 чанка | Неограничено |

### Пример конвертации координат:

```rust
// Глобальная координата блока: X = 527
// Разбиваем на: region_x, chunk_x, block_x

// 527 = region_offset + chunk_offset + block_offset
//     = region * 512 + chunk * 16 + block
//     = 1 * 512 + 0 * 16 + 15
//     Region: 1, Chunk: 0, Block: 15
```

Проект использует **const generics** для работы с осями (X, Y, Z) без повторения кода.

---

## Модули проекта

### 1. `crates/types/` — Система типов координат

**Назначение**: Типобезопасные координаты с проверкой границ.

**Ключевые типы**:
- `BlockCoord<AXIS>` — координата блока (0-15)
- `ChunkCoord<AXIS>` — координата чанка (0-31)
- `SectionY` — вертикальный индекс секции
- `LayerBlockArray<T>` — массив 16×16 с индексацией
- `ChunkArray<T>` — массив 32×32 для чанков региона

**Особенности**:
- **Const generics** для осей (X, Y, Z)
- **Макросы** для генерации похожих типов
- **Trait** `Index`/`IndexMut` для удобного доступа

### 2. `crates/nbt/` — NBT парсер

**Назначение**: Читает Named Binary Tag формат Minecraft.

**Что делает**:
- Открывает `.mca` файлы регионов
- Парсит сжатые NBT структуры (zlib/gzip)
- Десериализует в Rust структуры через `serde`

**Детали**:
- Использует `fastnbt` крейт
- Поддерживает разные версии данных Minecraft
- Ленивая загрузка (не парсит весь файл сразу)

### 3. `crates/resource/` — Данные о блоках

**Назначение**: База данных типов блоков, биомов, цветов.

**Содержит**:
- ~1000+ типов блоков Minecraft
- Цвета для каждого блока
- Флаги свойств (прозрачность, окрашивание биомом)
- Данные биомов (цвета травы, воды, листвы)

**Формат данных**:
```rust
pub struct BlockColor {
    flags: BitFlags<BlockFlag>,  // 1 байт для флагов
    color: Color,                // 3 байта RGB
}

pub enum BlockFlag {
    Opaque,    // Непрозрачный
    Grass,     // Окрашивается биомом (трава)
    Foliage,   // Окрашивается биомом (листва)
    Water,     // Окрашивается биомом (вода)
    // ...
}
```

### 4. `src/world/` — Minecraft структуры

**Назначение**: Высокоуровневая работа с данными мира.

**Модули**:
- `chunk.rs` — чанк с версионностью
- `section.rs` — секция с блоками/биомами
- `layer.rs` — экстракция верхнего слоя (что видно сверху)
- `sign.rs` — обработка табличек
- `block_entity.rs` — особые блоки (сундуки, печки)

**Паттерн версионирования**:
```rust
pub enum ChunkInner<'a> {
    V1_18 { /* новый формат */ },
    V1_13 { /* средний формат */ },
    V0    { /* старый формат */ },
    Empty,
}
```

### 5. `src/core/` — Pipeline процессинга

**Основные компоненты**:

| Файл | Этап pipeline |
|------|---------------|
| `region_processor.rs` | 1. NBT → ProcessedRegion |
| `tile_renderer.rs` | 2. ProcessedRegion → PNG/WebP тайлы |
| `tile_mipmapper.rs` | 3. Генерация LOD уровней |
| `entity_collector.rs` | 4. Извлечение табличек |
| `metadata_writer.rs` | 5. JSON метаданные |

**Вспомогательные**:
- `region_group.rs` — загрузка 3×3 регионов для рендера границ
- `common.rs` — общие типы и конфигурация

### 6. `src/io/` — Файловые операции

**Модули**:
- `region.rs` — работа с `.mca` файлами
- `storage.rs` — сериализация ProcessedRegion (bincode+zstd)
- `image.rs` — запись PNG/WebP
- `json.rs` — генерация JSON

**Паттерн кеширования**:
```rust
// ProcessedRegion хранит timestamp исходного .mca файла
// При следующем запуске сравнивается — если не изменился, пропускаем
```

---

## Точка входа: main.rs

Весь код программы начинается здесь:

```rust
fn main() -> Result<()> {
    core::cli()
}
```

**Почему `Result<()>`?**
- В Rust **нет exceptions**
- `Result<T, E>` — стандартный способ обработки ошибок
- `?` оператор пробрасывает ошибки наверх
- `main()` может вернуть `Result` — ошибка выведется в stderr

### CLI обработка (src/core/mod.rs):

```rust
pub fn cli() -> Result<()> {
    // 1. Парсинг аргументов командной строки
    let args = Args::parse();  // Через clap derive макрос

    // 2. Создание конфигурации
    let config = Config::new(&args)?;

    // 3. Настройка логирования
    tracing_subscriber::fmt()
        .with_max_level(if args.verbose { DEBUG } else { INFO })
        .init();

    // 4. Создание thread pool (rayon)
    let mut pool = setup_threads(config.num_threads_initial)?;

    // 5. Создание async runtime (tokio)
    let rt = tokio::runtime::Builder::new_current_thread()
        .build()
        .unwrap();

    // 6. Опционально: file watcher для --watch режима
    let watch = args.watch
        .then(|| create_watcher(&args))
        .transpose()?;

    // 7. Первый запуск pipeline
    pool.install(|| generate(&config, &rt))?;

    // 8. Если --watch, то бесконечный цикл
    if let Some((_watcher, rx)) = watch {
        pool.install(move || {
            loop {
                wait_watcher(&args, &rx)?;
                generate(&config, &rt)?;
            }
        })?
    }

    Ok(())
}
```

### Pipeline функция:

```rust
fn generate(config: &Config, rt: &Runtime) -> Result<()> {
    let regions = RegionProcessor::new(config).run()?;
    TileRenderer::new(config, rt, &regions).run()?;
    let tiles = TileMipmapper::new(config, &regions).run()?;
    EntityCollector::new(config, &regions).run()?;
    MetadataWriter::new(config, &tiles).run()
}
```

**Обрати внимание**:
- Каждый этап возвращает `Result<T>` и использует `?`
- Этапы последовательны (нельзя распараллелить между собой)
- Но внутри каждого этапа используется Rayon для параллелизма

---

## Параллелизм

MinedMap использует **два вида параллелизма**:

### 1. Data Parallelism (Rayon)

```rust
use rayon::prelude::*;

// Обработка регионов параллельно
regions.par_iter()
    .map(|region| process_region(region))
    .collect::<Result<Vec<_>>>()?;
```

**Почему Rayon?**
- Обработка регионов **независима** (embarrassingly parallel)
- Work-stealing thread pool — балансировка нагрузки
- Простой API — `iter()` → `par_iter()`

### 2. Async I/O (Tokio)

```rust
// Загрузка регионов асинхронно
async fn load_region(&self, path: PathBuf) -> Result<RegionRef> {
    tokio::task::spawn_blocking(move || {
        io::storage::read_file::<ProcessedRegion>(&path)
            .map(Arc::new)
    })
    .await?
}
```

**Почему Tokio?**
- **Не для CPU-bound задач** — только для I/O
- Загрузка файлов не блокирует рендеринг
- Используется **single-threaded runtime** (минимальный оверхед)

### Стратегия потоков:

```rust
// Конфигурация из CLI аргументов
pub struct Config {
    pub num_threads_initial: usize,  // Для первого запуска
    pub num_threads: usize,          // Для --watch режима
}

// При первом запуске: больше потоков (вся карта)
// При watch: меньше потоков (только изменённые регионы)
```

---

## Оптимизации производительности

### 1. Инкрементальные обновления

```rust
// ProcessedRegion хранит timestamp исходника
pub struct ProcessedRegion {
    pub mtime: SystemTime,  // Время модификации .mca файла
    // ... данные
}

// При повторном запуске:
if processed_mtime >= source_mtime {
    // Файл не изменился — пропускаем
    return Ok(None);
}
```

### 2. Кеширование с LRU

```rust
use lru::LruCache;

// В TileRenderer:
struct RegionCache {
    cache: LruCache<TileCoords, Arc<ProcessedRegion>>,
}

// Часто используемые регионы остаются в памяти
// Старые вытесняются автоматически
```

### 3. Компрессия промежуточных данных

```rust
// Сериализация с bincode + zstd
pub fn write<W: Write, T: Encode>(writer: &mut W, value: &T) -> Result<()> {
    let data = bincode::encode_to_vec(value, BINCODE_CONFIG)?;
    let compressed = zstd::bulk::compress(&data, 1)?;
    drop(data);  // Освобождаем память до записи

    writer.write_all(&len.to_be_bytes())?;
    writer.write_all(&compressed)?;
    Ok(())
}
```

**Почему не JSON?**
- Bincode: бинарный формат, ~10x меньше JSON
- Zstd: быстрая компрессия с хорошим ratio
- `drop(data)` — явное освобождение памяти (пиковое потребление ↓)

### 4. Jemalloc аллокатор

```rust
// crates/default-alloc/src/lib.rs
#[cfg(feature = "jemalloc")]
#[global_allocator]
static ALLOC: tikv_jemallocator::Jemalloc = tikv_jemallocator::Jemalloc;
```

**Зачем?**
- Системный аллокатор (malloc) плохо работает с фрагментацией
- Jemalloc оптимизирован для многопоточности
- Уменьшает пиковое потребление памяти

---

## Dependency Graph

Основные внешние зависимости:

```
anyhow          → Удобная обработка ошибок
clap            → CLI парсинг с derive макросами
serde/fastnbt   → NBT десериализация
bincode         → Бинарная сериализация
zstd            → Компрессия
rayon           → Data parallelism
tokio           → Async runtime
image           → PNG/WebP encoding
lru             → LRU cache
tracing         → Structured logging
regex           → Фильтрация табличек
phf             → Perfect hash maps (compile-time)
enumflags2      → Битовые флаги
```

### Почему именно эти?

- **anyhow**: `Result<T>` без указания типа ошибки (удобство)
- **clap**: Declarative CLI через derive макросы
- **fastnbt**: Специализированный NBT парсер (быстрее serde_json)
- **rayon**: De-facto стандарт для data parallelism
- **tokio**: Самый популярный async runtime
- **phf**: Compile-time hash maps для статических данных (блоки/биомы)

---

## Что дальше?

Этот документ — общий обзор архитектуры. В следующих частях:

1. **Rust-специфичные паттерны** — ownership, lifetimes, traits, generics
2. **Разбор ключевых модулей** — детальный анализ с примерами кода
3. **Advanced темы** — макросы, unsafe, optimization tricks

Каждая часть будет с примерами из кода проекта.
