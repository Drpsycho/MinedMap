# Модули: Система типов и координат

Детальный разбор модулей `crates/types/` — фундамента всей архитектуры проекта.

---

## Проблема: Координаты в Minecraft

Minecraft имеет **иерархическую систему координат**:

```
World (бесконечный)
  └── Region (512×512 блоков = 32×32 чанка)
       └── Chunk (16×16 блоков по X/Z)
            └── Section (16×16×16 блоков, вертикальный слой)
                 └── Block (1×1×1 вокс ел)
```

### Наивный подход (плохо):

```rust
// Просто i32 для всех координат
let region_x: i32 = 5;
let chunk_x: i32 = 12;
let block_x: i32 = 7;

// ПРОБЛЕМА: можно случайно смешать!
if region_x == block_x { }  // Компилируется, но бессмысленно
```

### Решение в MinedMap:

**Отдельные типы для каждого уровня иерархии с проверкой границ.**

---

## Генерация типов через макросы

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
```

### Разберём по частям:

#### 1. Макрос-параметры:

```rust
macro_rules! coord_type {
    ($t:ident, $max:expr, $doc:expr $(,)?) => { /* ... */ }
}
```

- `$t:ident` — имя типа (например, `BlockCoord`)
- `$max:expr` — максимальное значение (например, `16`)
- `$doc:expr` — строка документации
- `$(,)?` — опциональная запятая в конце

#### 2. Генерация структуры:

```rust
#[doc = $doc]  // Документация из параметра
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct $t<const AXIS: u8>(pub u8);  // Newtype pattern
```

**Newtype pattern** — обёртка вокруг `u8` для type safety.

#### 3. Константа и проверка границ:

```rust
const MAX: usize = $max;

pub fn new<T: TryInto<u8>>(value: T) -> Self {
    Self(
        value
            .try_into()            // Попытка конвертации в u8
            .ok()                  // Result -> Option
            .filter(|&v| (v as usize) < Self::MAX)  // Проверка границ
            .expect("coordinate should be in the valid range"),  // Паника при ошибке
    )
}
```

**Цепочка методов**:
1. `try_into()` — пытается сконвертировать `T` в `u8`
2. `.ok()` — превращает `Result<u8, E>` в `Option<u8>`
3. `.filter()` — проверяет, что значение < MAX
4. `.expect()` — паника с сообщением, если None

**Зачем generic `T: TryInto<u8>`?**

Позволяет создавать координаты из разных типов:
```rust
let c1 = BlockX::new(5u8);      // Из u8
let c2 = BlockX::new(5i32);     // Из i32
let c3 = BlockX::new(5usize);   // Из usize
// Все работают!
```

#### 4. Итератор по всем значениям:

```rust
pub fn iter() -> impl DoubleEndedIterator<Item = $t<AXIS>>
    + ExactSizeIterator
    + FusedIterator
    + Clone
    + Debug
{
    (0..Self::MAX as u8).map($t)
}
```

**Возвращает `impl Trait`** — не указываем конкретный тип, только интерфейс.

**Trait bounds**:
- `DoubleEndedIterator` — можно итерировать в обоих направлениях
- `ExactSizeIterator` — знаем точное количество элементов (`.len()`)
- `FusedIterator` — после `None` всегда возвращает `None`
- `Clone` — итератор можно клонировать
- `Debug` — можно печатать для отладки

**Использование**:
```rust
// Прямой обход
for x in BlockX::iter() {
    println!("{:?}", x);  // 0, 1, 2, ..., 15
}

// Обратный обход (DoubleEndedIterator)
for x in BlockX::iter().rev() {
    println!("{:?}", x);  // 15, 14, ..., 1, 0
}

// Длина (ExactSizeIterator)
assert_eq!(BlockX::iter().len(), 16);
```

---

## Использование макроса

[crates/types/src/lib.rs:61-79](crates/types/src/lib.rs#L61-L79)

```rust
pub const BLOCK_BITS: u8 = 4;
pub const BLOCKS_PER_CHUNK: usize = 1 << BLOCK_BITS;  // 16

coord_type!(
    BlockCoord,
    BLOCKS_PER_CHUNK,
    "A block coordinate relative to a chunk",
);

// Type aliases для конкретных осей
pub type BlockX = BlockCoord<{ axis::X }>;
pub type BlockY = BlockCoord<{ axis::Y }>;
pub type BlockZ = BlockCoord<{ axis::Z }>;
```

Макрос разворачивается в полную структуру + impl блок.

### Константы осей:

[crates/types/src/lib.rs:14-22](crates/types/src/lib.rs#L14-L22)

```rust
pub mod axis {
    pub const X: u8 = 0;
    pub const Y: u8 = 1;
    pub const Z: u8 = 2;
}
```

Используются как const generic параметры: `BlockCoord<{ axis::X }>`.

---

## Композитные типы координат

### LayerBlockCoords — 2D координаты блока

[crates/types/src/lib.rs:81-108](crates/types/src/lib.rs#L81-L108)

```rust
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct LayerBlockCoords {
    pub x: BlockX,
    pub z: BlockZ,
}

impl LayerBlockCoords {
    #[inline]
    pub fn offset(&self) -> usize {
        use BLOCKS_PER_CHUNK as N;
        let x = self.x.0 as usize;
        let z = self.z.0 as usize;
        N * z + x  // Row-major order
    }
}
```

**Зачем `offset()`?**

Minecraft хранит данные в **1D массивах**, а не 2D. Нужна конвертация `(x, z) -> index`.

**Row-major order**:
```
z=0: [x=0, x=1, x=2, ..., x=15]
z=1: [x=0, x=1, x=2, ..., x=15]
...
```

Индекс элемента `(x, z)` = `16 * z + x`.

### SectionBlockCoords — 3D координаты блока в секции

[crates/types/src/lib.rs:132-153](crates/types/src/lib.rs#L132-L153)

```rust
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct SectionBlockCoords {
    pub xz: LayerBlockCoords,  // Горизонтальные координаты
    pub y: BlockY,             // Вертикальная координата
}

impl SectionBlockCoords {
    #[inline]
    pub fn offset(&self) -> usize {
        use BLOCKS_PER_CHUNK as N;
        let y = self.y.0 as usize;
        N * N * y + self.xz.offset()
    }
}
```

**3D индексирование**:
- Сначала по Y (вертикальные слои)
- Внутри слоя — по Z и X

Индекс `(x, y, z)` = `256 * y + 16 * z + x`.

---

## Массивы с индексацией по координатам

### LayerBlockArray — 16×16 массив

[crates/types/src/lib.rs:113-130](crates/types/src/lib.rs#L113-L130)

```rust
#[derive(Debug, Clone, Copy, Default, Encode, Decode)]
pub struct LayerBlockArray<T>(pub [[T; BLOCKS_PER_CHUNK]; BLOCKS_PER_CHUNK]);

impl<T> Index<LayerBlockCoords> for LayerBlockArray<T> {
    type Output = T;

    #[inline]
    fn index(&self, index: LayerBlockCoords) -> &Self::Output {
        &self.0[index.z.0 as usize][index.x.0 as usize]
    }
}

impl<T> IndexMut<LayerBlockCoords> for LayerBlockArray<T> {
    #[inline]
    fn index_mut(&mut self, index: LayerBlockCoords) -> &mut Self::Output {
        &mut self.0[index.z.0 as usize][index.x.0 as usize]
    }
}
```

**Использование**:

```rust
let mut blocks: LayerBlockArray<BlockType> = /* ... */;
let coords = LayerBlockCoords {
    x: BlockX::new(5),
    z: BlockZ::new(10),
};

// Operator overloading через Index trait
let block = blocks[coords];          // Чтение
blocks[coords] = new_block_type;     // Запись
```

**Преимущества**:
1. **Type-safe** — нельзя использовать неправильные координаты
2. **Удобный синтаксис** — `array[coords]` вместо `array.get(coords.z, coords.x)`
3. **Zero-cost** — `#[inline]` убирает overhead

---

## ChunkArray — 32×32 массив чанков в регионе

[crates/types/src/lib.rs:199-236](crates/types/src/lib.rs#L199-L236)

```rust
#[derive(Debug, Clone, Copy, Default, Encode, Decode)]
pub struct ChunkArray<T>(pub [[T; CHUNKS_PER_REGION]; CHUNKS_PER_REGION]);

impl<T> ChunkArray<T> {
    /// Итератор по всем возможным координатам чанков
    #[inline]
    pub fn keys() -> impl Iterator<Item = ChunkCoords> + Clone + Debug {
        iproduct!(ChunkZ::iter(), ChunkX::iter())
            .map(|(z, x)| ChunkCoords { x, z })
    }

    /// Итератор по всем значениям
    #[inline]
    pub fn values(&self) -> impl Iterator<Item = &T> + Clone + Debug {
        Self::keys().map(|k| &self[k])
    }

    /// Итератор по парам (координаты, значение)
    #[inline]
    pub fn iter(&self) -> impl Iterator<Item = (ChunkCoords, &T)> + Clone + Debug {
        Self::keys().map(|k| (k, &self[k]))
    }
}

impl<T> Index<ChunkCoords> for ChunkArray<T> {
    type Output = T;

    #[inline]
    fn index(&self, index: ChunkCoords) -> &Self::Output {
        &self.0[index.z.0 as usize][index.x.0 as usize]
    }
}

impl<T> IndexMut<ChunkCoords> for ChunkArray<T> {
    #[inline]
    fn index_mut(&mut self, index: ChunkCoords) -> &mut Self::Output {
        &mut self.0[index.z.0 as usize][index.x.0 as usize]
    }
}
```

**Использование `iproduct!` макроса** (из `itertools`):

```rust
// Декартово произведение двух итераторов
iproduct!(ChunkZ::iter(), ChunkX::iter())
// Даёт все пары: (z=0, x=0), (z=0, x=1), ..., (z=31, x=31)
```

**Пример использования**:

```rust
let mut chunks: ChunkArray<Option<ProcessedChunk>> = Default::default();

// Итерация по всем координатам
for coords in ChunkArray::<()>::keys() {
    println!("Chunk at {:?}", coords);
}

// Итерация по (координаты, значение)
for (coords, chunk) in chunks.iter() {
    if let Some(chunk) = chunk {
        println!("Populated chunk at {:?}", coords);
    }
}

// Доступ по индексу
let coords = ChunkCoords { x: ChunkX::new(5), z: ChunkZ::new(10) };
chunks[coords] = Some(chunk);
```

---

## Конвертация координат

### Утилиты для битовых операций

[src/util.rs:5-32](src/util.rs#L5-L32)

```rust
pub trait ShiftMask: Sized {
    type MaskedOutput;
    fn shift_mask(self, shift: u8) -> (Self, Self::MaskedOutput);
}

impl ShiftMask for i32 {
    type MaskedOutput = u32;

    fn shift_mask(self, shift: u8) -> (i32, u32) {
        let mask = (1 << shift) - 1;  // Создаём маску: 0b0...01111
        (self >> shift, (self as u32) & mask)
    }
}
```

**Что делает `shift_mask`?**

Разбивает число на две части: старшие биты и младшие биты.

**Пример**:
```rust
let coord = 527i32;  // Глобальная координата блока
let (region_chunk, block) = coord.shift_mask(4);  // 4 бита на блок
// region_chunk = 527 >> 4 = 32
// block = 527 & 0b1111 = 15

let (region, chunk) = region_chunk.shift_mask(5);  // 5 бит на чанк
// region = 32 >> 5 = 1
// chunk = 32 & 0b11111 = 0

// Итого: координата 527 = region 1, chunk 0, block 15
```

### Плоские координаты

[src/util.rs:36-54](src/util.rs#L36-L54)

```rust
/// Объединяет region, chunk, block в одну координату
pub fn to_flat_coord<const AXIS: u8>(
    region: i8,
    chunk: ChunkCoord<AXIS>,
    block: BlockCoord<AXIS>,
) -> i32 {
    ((region as i32) << (BLOCK_BITS + CHUNK_BITS))
        | ((chunk.0 as i32) << BLOCK_BITS)
        | (block.0 as i32)
}

/// Разбивает плоскую координату на region, chunk, block
pub fn from_flat_coord<const AXIS: u8>(coord: i32)
    -> (i8, ChunkCoord<AXIS>, BlockCoord<AXIS>)
{
    let (region_chunk, block) = coord.shift_mask(BLOCK_BITS);
    let (region, chunk) = region_chunk.shift_mask(CHUNK_BITS);
    (region as i8, ChunkCoord::new(chunk), BlockCoord::new(block))
}
```

**Визуализация битовой структуры**:

```
i32 координата (32 бита):
[--------region-------][--chunk--][block]
[   23 бита          ][ 5 бит   ][4 бит]

BLOCK_BITS = 4  (0-15)
CHUNK_BITS = 5  (0-31)
```

### Offset с переходом между регионами

[src/util.rs:61-67](src/util.rs#L61-L67)

```rust
pub fn coord_offset<const AXIS: u8>(
    chunk: ChunkCoord<AXIS>,
    block: BlockCoord<AXIS>,
    offset: i32,
) -> (i8, ChunkCoord<AXIS>, BlockCoord<AXIS>) {
    from_flat_coord(to_flat_coord(0, chunk, block) + offset)
}
```

**Пример**:
```rust
let chunk = ChunkX::new(31);  // Последний чанк в регионе
let block = BlockX::new(15);  // Последний блок в чанке
let offset = 1;               // Сдвиг на 1 блок вправо

let (region_offset, new_chunk, new_block) = coord_offset(chunk, block, offset);
// region_offset = 1   (перешли в следующий регион)
// new_chunk = 0       (первый чанк нового региона)
// new_block = 0       (первый блок чанка)
```

**Зачем это нужно?**

При рендеринге границ тайлов нужно читать блоки из **соседних регионов**. Эта функция автоматически обрабатывает переход через границы.

---

## Юнит-тесты

[src/util.rs:69-101](src/util.rs#L69-L101)

```rust
#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn test_coord_offset() {
        const CHUNKS: i32 = CHUNKS_PER_REGION as i32;
        const BLOCKS: i32 = BLOCKS_PER_CHUNK as i32;

        for chunk in ChunkX::iter() {
            for block in BlockX::iter() {
                assert_eq!(coord_offset(chunk, block, 0), (0, chunk, block));
                assert_eq!(
                    coord_offset(chunk, block, -(CHUNKS * BLOCKS)),
                    (-1, chunk, block)
                );
                assert_eq!(
                    coord_offset(chunk, block, CHUNKS * BLOCKS),
                    (1, chunk, block)
                );

                for offset in -(CHUNKS * BLOCKS)..(CHUNKS * BLOCKS) {
                    let (region2, chunk2, block2) = coord_offset(chunk, block, offset);
                    assert!((-1..=1).contains(&region2));
                    let coord = chunk.0 as i32 * BLOCKS + block.0 as i32 + offset;
                    let coord2 =
                        ((region2 as i32 * CHUNKS) + chunk2.0 as i32) * BLOCKS + block2.0 as i32;
                    assert_eq!(coord2, coord);
                }
            }
        }
    }
}
```

**Что тестируется**:
1. **Нулевой offset** — координаты не меняются
2. **Offset на целый регион** — переход в соседний регион с теми же chunk/block
3. **Все возможные offsets** — проверка консистентности преобразований

**Особенность Rust тестов**:
- Тесты пишутся прямо в модуле под `#[cfg(test)]`
- Функции помечаются `#[test]`
- Запуск: `cargo test`

---

## Ключевые выводы

### 1. Type Safety

**Проблема без типов**:
```rust
let x: i32 = 5;
// x — это region? chunk? block? Непонятно!
```

**Решение с типами**:
```rust
let region_x: i8 = 5;
let chunk_x: ChunkX = ChunkX::new(12);
let block_x: BlockX = BlockX::new(7);

// Компилятор не даст смешать
if region_x == chunk_x.0 { }  // ✓ Можно, но явное .0
if chunk_x == block_x { }     // ✗ Ошибка компиляции
```

### 2. Bounds Checking

```rust
let x = BlockX::new(5);   // ✓ OK
let y = BlockX::new(20);  // ✗ Panic: out of range
```

Все координаты проверяются **при создании**, не при использовании.

### 3. Zero-Cost Abstractions

```rust
#[inline]
pub fn offset(&self) -> usize {
    N * z + x
}
```

С `#[inline]` компилятор встроит функцию → нет overhead вызова.

### 4. Iterator Traits

```rust
BlockX::iter()
    .rev()              // DoubleEndedIterator
    .take(5)
    .collect::<Vec<_>>()
```

Богатый API итераторов благодаря trait bounds.

### 5. Operator Overloading

```rust
let block = blocks[coords];
blocks[coords] = new_value;
```

Удобный синтаксис через `Index`/`IndexMut` traits.

---

## Сравнение с другими языками

### C++

```cpp
// Нет newtype pattern, только typedef
typedef int BlockX;
typedef int ChunkX;

BlockX b = 5;
ChunkX c = 10;
if (b == c) { }  // ✗ Компилируется, но бессмысленно

// Нужны шаблонные классы для type safety
template<typename Tag>
struct Coord {
    int value;
    explicit Coord(int v) : value(v) {}
};

struct BlockTag {};
using BlockX = Coord<BlockTag>;
// Много boilerplate...
```

### Python

```python
# Никакой статической типизации
block_x = 5
chunk_x = 12

if block_x == chunk_x:  # ✓ "Работает", но опасно
    pass

# Можно dataclass, но без compile-time проверок
from dataclasses import dataclass

@dataclass
class BlockX:
    value: int

    def __post_init__(self):
        if not 0 <= self.value < 16:
            raise ValueError("Out of range")
```

### Rust

```rust
// Лучшее из обоих миров
pub struct BlockX(pub u8);  // Newtype pattern

impl BlockX {
    pub fn new(value: u8) -> Self {
        assert!(value < 16);
        Self(value)
    }
}

// + Type safety (compile-time)
// + Bounds checking (runtime)
// + Zero cost (inlining)
```

---

Следующий документ — разбор модулей обработки данных (`world/`, `core/`).
