# Модули: Обработка данных Minecraft

Разбор модулей `src/world/` и `src/core/` — как MinedMap парсит и обрабатывает данные Minecraft.

---

## Pipeline: От NBT до тайлов

```
.mca файл (NBT)
    ↓
world::Chunk (версионный enum)
    ↓
world::Section (trait объект)
    ↓
world::layer (верхний слой)
    ↓
ProcessedRegion (промежуточный формат)
    ↓
PNG/WebP тайлы
```

---

## Модуль world::section — Секции чанков

Секция — это **16×16×16 блоков**. Чанк состоит из нескольких секций по вертикали.

### Trait для абстракции версий

[src/world/section.rs:44-48](src/world/section.rs#L44-L48)

```rust
pub trait Section: Debug {
    fn block_at(&self, coords: SectionBlockCoords) -> Result<Option<&BlockType>>;
}
```

**Зачем trait?**

Minecraft менял формат хранения блоков:
- **До 1.13**: прямой массив ID блоков (8-bit)
- **С 1.13**: palette + packed data (переменная ширина бит)

Trait позволяет работать с обоими форматами **через один интерфейс**.

---

## SectionV1_13 — Формат с palette (1.13+)

### Структура данных

[src/world/section.rs:50-64](src/world/section.rs#L50-L64)

```rust
#[derive(Debug)]
pub struct SectionV1_13<'a> {
    /// Упакованные индексы блоков
    block_states: Option<&'a [i64]>,
    /// Palette: индекс -> BlockType
    palette: Vec<Option<&'a BlockType>>,
    /// Количество бит на блок
    bits: u8,
    /// Выравнивание блоков по границам i64
    aligned_blocks: bool,
}
```

### Зачем palette?

**Проблема**: В Minecraft 1000+ типов блоков. Хранить full ID для каждого блока = много памяти.

**Решение**: Palette compression.

**Пример секции**:
```
Блоки: [stone, stone, dirt, stone, dirt, dirt, ...]

Без palette (10 бит на блок × 4096 блоков = 5KB):
[001, 001, 003, 001, 003, 003, ...]

С palette (2 бита на блок × 4096 блоков = 1KB):
Palette: [0: stone, 1: dirt]
Data: [0, 0, 1, 0, 1, 1, ...]  // Индексы в palette
```

**Экономия**: В среднем секция использует 2-4 типа блоков → **2-4 бита** вместо 10-12.

### Распаковка данных

[src/world/section.rs:118-145](src/world/section.rs#L118-L145)

```rust
fn palette_index_at(&self, coords: SectionBlockCoords) -> usize {
    let Some(block_states) = self.block_states else {
        return 0;  // Пустая секция
    };

    let bits = self.bits as usize;
    let mask = (1 << bits) - 1;  // Маска для bits бит

    let offset = coords.offset();  // 3D -> 1D индекс

    let shifted = if self.aligned_blocks {
        // Новый формат: блоки выравнены по границам i64
        let blocks_per_word = 64 / bits;
        let (word, shift) = div_rem(offset, blocks_per_word);
        block_states[word] as u64 >> (shift * bits)
    } else {
        // Старый формат: блоки могут пересекать границы i64
        let bit_offset = offset * bits;
        let (word, bit_shift) = div_rem(bit_offset, 64);

        let mut tmp = (block_states[word] as u64) >> bit_shift;
        if bit_shift + bits > 64 {
            // Блок пересекает границу — читаем из двух слов
            tmp |= (block_states[word + 1] as u64) << (64 - bit_shift);
        }
        tmp
    };

    (shifted & mask) as usize
}
```

### Визуализация aligned vs unaligned

**Aligned blocks** (data_version >= 2529):
```
i64 word 0: [блок0][блок1][блок2]...
i64 word 1: [блок5][блок6][блок7]...
            ^
            Блоки не пересекают границы
```

**Unaligned blocks** (старые версии):
```
i64 word 0: [блок0][блок1][бло
i64 word 1: к2][блок3][блок4]...
               ^
               Блок 2 разбит между двумя словами
```

### Реализация trait

[src/world/section.rs:148-156](src/world/section.rs#L148-L156)

```rust
impl Section for SectionV1_13<'_> {
    fn block_at(&self, coords: SectionBlockCoords) -> Result<Option<&BlockType>> {
        let index = self.palette_index_at(coords);
        Ok(*self
            .palette
            .get(index)
            .context("Palette index out of bounds")?)
    }
}
```

**Цепочка**:
1. `palette_index_at()` → индекс в palette
2. `palette.get(index)` → `Option<&Option<&BlockType>>`
3. `*` dereference → `Option<&BlockType>`

---

## SectionV0 — Старый формат (до 1.13)

[src/world/section.rs:158-200](src/world/section.rs#L158-L200)

```rust
#[derive(Debug)]
pub struct SectionV0<'a> {
    /// Прямой массив ID блоков (4096 элементов)
    blocks: &'a [i8],
    /// Дополнительные данные (4 бита на блок = 2048 байт)
    data: &'a [i8],
    /// Реестр типов блоков
    block_types: &'a BlockTypes,
}

impl Section for SectionV0<'_> {
    fn block_at(&self, coords: SectionBlockCoords) -> Result<Option<&BlockType>> {
        let offset = coords.offset();
        let block = self.blocks[offset] as u8;

        // Data хранится по 2 блока в байте (nibbles)
        let (data_offset, data_nibble) = div_rem(offset, 2);
        let data_byte = self.data[data_offset] as u8;
        let data = if data_nibble == 1 {
            data_byte >> 4  // Старшие 4 бита
        } else {
            data_byte & 0xF // Младшие 4 бита
        };

        // Комбинируем ID блока и data в полный ID
        let block_id = (block as u16) | ((data as u16) << 8);
        Ok(self.block_types.get_legacy(block_id))
    }
}
```

### Nibble packing

**Проблема**: Data — 4 бита на блок, но минимальная адресуемая единица = 1 байт.

**Решение**: Упаковка двух nibbles в один байт.

```
Байт 0: [data_block1][data_block0]
         7654        3210  (биты)

Байт 1: [data_block3][data_block2]
```

**Извлечение**:
```rust
let data_byte = 0b1010_0011;  // Пример байта

// Block 0 (чётный индекс) — младшие 4 бита
let data0 = data_byte & 0xF;  // 0b0011 = 3

// Block 1 (нечётный индекс) — старшие 4 бита
let data1 = data_byte >> 4;   // 0b1010 = 10
```

---

## Модуль world::chunk — Чанки с версионностью

### Enum для версий

[src/world/chunk.rs:20-51](src/world/chunk.rs#L20-L51)

```rust
#[derive(Debug)]
pub enum ChunkInner<'a> {
    V1_18 {
        section_map: BTreeMap<SectionY, (SectionV1_13<'a>, BiomesV1_18<'a>, BlockLight<'a>)>,
    },
    V1_13 {
        section_map: BTreeMap<SectionY, (SectionV1_13<'a>, BlockLight<'a>)>,
        biomes: BiomesV0<'a>,
    },
    V0 {
        section_map: BTreeMap<SectionY, (SectionV0<'a>, BlockLight<'a>)>,
        biomes: BiomesV0<'a>,
    },
    Empty,
}

#[derive(Debug)]
pub struct Chunk<'a> {
    inner: ChunkInner<'a>,
    block_entities: &'a Vec<de::BlockEntity>,
    data_version: u32,
}
```

### Почему BTreeMap?

```rust
section_map: BTreeMap<SectionY, (SectionV1_13<'a>, ...)>
```

**Причины**:
1. **Sparse data** — не все секции заполнены (воздух не хранится)
2. **Упорядоченность** — секции по Y координатам
3. **Итерация** — можно обходить снизу вверх

**Альтернатива** (почему НЕ Vec):
```rust
// Если бы использовали Vec:
sections: Vec<Option<Section>>  // Много None для воздуха = waste памяти
```

### Конструктор с pattern matching

[src/world/chunk.rs:66-96](src/world/chunk.rs#L66-L96)

```rust
pub fn new(
    data: &'a de::Chunk,
    block_types: &'a BlockTypes,
    biome_types: &'a BiomeTypes,
) -> Result<(Self, bool)> {
    let data_version = data.data_version.unwrap_or_default();

    let ((inner, has_unknown), block_entities) = match &data.chunk {
        de::ChunkVariant::V1_18 { sections, block_entities } => (
            Self::new_v1_18(data_version, sections, block_types, biome_types)?,
            block_entities,
        ),
        de::ChunkVariant::V0 { level } => (
            Self::new_v0(data_version, level, block_types, biome_types)?,
            &level.tile_entities,
        ),
    };

    Ok((
        Chunk {
            inner,
            block_entities,
            data_version,
        },
        has_unknown,
    ))
}
```

**Exhaustiveness checking**:

Если добавить новую версию `V1_22`, компилятор **заставит** добавить branch в match:
```
error[E0004]: non-exhaustive patterns: `V1_22 { .. }` not covered
```

---

## Модуль world::layer — Экстракция верхнего слоя

Для карты нужен **вид сверху** — только верхние видимые блоки.

### Алгоритм

```rust
// Псевдокод
for x in 0..16 {
    for z in 0..16 {
        // Идём сверху вниз
        for y in (min_y..max_y).rev() {
            let block = section.block_at(x, y, z)?;
            if block.is_opaque() {
                // Нашли верхний непрозрачный блок
                top_layer[x][z] = block;
                depth[x][z] = y;
                break;
            }
        }
    }
}
```

### Типы данных слоя

[src/core/common.rs:89-98](src/core/common.rs#L89-L98)

```rust
#[derive(Debug, Encode, Decode)]
pub struct ProcessedChunk {
    /// Типы блоков верхнего слоя
    pub blocks: Box<layer::BlockArray>,
    /// Биомы в каждой позиции
    pub biomes: Box<layer::BiomeArray>,
    /// Глубина/высота блоков
    pub depths: Box<layer::DepthArray>,
}
```

**Зачем `Box`?**

```rust
pub type BlockArray = LayerBlockArray<Option<NonZeroU16>>;
// LayerBlockArray<T> = [[T; 16]; 16]
// Размер: 16 × 16 × 2 = 512 байт

// Без Box:
struct ProcessedChunk {
    blocks: BlockArray,  // 512 байт на стеке
    biomes: BiomeArray,  // 512 байт на стеке
    depths: DepthArray,  // 512 байт на стеке
}
// Итого: 1.5KB на стеке — слишком много!

// С Box:
struct ProcessedChunk {
    blocks: Box<BlockArray>,  // 8 байт (указатель)
    biomes: Box<BiomeArray>,  // 8 байт
    depths: Box<DepthArray>,  // 8 байт
}
// Итого: 24 байта на стеке, данные в heap
```

### NonZeroU16 оптимизация

```rust
pub type BlockArray = LayerBlockArray<Option<NonZeroU16>>;
```

**Трюк**: `Option<NonZeroU16>` занимает **столько же места**, сколько `u16`.

**Почему?**

Rust использует **niche optimization**:
```rust
// Обычно Option<T> = enum с тегом
enum Option<T> {
    Some(T),  // Тег = 1
    None,     // Тег = 0
}
// Размер = sizeof(T) + 1 байт на тег

// Но для NonZeroU16:
// Значение 0 никогда не используется
// None представляется как 0
// Some(x) представляется как x (x != 0)

// Размер Option<NonZeroU16> = 2 байта (как u16)
```

**Экономия**: 16×16 = 256 элементов × 1 байт = 256 байт на чанк.

---

## Модуль core::common — Промежуточные данные

### ProcessedRegion

[src/core/common.rs:100-109](src/core/common.rs#L100-L109)

```rust
#[derive(Debug, Default, Encode, Decode)]
pub struct ProcessedRegion {
    /// Список биомов в регионе
    pub biome_list: Vec<Biome>,
    /// Обработанные чанки (32×32)
    pub chunks: ChunkArray<Option<Box<ProcessedChunk>>>,
}
```

**Зачем `biome_list`?**

**Проблема**: Каждый чанк хранит биом для каждого блока. Биомов ~50 типов. Хранить полное имя (`"minecraft:plains"`) = много памяти.

**Решение**: Indirection через список.

```rust
// В ProcessedChunk:
pub biomes: Box<layer::BiomeArray>;
// BiomeArray = LayerBlockArray<Option<NonZeroU16>>
// Значения = индексы в ProcessedRegion.biome_list

// В ProcessedRegion:
pub biome_list: Vec<Biome>;  // [0: plains, 1: forest, 2: desert]

// Чтобы получить биом:
let biome_index = chunk.biomes[coords]?.get() - 1;
let biome = &region.biome_list[biome_index];
```

**Экономия**:
- Без: 256 × 50 байт (имя биома) = 12.8 KB на чанк
- С: 256 × 2 байта (индекс) = 512 байт на чанк
- **25x меньше!**

---

## Модуль core::region_processor — Первый этап pipeline

### Структура процессора

[src/core/region_processor.rs:79-111](src/core/region_processor.rs#L79-L111)

```rust
struct SingleRegionProcessor<'a> {
    block_types: &'a resource::BlockTypes,
    biome_types: &'a resource::BiomeTypes,
    coords: TileCoords,

    // Пути файлов
    input_path: PathBuf,      // region/r.0.0.mca
    output_path: PathBuf,     // processed/0_0.bin
    lightmap_path: PathBuf,   // tiles/lightmap/0/0_0.png
    entities_path: PathBuf,   // entities/0/0_0.json

    // Timestamps для инкрементальности
    input_timestamp: SystemTime,
    output_timestamp: Option<SystemTime>,
    lightmap_timestamp: Option<SystemTime>,
    entities_timestamp: Option<SystemTime>,

    // Флаги обновления
    output_needed: bool,
    lightmap_needed: bool,
    entities_needed: bool,

    image_format: image::ImageFormat,
}
```

### Инкрементальные обновления

[src/core/region_processor.rs:128-130](src/core/region_processor.rs#L128-L130)

```rust
let output_needed = Some(input_timestamp) > output_timestamp;
let lightmap_needed = Some(input_timestamp) > lightmap_timestamp;
let entities_needed = Some(input_timestamp) > entities_timestamp;
```

**Логика**:
```
input.mca изменён в 12:00
processed.bin создан в 11:00

Some(12:00) > Some(11:00) = true → нужно обновить
Some(12:00) > None = true → файла нет, нужно создать
```

**Зачем Option?**

`output_timestamp: Option<SystemTime>` может быть `None`, если файл не существует или повреждён.

### Параллельная обработка

```rust
// В RegionProcessor::run()
regions
    .par_iter()  // Rayon parallel iterator
    .map(|&coords| {
        SingleRegionProcessor::new(self, coords)?.process()
    })
    .collect::<Result<EnumMap<_, _>>>()?;
```

**Rayon magic**:
1. `par_iter()` — параллельный итератор
2. Work-stealing thread pool автоматически балансирует нагрузку
3. Каждый регион обрабатывается независимо

---

## Сериализация ProcessedRegion

### Bincode + Zstd

[src/io/storage.rs:21-31](src/io/storage.rs#L21-L31)

```rust
pub fn write<W: Write, T: Encode>(writer: &mut W, value: &T) -> Result<()> {
    let data = bincode::encode_to_vec(value, BINCODE_CONFIG)?;
    let len = u32::try_from(data.len())?;
    let compressed = zstd::bulk::compress(&data, 1)?;
    drop(data);  // Явное освобождение памяти

    writer.write_all(&len.to_be_bytes())?;
    writer.write_all(&compressed)?;
    Ok(())
}
```

**Формат файла**:
```
[4 байта: uncompressed length][N байт: zstd compressed data]
```

**Зачем хранить uncompressed length?**

Для аллокации буфера при чтении:
```rust
let mut len_buf = [0u8; 4];
reader.read_exact(&mut len_buf)?;
let len = usize::try_from(u32::from_be_bytes(len_buf))?;

// Теперь знаем, сколько памяти выделить
let data = zstd::bulk::decompress(&compressed, len)?;
```

### drop(data) оптимизация

```rust
let compressed = zstd::bulk::compress(&data, 1)?;
drop(data);  // Освобождаем память до записи
```

**Без явного drop**:
```
Memory usage:
[    data    ][compressed][    data    ]  ← data живёт до конца scope
  (неcжатый)               (necжатый)

Peak memory = uncompressed + compressed
```

**С явным drop**:
```
Memory usage:
[    data    ][compressed]
  (drop тут)

Peak memory = max(uncompressed, compressed)
```

**Экономия**: ~50% пикового потребления памяти.

---

## Ключевые паттерны

### 1. Trait Objects для версионности

```rust
trait Section {
    fn block_at(&self, coords: SectionBlockCoords) -> Result<Option<&BlockType>>;
}

// Разные реализации для разных версий
impl Section for SectionV1_13 { }
impl Section for SectionV0 { }

// Использование через trait
fn process_section<S: Section>(section: &S) { }
```

### 2. Enum для Sum Types

```rust
enum ChunkInner<'a> {
    V1_18 { /* поля */ },
    V1_13 { /* другие поля */ },
    V0 { /* старые поля */ },
    Empty,
}

// Exhaustive pattern matching
match chunk.inner {
    ChunkInner::V1_18 { .. } => { },
    ChunkInner::V1_13 { .. } => { },
    ChunkInner::V0 { .. } => { },
    ChunkInner::Empty => { },
}
```

### 3. Borrowing вместо копирования

```rust
pub struct SectionV1_13<'a> {
    block_states: Option<&'a [i64]>,  // Borrow, не Vec
    palette: Vec<Option<&'a BlockType>>,  // Vec, но элементы borrowed
}
```

**Зачем?**

NBT данные парсятся **один раз**, потом только читаются. Copying = waste.

### 4. Box для больших данных

```rust
pub struct ProcessedChunk {
    pub blocks: Box<layer::BlockArray>,  // 512 байт в heap
}
```

**Правило**: Если структура >128 байт, используй `Box`.

### 5. Option<NonZero> оптимизация

```rust
pub type BlockArray = LayerBlockArray<Option<NonZeroU16>>;
```

Niche optimization: `Option<NonZeroU16>` = 2 байта вместо 3.

---

## Производительность

### Memory layout

**ProcessedRegion** для одного региона:
```
biome_list: Vec<Biome>                    ≈ 50 × 24 байт = 1.2 KB
chunks: ChunkArray<Option<Box<...>>>      = 32 × 32 × 8 байт = 8 KB (указатели)
ProcessedChunk × 1024 (полный регион):    = 1024 × 1.5 KB = 1.5 MB

Total: ≈ 1.5 MB на регион в памяти
```

**Compressed на диске**:
```
Bincode: ≈ 1 MB (бинарный формат)
Zstd: ≈ 200-400 KB (compression ratio 3-5x)
```

### Cache locality

```rust
// Плохо: каждый chunk = отдельная аллокация
chunks: Vec<Box<ProcessedChunk>>

// Хорошо: массив указателей, но чанки в куче
chunks: ChunkArray<Option<Box<ProcessedChunk>>>
```

ChunkArray хранится **contiguous** → лучше cache hits при итерации.

---

## Следующие части

- **05-modules-rendering.md** — TileRenderer, цвета, биомы
- **06-advanced-topics.md** — Async, Rayon, оптимизации
