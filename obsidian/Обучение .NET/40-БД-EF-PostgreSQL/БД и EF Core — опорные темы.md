---
неделя: 5
теги: [sql, ef-core, собеседование]
---

# БД и EF Core — опорные темы

Назад: [[Карта обучения]]. Фаза 2, неделя 5 по [[PLAN]]. Схему этой БД я уже читал в фазе 1 —
см. [[Схема БД — археология]]; теперь пишу запросы сам.

**Это самая частая зона провала у фронтендера, уходящего в бэкенд.** Здесь не экономим время:
из 20 часов недели минимум 8 — на чистый SQL, а не на EF.

## SQL — отдельными заметками

- [[JOIN]] — inner/left/right/full, на реальных таблицах datavizor в режиме чтения
- [[GROUP BY и агрегаты]]
- [[Подзапросы и CTE]]
- [[Индексы]] — B-tree, составные, покрывающие; почему индекс не используется
- [[План запроса]] — `EXPLAIN ANALYZE`, как читать
- [[Транзакции и уровни изоляции]] — read committed / repeatable read / serializable,
  грязное и фантомное чтение
- [[Первичные и внешние ключи, ограничения]]

## EF Core — отдельными заметками

- [[DbContext и change tracker]] — что отслеживается и чем это стоит
- [[AsNoTracking]] — почему во всех GET-запросах
- [[IEnumerable против IQueryable]] — expression trees и трансляция в SQL; **ключевая тема**
- [[Проблема N+1]] — как увидеть в логах и два способа починить
- [[Include против Select]] — почему проекция в DTO лучше жадной загрузки
- [[Миграции EF Core]]
- [[Dapper]] — обзорно, для сложных аналитических запросов

## Специфика этого проекта

Документ-источник: `docs-ru/database-and-migrations.md`, ADR 0002, 0005, 0006.

- **snake_case-именование** через `EFCore.NamingConventions`.
- **Lazy-loading прокси** — навигации объявлены `virtual`. Это удобно и это же источник
  неожиданных запросов: обращение к навигации вне контекста уже упавшего `DbContext` ломается.
- **`Npgsql.EnableLegacyTimestampBehavior = true`** (ADR 0005) — timestamp без таймзоны.
  Учитывать при любой работе с `DateTime`.
- **Смешанные идентификаторы** (ADR 0006): справочники и журнал — `long`, карточки скважин и
  синхронизация — `Ulid`, хранимый строкой.
- **Два независимых набора миграций в одной БД** (ADR 0002): `ApplicationDbContext`
  (42 миграции, в `AscLocal.Core`) и `EfConfigurationDbContext` (7, в
  `AscLocal.Configuration.Shared`). Прод накатывается SQL-скриптами из
  `AscLocal.Core/Migrations/Scripts/`; в Development `ApplyMigraions()` применяет миграции при
  старте, и **только в WebApi** — `Sync.Server` не накатывает ничего.
- **TimescaleDB** — гипертаблицы для значений каналов, опционально локально, ожидается в прод.

## Команды (startup-проект всегда `AscLocal.WebApi`)

```bash
dotnet tool restore --tool-manifest AscLocal.WebApi/.config/dotnet-tools.json

dotnet ef migrations add <Name> -p ./AscLocal.Core -s ./AscLocal.WebApi -c ApplicationDbContext

dotnet ef migrations script --idempotent -p ./AscLocal.Core -s ./AscLocal.WebApi \
  -c ApplicationDbContext -o ./AscLocal.Core/Migrations/Scripts/main-schema.sql
```

## Где смотреть в datavizor

- `AscLocal.Core/Data/ApplicationDbContext.cs` (477 строк)
- `AscLocal.Core/Models/EntityConfigurations/` — 32 файла, взять 2–3
- `AscLocal.Core/Models/Entities/` — 47 сущностей, смотреть вместе с `docs-ru/domain.md`
- последние 10–15 миграций в `AscLocal.Core/Migrations/` — что люди реально меняют в схеме
- `AscLocal.Core/Migrations/Scripts/main-schema.sql` (4638 строк) — только выборочно

## Что сделать в MiniVizor

PostgreSQL + EF Core со snake_case, 2–3 сущности со связями, миграции, выборка с фильтром и
пагинацией через проекцию в DTO. Отдельно: **специально воспроизвести N+1 и починить** — без
этого тема не закрыта.
