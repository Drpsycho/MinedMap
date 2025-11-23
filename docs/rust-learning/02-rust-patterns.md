# Rust-специфичные паттерны в MinedMap

Этот документ разбирает ключевые особенности Rust, которые используются в проекте. Для каждого паттерна — объяснение, зачем он нужен, и примеры из кода.

---

## 1. Const Generics — Параметризация типов константами

### Что это?

Const generics позволяют параметризовать типы и функции **константными значениями** (не только типами).

### Зачем?

В Minecraft есть 3 оси: X, Y, Z. Без const generics пришлось бы писать одинаковый код 3 раза.

### Пример из проекта:

[crates/types/src/lib.rs:14-22](crates/types/src/lib.rs#L14-L22)
```rust
pub mod axis {
    pub const X: u8 = 0;
    pub const Y: u8 = 1;
    pub const Z: u8 = 2;
}

// Обобщённый тип координаты с осью как const generic
pub struct BlockCoord<const AXIS: u8>(pub u8);

// Type aliases для конкретных осей
pub type BlockX = BlockCoord<{ axis::X }>;
pub type BlockY = BlockCoord<{ axis::Y }>;
pub type BlockZ = BlockCoord<{ axis::Z }>;
```

### Использование:

[src/util.rs:37-45](src/util.rs#L37-L45)
```rust
// Функция работает с ЛЮБОЙ осью
pub fn to_flat_coord<const AXIS: u8>(
    region: i8,
    chunk: ChunkCoord<AXIS>,
    block: BlockCoord<AXIS>,
) -> i32 {
    ((region as i32) << (BLOCK_BITS + CHUNK_BITS))
        | ((chunk.0 as i32) << BLOCK_BITS)
        | (block.0 as i32)
}

// Компилятор сгенерирует отдельный код для каждой оси
let x_coord = to_flat_coord::<{axis::X}>(r, c, b);
let z_coord = to_flat_coord::<{axis::Z}>(r, c, b);
```

### Преимущества:

1. **Zero-cost abstraction** — код компилируется так же, как если бы был написан для каждой оси отдельно
2. **Type safety** — нельзя смешать координаты разных осей
3. **Code reuse** — один код для всех осей

### Аналогия с C++:

В C++ это похоже на `template<int AXIS>`, но в Rust:
- Более строгая типизация
- Лучшие сообщения об ошибках
- Проверка на этапе компиляции без SFINAE

---

## 2. Declarative Macros — Генерация типов

### Что это?

Макросы в Rust — это **метапрограммирование на этапе компиляции**. Они генерируют код до того, как компилятор его увидит.

### Зачем?

Избавление от повторяющегося boilerplate кода.

### Пример из проекта:

[crates/types/src/lib.rs:25-59](crates/types/src/lib.rs#L25-L59)
```rust
macro_rules! coord_type {
    ($t:ident, $max:expr, $doc:expr $(,)?) => {
        #[doc = $doc]
        #[derive(Debug, Clone, Copy, PartialEq, Eq)]
        pub struct $t<const AXIS: u8>(pub u8);

        impl<const AXIS: u8> $t<AXIS> {
            const MAX: usize = $max;

            #[inline]
            pub fn new<T: TryInto<u8>>(value: T) -> Self {
                Self(
                    value
                        .try_into()
                        .ok()
                        .filter(|&v| (v as usize) < Self::MAX)
                        .expect("coordinate should be in the valid range"),
                )
            }

            #[inline]
            pub fn iter() -> impl DoubleEndedIterator<Item = $t<AXIS>>
                + ExactSizeIterator
                + FusedIterator
                + Clone
                + Debug {
                (0..Self::MAX as u8).map($t)
            }
        }
    };
}

// Использование макроса:
coord_type!(BlockCoord, BLOCKS_PER_CHUNK, "A block coordinate...");
coord_type!(ChunkCoord, CHUNKS_PER_REGION, "A chunk coordinate...");
```

### Что генерируется:

Макрос разворачивается в полноценные структуры с методами. Эквивалентно ~40 строкам кода **для каждого типа**.

### Особенности:

1. **Hygiene** — переменные в макросе не конфликтуют с внешним кодом
2. **Pattern matching** — `$t:ident` означает "любой идентификатор"
3. **Repetitions** — `$(,)?` означает "опциональная запятая"

### Отличие от C++:

- C++ макросы — текстовая подстановка (опасно)
- Rust макросы — синтаксическое дерево (безопасно)
- Проверка на этапе компиляции

### Отличие от Python:

- Python metaclass/decorator — runtime overhead
- Rust макросы — compile-time, zero cost

---

## 3. Trait Bounds — Ограничения на обобщённые типы

### Что это?

Traits в Rust — это как интерфейсы, но **более мощные**. Trait bounds ограничивают, какие типы можно использовать в generic функциях.

### Пример из проекта:

[src/io/storage.rs:21-31](src/io/storage.rs#L21-L31)
```rust
// Generic запись с любым типом, который можно сериализовать
pub fn write<W: Write, T: Encode>(writer: &mut W, value: &T) -> Result<()> {
    let data = bincode::encode_to_vec(value, BINCODE_CONFIG)?;
    let len = u32::try_from(data.len())?;
    let compressed = zstd::bulk::compress(&data, 1)?;
    drop(data);  // Явное освобождение памяти

    writer.write_all(&len.to_be_bytes())?;
    writer.write_all(&compressed)?;
    Ok(())
}

// Generic чтение с ограничениями
pub fn read<R, T>(reader: &mut R) -> Result<T>
where
    R: Read,              // Ограничение: R должен реализовывать Read
    T: Decode<()>,        // Ограничение: T должен реализовывать Decode
{
    let mut len_buf = [0u8; 4];
    reader.read_exact(&mut len_buf)?;
    let len = usize::try_from(u32::from_be_bytes(len_buf))?;

    let mut compressed = vec![];
    reader.read_to_end(&mut compressed)?;
    let data = zstd::bulk::decompress(&compressed, len)?;
    drop(compressed);

    Ok(bincode::decode_from_slice(&data, BINCODE_CONFIG)?.0)
}
```

### Использование:

```rust
// Работает с любым типом, реализующим Encode/Decode
write(&mut file, &processed_region)?;
let region: ProcessedRegion = read(&mut file)?;
```

### Преимущества:

1. **Type safety** — нельзя передать тип без нужного trait
2. **Code reuse** — одна функция для всех типов
3. **Monomorphization** — компилятор генерирует специализированный код для каждого типа (как C++ templates)

### Синтаксис `where`:

```rust
// Короткая форма (когда ограничений мало)
fn foo<T: Clone + Debug>(x: T) { }

// where форма (когда ограничений много или они сложные)
fn bar<T>(x: T)
where
    T: Clone + Debug,
    T::Item: PartialEq,  // Associated type constraint
{
}
```

---

## 4. Associated Types — Ассоциированные типы

### Что это?

Trait может иметь **ассоциированные типы** — типы, которые определяются при реализации trait.

### Пример из проекта:

[src/util.rs:5-13](src/util.rs#L5-L13)
```rust
pub trait ShiftMask: Sized {
    type MaskedOutput;  // Ассоциированный тип

    fn shift_mask(self, shift: u8) -> (Self, Self::MaskedOutput);
}

// Для u32: MaskedOutput тоже u32
impl ShiftMask for u32 {
    type MaskedOutput = u32;

    fn shift_mask(self, shift: u8) -> (u32, u32) {
        let mask = (1 << shift) - 1;
        (self >> shift, self & mask)
    }
}

// Для i32: MaskedOutput это u32 (маска всегда беззнаковая)
impl ShiftMask for i32 {
    type MaskedOutput = u32;

    fn shift_mask(self, shift: u8) -> (i32, u32) {
        let mask = (1 << shift) - 1;
        (self >> shift, (self as u32) & mask)
    }
}
```

### Использование:

[src/util.rs:49-54](src/util.rs#L49-L54)
```rust
pub fn from_flat_coord<const AXIS: u8>(coord: i32)
    -> (i8, ChunkCoord<AXIS>, BlockCoord<AXIS>)
{
    let (region_chunk, block) = coord.shift_mask(BLOCK_BITS);
    let (region, chunk) = region_chunk.shift_mask(CHUNK_BITS);
    (region as i8, ChunkCoord::new(chunk), BlockCoord::new(block))
}
```

### Зачем Associated Types?

**Альтернатива 1: Generic trait**
```rust
trait ShiftMask<Output> {
    fn shift_mask(self, shift: u8) -> (Self, Output);
}
```
Проблема: нужно писать `u32::shift_mask::<u32>()` — тип вывода неоднозначен.

**Альтернатива 2: Associated type**
```rust
trait ShiftMask {
    type MaskedOutput;
    fn shift_mask(self, shift: u8) -> (Self, Self::MaskedOutput);
}
```
Решение: `u32::shift_mask()` — тип вывода однозначен, т.к. для `u32` `MaskedOutput` всегда `u32`.

---

## 5. Operator Overloading через Traits

### Что это?

В Rust нет специального синтаксиса для operator overloading. Вместо этого — **trait `Index` и `IndexMut`**.

### Пример из проекта:

[crates/types/src/lib.rs:116-130](crates/types/src/lib.rs#L116-L130)
```rust
pub struct LayerBlockArray<T>(pub [[T; BLOCKS_PER_CHUNK]; BLOCKS_PER_CHUNK]);

// Реализация Index позволяет использовать array[coords]
impl<T> Index<LayerBlockCoords> for LayerBlockArray<T> {
    type Output = T;

    #[inline]
    fn index(&self, index: LayerBlockCoords) -> &Self::Output {
        &self.0[index.z.0 as usize][index.x.0 as usize]
    }
}

// IndexMut позволяет изменять: array[coords] = value
impl<T> IndexMut<LayerBlockCoords> for LayerBlockArray<T> {
    #[inline]
    fn index_mut(&mut self, index: LayerBlockCoords) -> &mut Self::Output {
        &mut self.0[index.z.0 as usize][index.x.0 as usize]
    }
}
```

### Использование:

```rust
let mut blocks: LayerBlockArray<BlockType> = /* ... */;
let coords = LayerBlockCoords { x: BlockX::new(5), z: BlockZ::new(10) };

// Чтение
let block = blocks[coords];  // Вызывает Index::index

// Запись
blocks[coords] = new_block;  // Вызывает IndexMut::index_mut
```

### Преимущества:

1. **Удобный синтаксис** — `array[coords]` вместо `array.get(coords)`
2. **Type safety** — нельзя использовать неправильные координаты
3. **Zero cost** — `#[inline]` убирает overhead

### Другие операторы в Rust:

| Оператор | Trait | Пример |
|----------|-------|--------|
| `+` | `Add` | `a + b` |
| `-` | `Sub` | `a - b` |
| `*` | `Mul` | `a * b` |
| `[]` (read) | `Index` | `a[i]` |
| `[]` (write) | `IndexMut` | `a[i] = x` |
| `==` | `PartialEq` | `a == b` |

---

## 6. Lifetimes — Время жизни ссылок

### Что это?

Lifetime параметры (`'a`) указывают, **как долго живут ссылки**. Это ключевая фича Rust для memory safety без GC.

### Зачем?

Предотвращение **dangling pointers** (висячих указателей) на этапе компиляции.

### Пример из проекта:

[src/world/chunk.rs:55-63](src/world/chunk.rs#L55-L63)
```rust
pub struct Chunk<'a> {
    inner: ChunkInner<'a>,
    block_entities: &'a Vec<de::BlockEntity>,  // Borrowed reference
    data_version: u32,
}

pub enum ChunkInner<'a> {
    V1_18 {
        section_map: BTreeMap<SectionY, (SectionV1_13<'a>, BiomesV1_18<'a>, BlockLight<'a>)>,
    },
    V1_13 {
        section_map: BTreeMap<SectionY, (SectionV1_13<'a>, BlockLight<'a>)>,
        biomes: BiomesV0<'a>,
    },
    // ...
}

pub struct SectionV1_13<'a> {
    block_states: Option<&'a [i64]>,     // Borrowed slice
    palette: Vec<Option<&'a BlockType>>, // Owns Vec, but items are borrowed
}
```

### Что означает `'a`?

```rust
impl<'a> Chunk<'a> {
    pub fn new(
        data: &'a de::Chunk,  // data живёт не меньше 'a
        // ...
    ) -> Result<(Self, bool)> {
        // Chunk<'a> не может пережить data
    }
}
```

**Правило**: `Chunk<'a>` не может существовать дольше, чем заимствованные данные.

### Зачем это нужно в MinedMap?

**Проблема без lifetimes** (как в C++):
```cpp
// C++ — undefined behavior
Chunk* parseChunk(NBTData* data) {
    auto* chunk = new Chunk();
    chunk->blockStates = data->getBlockStates();  // Shallow copy
    return chunk;
}
// Если data удалится, chunk->blockStates будет dangling pointer
```

**Решение в Rust**:
```rust
// Компилятор НЕ позволит вернуть Chunk, если data уже не живёт
fn parse_chunk<'a>(data: &'a NBTData) -> Chunk<'a> {
    Chunk {
        block_states: data.get_block_states(),  // Borrow
    }
}
```

### Lifetime elision (неявные lifetimes):

Часто lifetimes можно опустить:
```rust
// Явный lifetime
fn first<'a>(x: &'a [i32]) -> &'a i32 { &x[0] }

// Неявный lifetime (компилятор выведет сам)
fn first(x: &[i32]) -> &i32 { &x[0] }
```

---

## 7. Enum-based Versioning — Версионирование через Enum

### Что это?

Использование `enum` для представления **нескольких версий данных** с разными форматами.

### Зачем?

Minecraft менял формат данных чанков в версиях 1.13 и 1.18. Нужно поддерживать все форматы.

### Пример из проекта:

[src/world/chunk.rs:20-51](src/world/chunk.rs#L20-L51)
```rust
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
```

### Pattern Matching для версий:

[src/world/chunk.rs:74-86](src/world/chunk.rs#L74-L86)
```rust
pub fn new(
    data: &'a de::Chunk,
    // ...
) -> Result<(Self, bool)> {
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
    // ...
}
```

### Преимущества:

1. **Exhaustiveness checking** — компилятор проверит, что обработаны **все** варианты
2. **Type safety** — каждый вариант имеет свои поля
3. **No runtime overhead** — `enum` хранится как tagged union

### Сравнение с другими языками:

**C++**:
```cpp
// Нужно вручную проверять версию
if (version >= 118) {
    // ...
} else if (version >= 113) {
    // ...
}
// Легко забыть проверку
```

**Rust**:
```rust
match chunk {
    ChunkInner::V1_18 { .. } => { /* ... */ },
    ChunkInner::V1_13 { .. } => { /* ... */ },
    ChunkInner::V0 { .. } => { /* ... */ },
    // Компилятор требует обработать Empty, иначе — ошибка
}
```

---

## 8. Result Type — Обработка ошибок без exceptions

### Что это?

В Rust **нет exceptions**. Вместо этого — тип `Result<T, E>`:
```rust
enum Result<T, E> {
    Ok(T),   // Успех
    Err(E),  // Ошибка
}
```

### Пример из проекта:

[src/io/storage.rs:46-61](src/io/storage.rs#L46-L61)
```rust
pub fn read<R, T>(reader: &mut R) -> Result<T>
where
    R: Read,
    T: Decode<()>,
{
    let mut len_buf = [0u8; 4];
    reader.read_exact(&mut len_buf)?;  // ? оператор
    let len = usize::try_from(u32::from_be_bytes(len_buf))?;

    let mut compressed = vec![];
    reader.read_to_end(&mut compressed)?;
    let data = zstd::bulk::decompress(&compressed, len)?;
    drop(compressed);

    Ok(bincode::decode_from_slice(&data, BINCODE_CONFIG)?.0)
}
```

### `?` оператор:

```rust
// Вместо:
let len = match usize::try_from(x) {
    Ok(v) => v,
    Err(e) => return Err(e.into()),  // Ранний выход
};

// Пишем:
let len = usize::try_from(x)?;
```

**`?` делает**:
- Если `Ok(v)` → возвращает `v`
- Если `Err(e)` → возвращает `Err(e.into())` из функции

### `anyhow::Result` для удобства:

[src/main.rs:17](src/main.rs#L17)
```rust
use anyhow::Result;  // Type alias: Result<T, anyhow::Error>

fn main() -> Result<()> {
    core::cli()
}
```

**Преимущества `anyhow`**:
- Не нужно указывать тип ошибки (`Result<T>` вместо `Result<T, Error>`)
- Автоматическое преобразование ошибок
- Контекст ошибок через `.context()`

### Добавление контекста:

```rust
storage::read_file(&path)
    .context("Failed to load processed region data")?;
```

При ошибке выведется:
```
Failed to load processed region data
Caused by:
    No such file or directory (os error 2)
```

### Сравнение:

**Python**:
```python
try:
    data = read_file(path)
except IOError as e:
    raise Exception("Failed to load") from e
```

**Go**:
```go
data, err := readFile(path)
if err != nil {
    return fmt.Errorf("failed to load: %w", err)
}
```

**Rust**:
```rust
let data = read_file(&path)
    .context("Failed to load")?;
```

---

## 9. Async/Await — Асинхронный код

### Что это?

Async/await в Rust позволяет писать **неблокирующий код** для I/O операций.

### Зачем в MinedMap?

Загрузка файлов регионов с диска может быть медленной. Async позволяет загружать **несколько регионов параллельно** без блокировки потока.

### Пример из проекта:

[src/core/tile_renderer.rs:94-112](src/core/tile_renderer.rs#L94-L112)
```rust
impl<'a> TileRenderer<'a> {
    async fn load_region(&self, processed_path: PathBuf) -> Result<RegionRef> {
        let region_loader = {
            let mut region_cache = self.region_cache.lock().unwrap();
            if let Some(region_loader) = region_cache.get(&processed_path) {
                Arc::clone(region_loader)
            } else {
                let region_loader = Default::default();
                region_cache.put(processed_path.clone(), Arc::clone(&region_loader));
                region_loader
            }
        };

        region_loader
            .get_or_try_init(|| async {
                storage::read_file(&processed_path)
                    .context("Failed to load processed region data")
            })
            .await  // Await асинхронной операции
            .cloned()
    }

    async fn load_region_group(
        &self,
        processed_paths: RegionGroup<PathBuf>,
    ) -> Result<RegionGroup<RegionRef>> {
        processed_paths
            .async_try_map(move |path| self.load_region(path))
            .await
    }
}
```

### Async runtime (Tokio):

[src/core/mod.rs](src/core/mod.rs) (из первого документа)
```rust
// Создание single-threaded async runtime
let rt = tokio::runtime::Builder::new_current_thread()
    .build()
    .unwrap();

// Запуск async функции в sync контексте
rt.block_on(async {
    let region = renderer.load_region(path).await?;
});
```

### Важно:

MinedMap использует **single-threaded Tokio runtime**, т.к.:
- Async нужен **только для I/O**
- CPU-bound работа делается через Rayon (data parallelism)
- Single-threaded = минимальный overhead

### Future trait:

```rust
// async fn — это синтаксический сахар
async fn load_region() -> Result<Region> { }

// Эквивалентно:
fn load_region() -> impl Future<Output = Result<Region>> { }
```

**Future** — это trait для отложенных вычислений (как Promise в JavaScript).

### `.await` vs `block_on`:

```rust
// Внутри async функции
async fn foo() {
    let x = load_region().await;  // Неблокирующее ожидание
}

// В sync функции
fn bar() {
    let x = runtime.block_on(load_region());  // Блокирующее ожидание
}
```

---

## 10. Smart Pointers: Arc, Mutex, OnceCell

### Arc — Atomic Reference Counted

**Что это**: Умный указатель с подсчётом ссылок для **многопоточного** использования.

[src/core/tile_renderer.rs:25](src/core/tile_renderer.rs#L25)
```rust
type RegionRef = Arc<ProcessedRegion>;
```

**Зачем**: Несколько потоков могут владеть одними данными одновременно.

```rust
let region = Arc::new(processed_region);
let region_clone = Arc::clone(&region);  // Увеличивает счётчик

// region и region_clone указывают на одни данные
// Данные удалятся, когда обе ссылки выйдут из scope
```

### Mutex — Mutual Exclusion

**Что это**: Примитив синхронизации для **безопасного доступа** из нескольких потоков.

[src/core/tile_renderer.rs:70](src/core/tile_renderer.rs#L70)
```rust
region_cache: Mutex<LruCache<PathBuf, Arc<OnceCell<RegionRef>>>>
```

**Использование**:
```rust
let mut cache = self.region_cache.lock().unwrap();
cache.put(key, value);
// lock автоматически освобождается при выходе из scope
```

### OnceCell — Ленивая инициализация

**Что это**: Ячейка, которая инициализируется **один раз**, потом только читается.

[src/core/tile_renderer.rs:96-104](src/core/tile_renderer.rs#L96-L104)
```rust
let region_loader: Arc<OnceCell<RegionRef>> = Default::default();

region_loader
    .get_or_try_init(|| async {
        storage::read_file(&processed_path)
    })
    .await
```

**Поведение**:
- Первый вызов `get_or_try_init` → загружает файл
- Последующие вызовы → возвращают кешированное значение
- Thread-safe — несколько потоков не загрузят дважды

### Комбинация:

```rust
Mutex<LruCache<PathBuf, Arc<OnceCell<RegionRef>>>>
  ↑       ↑                 ↑    ↑
  │       │                 │    └─ Ленивая загрузка
  │       │                 └────── Разделяемое владение
  │       └──────────────────────── Ограничение размера кеша
  └──────────────────────────────── Thread-safe доступ
```

---

## 11. Derive Macros — Автогенерация trait реализаций

### Что это?

Derive macros автоматически генерируют реализации traits.

### Пример из проекта:

[crates/types/src/lib.rs:113](crates/types/src/lib.rs#L113)
```rust
#[derive(Debug, Clone, Copy, Default, Encode, Decode)]
pub struct LayerBlockArray<T>(pub [[T; BLOCKS_PER_CHUNK]; BLOCKS_PER_CHUNK]);
```

### Что генерируется:

1. **`Debug`** — форматирование для `{:?}`
2. **`Clone`** — метод `.clone()`
3. **`Copy`** — копирование при присваивании
4. **`Default`** — метод `::default()`
5. **`Encode`/`Decode`** — bincode сериализация (custom derive)

### Без derive:

```rust
impl<T: Debug> Debug for LayerBlockArray<T> {
    fn fmt(&self, f: &mut Formatter) -> Result {
        // ...десятки строк кода
    }
}

impl<T: Clone> Clone for LayerBlockArray<T> {
    fn clone(&self) -> Self {
        // ...ещё десятки строк
    }
}
// И так для каждого trait
```

### С derive:

```rust
#[derive(Debug, Clone)]
pub struct LayerBlockArray<T>(/* ... */);
// Готово!
```

### Custom derive (Encode/Decode):

```rust
#[derive(Encode, Decode)]
pub struct ProcessedRegion {
    pub mtime: SystemTime,
    pub chunks: ChunkArray<Option<ProcessedChunk>>,
}
```

Макрос `Encode` генерирует код для сериализации всех полей структуры.

---

## 12. Inline Optimization

### Что это?

Атрибут `#[inline]` подсказывает компилятору **встроить функцию** в место вызова.

### Пример из проекта:

[crates/types/src/lib.rs:101-108](crates/types/src/lib.rs#L101-L108)
```rust
impl LayerBlockCoords {
    #[inline]
    pub fn offset(&self) -> usize {
        use BLOCKS_PER_CHUNK as N;
        let x = self.x.0 as usize;
        let z = self.z.0 as usize;
        N * z + x
    }
}
```

### Зачем?

Эта функция вызывается **миллионы раз** при обработке региона. Без `#[inline]`:
- Каждый вызов = call instruction
- Overhead на сохранение регистров

С `#[inline]`:
- Код встраивается напрямую
- Нет call overhead
- Компилятор может дополнительно оптимизировать

### Варианты:

```rust
#[inline]         // Рекомендация компилятору
#[inline(always)] // Принудительный inline
#[inline(never)]  // Никогда не inline
```

### Когда использовать:

✅ **Используй**:
- Маленькие функции (<10 строк)
- Часто вызываемые функции
- Геттеры/сеттеры

❌ **Не используй**:
- Большие функции
- Редко вызываемые функции
- Рекурсивные функции

---

## 13. BitFlags — Компактное хранение флагов

### Что это?

Хранение нескольких boolean флагов в одном байте через битовые операции.

### Пример из проекта:

`crates/resource/src/lib.rs` (из первого документа):
```rust
use enumflags2::bitflags;

#[bitflags]
#[repr(u8)]  // Хранится как u8
#[derive(Debug, Clone, Copy)]
pub enum BlockFlag {
    Opaque,     // bit 0
    Grass,      // bit 1
    Foliage,    // bit 2
    Birch,      // bit 3
    Spruce,     // bit 4
    Water,      // bit 5
    WallSign,   // bit 6
}

pub struct BlockColor {
    flags: BitFlags<BlockFlag>,  // 1 байт для 7 флагов
    color: Color,                // 3 байта RGB
}
```

### Использование:

```rust
// Проверка флага
if color.flags.contains(BlockFlag::Opaque) {
    // Блок непрозрачный
}

// Установка флага
let mut flags = BitFlags::empty();
flags |= BlockFlag::Opaque;
flags |= BlockFlag::Grass;

// Комбинации
let grass_flags = BlockFlag::Opaque | BlockFlag::Grass;
```

### Преимущества:

**Без bitflags** (7 bool):
```rust
struct BlockColor {
    opaque: bool,      // 1 байт
    grass: bool,       // 1 байт
    foliage: bool,     // 1 байт
    // ... ещё 4 байта
    color: Color,      // 3 байта
}
// Итого: 10 байт + padding = 12 байт
```

**С bitflags**:
```rust
struct BlockColor {
    flags: u8,    // 1 байт для всех флагов
    color: Color, // 3 байта
}
// Итого: 4 байта
```

**Экономия**: 3x меньше памяти → лучше cache locality → выше производительность.

---

## Итог

Эти паттерны делают MinedMap:
1. **Быстрым** — zero-cost abstractions, inline, битовые операции
2. **Безопасным** — lifetimes, type safety, no data races
3. **Поддерживаемым** — exhaustive matching, type-safe versioning
4. **Эффективным** — ownership без GC, explicit memory control

В следующих документах — детальный разбор модулей с этими паттернами в действии.
