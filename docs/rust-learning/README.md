# Изучение Rust на примере MinedMap

Добро пожаловать! Эта серия документов поможет тебе глубоко разобраться в Rust, используя реальный проект MinedMap в качестве учебного материала.

---

## О чём эти материалы

MinedMap — это генератор интерактивных карт из сохранений Minecraft, написанный на Rust. Проект демонстрирует:

- ✅ Продвинутые паттерны Rust
- ✅ Оптимизацию производительности
- ✅ Параллелизм и async/await
- ✅ Работу с бинарными форматами (NBT)
- ✅ Модульную архитектуру
- ✅ Type-safe системы координат

**Объём проекта**: ~38,600 строк Rust кода

---

## Структура обучения

### 📘 [01. Архитектура проекта](01-architecture-overview.md)

**Что внутри:**
- Общий обзор проекта и его возможностей
- Структура workspace и модулей
- Pipeline обработки данных (5 этапов)
- Координатная система Minecraft
- Dependency graph
- Оптимизации производительности

**Для кого:** Начни с этого документа, чтобы понять общую картину.

**Время чтения:** ~30 минут

---

### 🔧 [02. Rust-специфичные паттерны](02-rust-patterns.md)

**Что внутри:**
- **Const Generics** — параметризация типов константами
- **Declarative Macros** — генерация типов без boilerplate
- **Trait Bounds** — ограничения на generic типы
- **Associated Types** — типы в trait'ах
- **Operator Overloading** — Index/IndexMut для массивов
- **Lifetimes** — время жизни ссылок и borrowing
- **Enum-based Versioning** — версионирование через sum types
- **Result Type** — обработка ошибок без exceptions
- **Async/Await** — неблокирующее I/O
- **Smart Pointers** — Arc, Mutex, OnceCell
- **Derive Macros** — автогенерация trait реализаций
- **Inline Optimization** — оптимизация "горячих" функций
- **BitFlags** — компактное хранение boolean флагов

**Для кого:** Для тех, кто хочет понять, **чем Rust отличается** от C++/Go/Python.

**Время чтения:** ~60 минут

---

### 🧮 [03. Модули: Система типов](03-modules-type-system.md)

**Что внутри:**
- Детальный разбор `crates/types/`
- Макросы для генерации типов координат
- Type-safe координаты с проверкой границ
- Композитные типы (LayerBlockCoords, SectionBlockCoords)
- Массивы с custom индексацией
- Конвертация координат и битовые операции
- Юнит-тесты

**Ключевые концепции:**
- Newtype pattern
- Zero-cost abstractions
- Const generics
- Operator overloading

**Для кого:** Для понимания, как строить type-safe API.

**Время чтения:** ~45 минут

---

### 🗄️ [04. Модули: Обработка данных](04-modules-data-processing.md)

**Что внутри:**
- Модуль `world::section` — версионные форматы секций
- Palette compression в Minecraft 1.13+
- Aligned vs unaligned блоки
- Модуль `world::chunk` — enum для версий
- Модуль `world::layer` — экстракция верхнего слоя
- ProcessedRegion и промежуточные форматы
- Модуль `core::region_processor` — парсинг NBT
- Сериализация с bincode + zstd

**Ключевые концепции:**
- Trait objects для полиморфизма
- Enum-based versioning
- Borrowing для zero-copy
- Box для больших данных
- Option<NonZero> оптимизация

**Для кого:** Для понимания, как работать с разными версиями данных.

**Время чтения:** ~50 минут

---

### ⚡ [05. Продвинутые темы](05-advanced-topics.md)

**Что внутри:**
- **Rayon** — data parallelism и work-stealing
- **Channels** — mpsc для коммуникации между потоками
- **Async/Await** — Future trait и Tokio runtime
- **Smart Pointers** — Arc, Mutex, OnceCell паттерны
- **LRU Cache** — оптимизация загрузки регионов
- **Error Handling** — anyhow и context
- **Performance** — inline, memory layout, drop optimization
- **Архитектурные паттерны** — Builder, Type State, Newtype
- **Тестирование** — unit и property-based тесты
- **Compile-time гарантии** — lifetimes, type safety, exhaustiveness

**Ключевые концепции:**
- Concurrency без data races
- Zero-cost abstractions на практике
- Memory safety без GC
- Профилирование и бенчмаркинг

**Для кого:** Для мастерства в Rust и понимания продакшн-паттернов.

**Время чтения:** ~70 минут

---

## Как пользоваться этими материалами

### Путь 1: Последовательное изучение (рекомендуется)

```
01-architecture-overview.md
         ↓
02-rust-patterns.md
         ↓
03-modules-type-system.md
         ↓
04-modules-data-processing.md
         ↓
05-advanced-topics.md
```

**Итого:** ~4 часа чтения + практика

### Путь 2: По интересам

Выбери темы, которые тебя интересуют:

- **Хочу понять архитектуру** → 01-architecture-overview.md
- **Хочу узнать Rust-паттерны** → 02-rust-patterns.md
- **Интересует type safety** → 03-modules-type-system.md
- **Интересует работа с данными** → 04-modules-data-processing.md
- **Хочу advanced темы** → 05-advanced-topics.md

### Путь 3: Практический

1. **Прочитай** 01-architecture-overview.md
2. **Склонируй проект** и запусти:
   ```bash
   cargo build --release
   ```
3. **Открывай документы** параллельно с изучением кода
4. **Модифицируй код** — пробуй изменения, предложенные в документах
5. **Запускай тесты**:
   ```bash
   cargo test
   ```

---

## Практические задания

### Уровень 1: Beginner

1. **Добавь новый тип координаты**:
   - Создай `SectionCoord` для вертикальных секций
   - Используй `coord_type!` макрос
   - Добавь юнит-тесты

2. **Реализуй итератор**:
   - Для `SectionBlockCoords` сделай итератор по всем 4096 блокам
   - Используй `iproduct!` из itertools

3. **Добавь derive макрос**:
   - К `TileCoords` добавь `#[derive(Serialize)]`
   - Проверь, что работает сериализация

### Уровень 2: Intermediate

1. **Оптимизируй memory layout**:
   - Найди структуру с неоптимальным расположением полей
   - Переставь поля для минимизации padding
   - Измерь разницу с `std::mem::size_of`

2. **Добавь LRU cache**:
   - Закешируй десериализованные NBT данные
   - Используй `lru` крейт
   - Измерь ускорение

3. **Реализуй trait**:
   - Создай trait `Renderable` для блоков
   - Реализуй его для разных типов блоков
   - Используй trait object для полиморфизма

### Уровень 3: Advanced

1. **Параллелизм**:
   - Измени `RegionProcessor` для обработки чанков параллельно (внутри региона)
   - Используй Rayon
   - Измерь ускорение

2. **Async I/O**:
   - Переделай `storage::read_file` на async версию
   - Используй `tokio::fs`
   - Сравни производительность

3. **Профилирование**:
   - Запусти flamegraph на проекте
   - Найди самые медленные функции
   - Оптимизируй их

---

## Дополнительные ресурсы

### Официальная документация Rust

- **The Rust Book**: https://doc.rust-lang.org/book/
- **Rust by Example**: https://doc.rust-lang.org/rust-by-example/
- **Rust Reference**: https://doc.rust-lang.org/reference/
- **Async Book**: https://rust-lang.github.io/async-book/

### Библиотеки из проекта

- **Rayon** (parallelism): https://docs.rs/rayon/
- **Tokio** (async): https://docs.rs/tokio/
- **Anyhow** (errors): https://docs.rs/anyhow/
- **Clap** (CLI): https://docs.rs/clap/
- **Serde** (serialization): https://serde.rs/

### Полезные инструменты

- **Cargo Book**: https://doc.rust-lang.org/cargo/
- **Clippy** (linter): https://github.com/rust-lang/rust-clippy
- **Rustfmt** (formatter): https://github.com/rust-lang/rustfmt
- **Miri** (undefined behavior detector): https://github.com/rust-lang/miri

---

## Обратная связь

Если у тебя есть вопросы или предложения по улучшению материалов:

1. **Открой Issue** в репозитории MinedMap
2. **Задай вопрос** в Rust сообществе:
   - Reddit: r/rust
   - Discord: https://discord.gg/rust-lang
   - Forum: https://users.rust-lang.org/

---

## О MinedMap

**MinedMap** — это open-source проект для генерации интерактивных карт Minecraft.

- **Репозиторий**: https://github.com/neocturne/MinedMap
- **Версия**: 2.6.0
- **Лицензия**: MIT
- **Поддерживаемые версии Minecraft**: 1.8 - 1.21.10

### Запуск проекта

```bash
# Клонирование
git clone https://github.com/neocturne/MinedMap.git
cd MinedMap

# Сборка
cargo build --release

# Запуск
./target/release/minedmap ~/.minecraft/saves/World output/

# Тесты
cargo test

# Бенчмарки (если есть)
cargo bench
```

---

## Следующие шаги

1. ✅ **Прочитай** 01-architecture-overview.md
2. ✅ **Склонируй** проект и собери его
3. ✅ **Изучи** остальные документы последовательно
4. ✅ **Попробуй** практические задания
5. ✅ **Экспериментируй** с кодом

---

## Статистика материалов

- **Всего документов**: 5
- **Общий объём**: ~15,000 слов
- **Примеров кода**: 100+
- **Покрытых концепций**: 50+
- **Рекомендуемое время**: 4-6 часов

---

**Удачи в изучении Rust!** 🦀

Если эти материалы помогли тебе, ⭐ поставь звезду репозиторию MinedMap!
