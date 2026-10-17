# План обучения: C#/.NET backend на базе datavizor-server

> **Цель.** За 8 недель выйти на уровень, при котором я самостоятельно прохожу весь путь запроса —
> HTTP → ASP.NET Core → бизнес-логика → EF Core → SQL → ответ клиенту — умею объяснить каждое звено
> и внести изменение в реальный бэкенд.
>
> **Горизонт:** 2026-10-19 → 2026-12-13 (8 недель). **Бюджет:** ~20 ч/нед, ≈160 часов.
> **Главный принцип:** учебник — этот репозиторий, а не курсы. Абстрактные «интернет-магазины»
> не изучаем: бизнес-логику и API-контракты datavizor я уже знаю со стороны фронтенда.
>
> **Где ведутся заметки:** Obsidian, vault `c:\MyProjecs\obsidian\obsidian\`, папка `Обучение .NET\`.
> Точка входа — `Обучение .NET/00-Карта/Карта обучения.md`.

---

## 1. Что переносится из TypeScript без изучения

C# и TypeScript проектировал один человек (Андерс Хейлсберг). Базовый синтаксис, ООП и дженерики
осваиваются сопоставлением, а не изучением. На эту таблицу тратим один вечер недели 1 — и больше
к ней не возвращаемся.

| TypeScript | C# |
|---|---|
| `interface`, `type` | `interface`, `class`, `record` |
| `string \| null`, strict null checks | nullable reference types (`string?`), включены в проекте |
| `Promise<T>`, `async/await` | `Task<T>`, `async/await` |
| `.map` / `.filter` / `.reduce` | LINQ: `.Select()` / `.Where()` / `.Aggregate()` |
| generics | generics + ограничения `where T : class` |
| npm, `package.json` | NuGet, `.csproj` (здесь версии централизованы в `Directory.Packages.props`) |
| Express middleware | ASP.NET Core middleware pipeline |
| discriminated unions + narrowing | pattern matching (`switch`, `is`), а для результатов сервисов — `OneOf<T, …>` |
| декораторы | атрибуты (`[ApiController]`, `[Authorize]`, `[Route]`) |

**Также переносится и не требует времени:** проектирование API-контрактов, отладка, code review,
Git, CI/CD, ответственность за production, работа со сложными системами.

## 2. Что принципиально новое — здесь основное время

Темы, которых нет в JS/TS и на которых режут на собеседованиях:

1. **Типы и память.** Значимые (`struct`, `record struct`) и ссылочные (`class`, `record`) типы,
   стек и куча, boxing/unboxing, `string` и immutability.
2. **Сборщик мусора.** Поколения 0/1/2, Large Object Heap, `IDisposable`, финализаторы, `using`.
3. **`IEnumerable<T>` vs `IQueryable<T>`.** Выполнение в памяти против трансляции в SQL через
   expression trees. Отложенное выполнение (deferred execution). Главный источник неожиданных
   N+1 и загрузки всей таблицы в память.
4. **Многопоточность, а не event loop.** `async/await` в .NET работает поверх ThreadPool, а не
   поверх однопоточного цикла событий. Отсюда: `Task` vs `ValueTask`, `CancellationToken`,
   дедлоки, `ConfigureAwait(false)`, `lock`, `SemaphoreSlim`, `ConcurrentDictionary`.
5. **Dependency Injection и времена жизни.** `Transient` / `Scoped` / `Singleton`, антипаттерн
   captive dependency (`Scoped` DbContext внутри `Singleton`). Вопрос со 100% вероятностью на
   любом собеседовании — и в этом репозитории ответ виден в `Services/Cache/*`.
6. **Реляционные БД.** SQL (JOIN, GROUP BY, подзапросы), первичные и внешние ключи, индексы,
   транзакции и уровни изоляции, план запроса (`EXPLAIN ANALYZE`). Самая частая зона провала
   у фронтендера, уходящего в бэкенд.
7. **EF Core.** `DbContext`, change tracker, `AsNoTracking()`, `.Include()` против проекции
   в `.Select()`, миграции.

## 3. Репозиторий как учебник: тема → куда смотреть

Порядок чтения документации задан в [docs-ru/README.md](docs-ru/README.md) — не дублирую его здесь.
Термины домена — в [GLOSSARY.md](GLOSSARY.md), единственный источник. Шесть ADR в
[docs-ru/adr/](docs-ru/adr/) отвечают на «почему так сделано» и разложены по неделям ниже.

| Тема | Документ | Код (от простого к сложному) |
|---|---|---|
| Общая картина: два хоста, одна БД | [architecture.md](docs-ru/architecture.md) | [Program.cs](AscLocal.WebApi/Program.cs) WebApi (121 стр.), [Program.cs](AscLocal.Sync.Server/Program.cs) Sync.Server (89) |
| DI, времена жизни, сборка пайплайна | [architecture.md](docs-ru/architecture.md) | [DI.cs](AscLocal.Sync.Server/DI.cs) (122 — компактный и читаемый), затем [ServiceCollectionExtensions.cs](AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) (470: `AddCore` c. 89, `AddIOptionsInstances` c. 229), [ApplicationBuilderExtensions.cs](AscLocal.WebApi/Extensions/ApplicationBuilderExtensions.cs) |
| Простейшая связка Controller→Service→EF | [api-surface.md](docs-ru/api-surface.md) | [FluidTypesController.cs](AscLocal.WebApi/Controllers/FluidTypesController.cs) (50) + [FluidTypeService.cs](AscLocal.Core/Services/RefServices/FluidType/FluidTypeService.cs) (36) + [FluidTypeDto.cs](AscLocal.Core/Services/RefServices/FluidType/FluidTypeDto.cs) + [FluidTypeMapper.cs](AscLocal.Core/Models/Mapper/FluidTypeMapper.cs) |
| Базовые абстракции слоёв | [conventions.md](docs-ru/conventions.md) | [CustomControllerBase.cs](AscLocal.WebApi/Abstract/CustomControllerBase.cs), [AppServiceControllerBase.cs](AscLocal.WebApi/Abstract/AppServiceControllerBase.cs), [ServiceBase.cs](AscLocal/Services/ServiceBase.cs) |
| Ошибки без исключений (`OneOf`) | [conventions.md](docs-ru/conventions.md) | [AscLocal/Errors/](AscLocal/Errors/) (`ErrorBase`, `ErrorType`, `NotFoundError`, `ConflictError`, `ValidationError`), `result.Match(...)` в [ClusterController.cs](AscLocal.WebApi/Controllers/ClusterController.cs) |
| Эталонный CRUD + доступ по пользователю | [data-access-and-security.md](docs-ru/data-access-and-security.md), ADR [0004](docs-ru/adr/0004-filter-by-user.md) | [ClusterController.cs](AscLocal.WebApi/Controllers/ClusterController.cs) (105) + [ClusterService.cs](AscLocal.Core/Services/RefServices/Cluster/ClusterService.cs) (166) |
| `FilterByUser` и Identity | [data-access-and-security.md](docs-ru/data-access-and-security.md) | [IQueryableFiltersByUserExtesions.cs](AscLocal.Core/Extentions/IQueryableFiltersByUserExtesions.cs) (~13 перегрузок), [IUserAccessor.cs](AscLocal/Services/IUserAccessor.cs), [AspNetUserAccessor.cs](AscLocal.WebApi/Extensions/Identity/AspNetUserAccessor.cs), [AuthorizationPolicies.cs](AscLocal.Identity/Constants/AuthorizationPolicies.cs), [RoleNames.cs](AscLocal.Identity/Constants/RoleNames.cs), [IdentityInitializer.cs](AscLocal.WebApi/Extensions/Identity/IdentityInitializer.cs) |
| EF-модель, миграции, типы ID | [database-and-migrations.md](docs-ru/database-and-migrations.md), ADR [0002](docs-ru/adr/0002-two-migration-sets-one-database.md) · [0005](docs-ru/adr/0005-legacy-timestamp-behavior.md) · [0006](docs-ru/adr/0006-long-and-ulid-identifiers.md) | [ApplicationDbContext.cs](AscLocal.Core/Data/ApplicationDbContext.cs) (477), [Models/EntityConfigurations/](AscLocal.Core/Models/EntityConfigurations/) (32 файла), [main-schema.sql](AscLocal.Core/Migrations/Scripts/main-schema.sql) (4638 стр. — только выборочно) |
| Конфигурация из БД | [configuration.md](docs-ru/configuration.md), ADR [0003](docs-ru/adr/0003-configuration-from-database.md) | [EfConfigurationProvider.cs](AscLocal.Configuration.Shared/Services/EfConfigurationProvider.cs) (42), [EfConfigurationDefaults.cs](AscLocal.Configuration.Shared/Data/EfConfigurationDefaults.cs) (283), [EfConfigurationDbContext.cs](AscLocal.Configuration.Shared/Data/EfConfigurationDbContext.cs) |
| Options + валидация при старте | [configuration.md](docs-ru/configuration.md) | [ArchiveDataOptions.cs](AscLocal.Configuration.Shared/Options/AscLocal/ArchiveDataOptions.cs) + [ArchiveDataOptionsValidator.cs](AscLocal.Configuration.Shared/Options/AscLocal/Validators/ArchiveDataOptionsValidator.cs), [OptionsServiceBase.cs](AscLocal.Core/Services/Options/OptionsServiceBase.cs) |
| SignalR | [realtime-signalr.md](docs-ru/realtime-signalr.md) | [IDesktopHub.cs](AscLocal.Core/Hubs/DesktopHub/IDesktopHub.cs) (14) → [MainDesktopHub.cs](AscLocal.Core/Hubs/DesktopHub/MainDesktopHub.cs) (101) → [IDesktopHubSubStore.cs](AscLocal.Core/Hubs/DesktopHub/Subscribers/IDesktopHubSubStore.cs), [DevClientHub.cs](AscLocal.Core/Hubs/DevClientHub/DevClientHub.cs) (96) |
| Фон и расписания | [architecture.md](docs-ru/architecture.md) | [Jobs/Quartz.cs](AscLocal.Core/Jobs/Quartz.cs) (80), [TimeSendingJob.cs](AscLocal.Core/Jobs/SignalR/TimeSendingJob.cs) (38 — первый) |
| Горячий путь: кэши вместо БД | ADR [0001](docs-ru/adr/0001-caches-on-hot-path.md) | [DailyValuesCacheService.cs](AscLocal.Core/Services/Cache/DailyValuesCacheService.cs) (32 — первый), [CachedArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/CachedArchiveDataRetrievalService.cs) (142, декоратор) над [ArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/ArchiveDataRetrievalService.cs) (526), [LttbDownsampler.cs](AscLocal.Core/Services/Archive/LttbDownsampler.cs) (125) |
| `BackgroundService` / `IHostedService` | [synchronization.md](docs-ru/synchronization.md) | [AckSenderHostedService.cs](AscLocal.Sync.Server/Service/AckSenderHostedService.cs) (37 — первый), [SyncBatchDispatcherHostedService.cs](AscLocal.Sync.Server/Service/SyncBatchDispatcherHostedService.cs) (55) |
| Channels и бэкпрешер | [synchronization.md](docs-ru/synchronization.md) | [ProducerConsumerChannel.cs](AscLocal.Sync.Server/Channels/ProducerConsumerChannel.cs) (45) + `IChannelProducer` / `IChannelConsumer` |
| Протокол синхронизации | [synchronization.md](docs-ru/synchronization.md) (277 стр.) | [SyncHub.cs](AscLocal.Sync.Server/Realtime/SyncHub.cs) (58) → [BatchHandlerManager.cs](AscLocal.Sync.Server/Service/BatchHandlerManager.cs) (51) → [BatchHandler.cs](AscLocal.Sync.Server/Service/BatchHandler.cs) (153) → [MappingService.cs](AscLocal.Sync.Server/Service/MappingService.cs) (2129 — только `GetOrAddEntityReturningLocalIdentifierAsync`, c. 36), [SyncMessageBase.cs](AscLocal.Sync.Shared/Messages/SyncMessageBase.cs) (MessagePack `[Union]`) |
| Отчёты xlsx | [reports.md](docs-ru/reports.md) | [ReportController.cs](AscLocal.WebApi/Controllers/ReportController.cs) (49) + [DailyValuesReportService.cs](AscLocal.Core/Services/DailyValues/DailyValuesReportService.cs) (146) |
| Эксплуатация | [operations-and-deployment.md](docs-ru/operations-and-deployment.md), [troubleshooting.md](docs-ru/troubleshooting.md) | [.gitlab-ci.yml](.gitlab-ci.yml), [Dockerfile](AscLocal.WebApi/Dockerfile), [DevClientHealthCheck.cs](AscLocal.Core/Health/DevClientHealthCheck.cs) |
| Предметная область | [domain.md](docs-ru/domain.md), [GLOSSARY.md](GLOSSARY.md) | [Models/Entities/](AscLocal.Core/Models/Entities/) (47 сущностей) |

**Стек, который изучаем по факту:** `net8.0`, PostgreSQL 14+ (+ TimescaleDB), EF Core 8.0.29 +
Npgsql + `EFCore.NamingConventions` (snake_case), SignalR + MessagePack, Quartz 3.18.2, Serilog,
ASP.NET Core Identity, `OneOf`, `Ulid`, Swashbuckle, MiniExcel, `SonarAnalyzer.CSharp`.
Тестовых проектов в решении нет — xUnit отрабатываем на пет-проекте.

---

## 4. Восемь недель

Каждая неделя: читаем документацию проекта → разбираем конкретные файлы кода → воспроизводим
паттерн в пет-проекте `MiniVizor` → фиксируем в Obsidian. Критерий закрытия недели — всегда
проверяемое действие, а не «прочитал».

### Неделя 1 (19–25.10) — Инструменты и язык

**Окружение.** .NET SDK 9.0.200+ (решение в формате `.slnx`), JetBrains Rider (ближе к WebStorm по
шорткатам и рефакторингам, сильный анализ C#) или Visual Studio. PostgreSQL 14+ локально.
`dotnet build AscLocal.slnx`, затем `dotnet run --project AscLocal.WebApi --launch-profile "WebApi.DEVELOPMENT"`
и `http://localhost:5000/swagger`. Прочитать [getting-started.md](docs-ru/getting-started.md) и
[conventions.md](docs-ru/conventions.md).

**Язык.** Пробежать таблицу соответствий из раздела 1. Углубиться только в: value/reference-типы,
nullable reference types, `record` vs `class` vs `struct`, коллекции (`List`, `Dictionary`,
`IEnumerable`), LINQ и отложенное выполнение, `async`/`await`/`Task`/`CancellationToken`,
исключения, `IDisposable` и `using`.

**Из datavizor.** Обзорно [Program.cs](AscLocal.WebApi/Program.cs) и
[ServiceCollectionExtensions.cs](AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) — пока
без попытки понять всё. Прочитать [architecture.md](docs-ru/architecture.md).

**В MiniVizor.** Каркас решения: `MiniVizor.Core` + `MiniVizor.WebApi`, один контроллер-заглушка,
Swagger отдаёт 200. Git-репозиторий создан.

**Практика языка.** Трек C# на Exercism либо 20–30 простых задач — только чтобы набить руку
на синтаксисе, не больше 3 часов за неделю.

**Неделя закрыта, если:** `datavizor-server` собирается и запускается локально, я отправил запрос
из Swagger и получил ответ; поставил breakpoint в любом контроллере и прошёл дебаггером до
обращения к БД; MiniVizor запускается.

### Неделя 2 (26.10–01.11) — ASP.NET Core

**Темы.** Структура приложения и `Program.cs`. Контроллеры, маршрутизация, атрибуты, привязка
модели. **DI и времена жизни** (`Transient`/`Scoped`/`Singleton`, captive dependency) — главная тема
недели. Middleware pipeline и почему критичен порядок (`UseExceptionHandler`, `UseRouting`,
`UseAuthentication`, `UseAuthorization`). Конфигурация и паттерн Options. Serilog. OpenAPI.

**Из datavizor.** [DI.cs](AscLocal.Sync.Server/DI.cs) целиком (он компактный и с русскими
комментариями), затем `AddCore` и `AddIOptionsInstances` в
[ServiceCollectionExtensions.cs](AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs).
Базовые классы: [CustomControllerBase.cs](AscLocal.WebApi/Abstract/CustomControllerBase.cs),
[ServiceBase.cs](AscLocal/Services/ServiceBase.cs). Тройка FluidTypes целиком — контроллер, сервис,
DTO, маппер. Прочитать [api-surface.md](docs-ru/api-surface.md),
[configuration.md](docs-ru/configuration.md).

**В MiniVizor.** Первая связка `Controller → Service` с `OneOf<Dto, NotFound>`, DTO рядом с
сервисом, ручной маппинг extension-методом, класс Options с `IValidateOptions` и `ValidateOnStart()`.

**Неделя закрыта, если:** могу без подсказок объяснить, что произойдёт при инъекции `Scoped`
`DbContext` в `Singleton`-сервис, и показать в datavizor, где именно это могло бы случиться
(`Services/Cache/*`); в MiniVizor есть работающий эндпоинт с валидацией опций при старте.

### Неделя 3 (02–08.11) — Базы данных и EF Core

**SQL.** JOIN всех видов, GROUP BY и агрегаты, подзапросы, первичные и внешние ключи, ограничения,
индексы (B-tree, составные, покрывающие), транзакции и уровни изоляции (грязное/фантомное чтение),
`EXPLAIN ANALYZE`. Писать запросы руками к базе datavizor в режиме чтения.

**EF Core.** `DbContext`/`DbSet`, конфигурации сущностей, связи, change tracker, `AsNoTracking()`
для всех GET, N+1, `.Include()` против проекции в `.Select()`, миграции. Специфика этого проекта:
snake_case-именование, lazy-loading прокси (`virtual`-навигации),
`Npgsql.EnableLegacyTimestampBehavior = true` — см. ADR
[0005](docs-ru/adr/0005-legacy-timestamp-behavior.md).

**Из datavizor.** [database-and-migrations.md](docs-ru/database-and-migrations.md) целиком,
ADR [0002](docs-ru/adr/0002-two-migration-sets-one-database.md),
[0005](docs-ru/adr/0005-legacy-timestamp-behavior.md),
[0006](docs-ru/adr/0006-long-and-ulid-identifiers.md).
[ApplicationDbContext.cs](AscLocal.Core/Data/ApplicationDbContext.cs), 2–3 файла из
[EntityConfigurations/](AscLocal.Core/Models/EntityConfigurations/), последние 10–15 миграций в
[AscLocal.Core/Migrations/](AscLocal.Core/Migrations/) — что люди реально меняют в схеме.
Выборочно [main-schema.sql](AscLocal.Core/Migrations/Scripts/main-schema.sql).

**В MiniVizor.** PostgreSQL + EF Core со snake_case, 2–3 сущности со связями, миграции, выборка с
фильтром и пагинацией через проекцию в DTO. Специально воспроизвести N+1 и починить его.

**Неделя закрыта, если:** данные MiniVizor переживают перезапуск, схема управляется миграциями;
могу показать в профайлере/логах SQL разницу между `.Include()` и `.Select()`; объяснил, зачем
в datavizor два независимых набора миграций в одной БД.

### Неделя 4 (09–15.11) — Безопасность, доступ к данным, ошибки

**Темы.** ASP.NET Core Identity: пользователи, роли, claims, схемы аутентификации. Политики
авторизации. Разграничение доступа **по данным**, а не только политиками. `ProblemDetails` и
единообразная обработка ошибок. Валидация входных данных.

**Из datavizor.** [data-access-and-security.md](docs-ru/data-access-and-security.md) целиком и
ADR [0004](docs-ru/adr/0004-filter-by-user.md). Ключевой файл:
[IQueryableFiltersByUserExtesions.cs](AscLocal.Core/Extentions/IQueryableFiltersByUserExtesions.cs) —
~13 перегрузок `FilterByUser`, подмешивающих в `IQueryable` фильтр по иерархии «департамент →
месторождение → куст → скважина». Затем эталонная пара
[ClusterController.cs](AscLocal.WebApi/Controllers/ClusterController.cs) +
[ClusterService.cs](AscLocal.Core/Services/RefServices/Cluster/ClusterService.cs): полный CRUD,
`OneOf<Dto, NotFound, Error>`, `result.Match(...)`, `IUserAccessor` в конструкторе. Плюс
[AuthorizationPolicies.cs](AscLocal.Identity/Constants/AuthorizationPolicies.cs),
[RoleNames.cs](AscLocal.Identity/Constants/RoleNames.cs),
[IdentityInitializer.cs](AscLocal.WebApi/Extensions/Identity/IdentityInitializer.cs). Сложнее:
`UserAccessService` и `WellCardService`.

**В MiniVizor.** Identity + роли, свой аналог `FilterByUser` как extension над `IQueryable`,
единый формат ошибок через `ProblemDetails`, типы ошибок по образцу [AscLocal/Errors/](AscLocal/Errors/).

**Неделя закрыта, если:** в MiniVizor я сознательно сделал эндпоинт, отдающий чужие данные, и
закрыл его своим фильтром по пользователю; могу объяснить, что именно утечёт в datavizor, если
новая выборка по журналу скважины не пройдёт через `FilterByUser`.

### Неделя 5 (16–22.11) — Реальное время, фон, кэши

**Темы.** SignalR: хабы, типизированные клиенты (`Hub<IClient>`), группы против собственного
хранилища подписок, протоколы JSON и MessagePack. Quartz: задания и триггеры. `BackgroundService`
и `IHostedService`. `System.Threading.Channels` как producer/consumer. Singleton-кэши и
потокобезопасность (`ConcurrentDictionary`). `IMemoryCache`.

**Из datavizor.** [realtime-signalr.md](docs-ru/realtime-signalr.md) и
ADR [0001](docs-ru/adr/0001-caches-on-hot-path.md). Порядок:
[IDesktopHub.cs](AscLocal.Core/Hubs/DesktopHub/IDesktopHub.cs) →
[MainDesktopHub.cs](AscLocal.Core/Hubs/DesktopHub/MainDesktopHub.cs) →
[IDesktopHubSubStore.cs](AscLocal.Core/Hubs/DesktopHub/Subscribers/IDesktopHubSubStore.cs)
(подписки лежат не в группах, а в `ConcurrentDictionary` по `ConnectionId`) →
[Jobs/Quartz.cs](AscLocal.Core/Jobs/Quartz.cs) →
[TimeSendingJob.cs](AscLocal.Core/Jobs/SignalR/TimeSendingJob.cs) (рассылка раз в секунду) →
[DailyValuesCacheService.cs](AscLocal.Core/Services/Cache/DailyValuesCacheService.cs) →
[ProducerConsumerChannel.cs](AscLocal.Sync.Server/Channels/ProducerConsumerChannel.cs) →
[AckSenderHostedService.cs](AscLocal.Sync.Server/Service/AckSenderHostedService.cs).
Понять и записать главную архитектурную идею: **текущие значения приборов не читаются из БД,
а живут в singleton-кэшах, и Quartz-задания раз в секунду разливают их подписчикам хаба.**

**В MiniVizor.** SignalR-хаб с текущими значениями, singleton-кэш, Quartz-рассылка раз в секунду,
`BackgroundService`-генератор тестовой телеметрии, React-страница с живым графиком.

**Неделя закрыта, если:** в MiniVizor значение, сгенерированное фоновым сервисом, доезжает до
React без перезагрузки страницы; могу объяснить, почему datavizor не ходит в БД на каждый тик
и чем это платит (срок жизни кэша, потеря данных при рестарте).

### Неделя 6 (23–29.11) — Тесты и инфраструктура

**Темы.** xUnit: факты, теории, фикстуры. Моки: NSubstitute или Moq. Интеграционные тесты через
`WebApplicationFactory` и Testcontainers (поднятие PostgreSQL в контейнере на время тестов).
Docker и docker-compose. Переменные окружения и секреты. CI.

**Из datavizor.** [operations-and-deployment.md](docs-ru/operations-and-deployment.md) и
[troubleshooting.md](docs-ru/troubleshooting.md), [.gitlab-ci.yml](.gitlab-ci.yml),
[Dockerfile](AscLocal.WebApi/Dockerfile),
[DevClientHealthCheck.cs](AscLocal.Core/Health/DevClientHealthCheck.cs). Отдельно зафиксировать
в заметках, почему тестов в решении нет и чем они заменены (CI поднимает контейнер и проверяет,
что `/swagger/index.html` отдаёт 200) — это хороший честный ответ на собеседовании про тестовую
культуру и её отсутствие.

**В MiniVizor.** Юнит-тесты сервисов с моками, 2–3 интеграционных теста через
`WebApplicationFactory` + Testcontainers, docker-compose (API + PostgreSQL) поднимается одной
командой, CI на GitHub Actions (сборка + тесты), README с инструкцией запуска и схемой
архитектуры.

**Неделя закрыта, если:** сторонний человек по README клонирует MiniVizor, поднимает его одной
командой и видит зелёные тесты в CI.

### Неделя 7 (30.11–06.12) — Внутренности .NET и производительность

**Темы (ровно то, что спрашивают).** Стек и куча, boxing/unboxing, `string` и immutability.
Поколения GC, LOH, `IDisposable` и финализаторы. `async/await` как state machine, `Task` vs
`ValueTask`, дедлоки, `ConfigureAwait(false)` (в этом репо он обязателен в библиотечном коде).
Потокобезопасность: `lock`, `SemaphoreSlim`, `Concurrent`-коллекции. `IHttpClientFactory` и
почему нельзя `new HttpClient()` (исчерпание сокетов), устойчивость вызовов (retry, timeout).
Обзорно: распределённый кэш (Redis), брокеры сообщений.

**Из datavizor (живые примеры, а не теория).** Все шесть ADR подряд — это компактное изложение
архитектурных компромиссов проекта. Декоратор
[CachedArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/CachedArchiveDataRetrievalService.cs)
над [ArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/ArchiveDataRetrievalService.cs)
плюс [LttbDownsampler.cs](AscLocal.Core/Services/Archive/LttbDownsampler.cs) — пример оптимизации
горячего пути чтения (даунсэмплинг вместо отдачи миллиона точек). `InfiniteExponentialReconnectRetryPolicy`
и `SynchronizationClientHostedService` — реальная устойчивость сетевых вызовов.
Прочитать [troubleshooting.md](docs-ru/troubleshooting.md) ещё раз — это каталог типовых
production-проблем проекта.

**В MiniVizor.** Профилирование своего самого тяжёлого запроса, устранение найденных N+1,
`AsNoTracking()` везде в GET, индекс под реальный фильтр, замер до/после.

**Неделя закрыта, если:** в Obsidian есть заметки по всем темам недели с тегом `#собеседование`
и я проговариваю их вслух без подсказок; в MiniVizor есть зафиксированный замер «было/стало».

### Неделя 8 (07–13.12) — Сквозной пример и сборка результата

**Синхронизация как финальный разбор.** [synchronization.md](docs-ru/synchronization.md) целиком
(277 строк — самый объёмный документ), затем поток:
[SyncHub.cs](AscLocal.Sync.Server/Realtime/SyncHub.cs) →
[ProducerConsumerChannel.cs](AscLocal.Sync.Server/Channels/ProducerConsumerChannel.cs) →
[SyncBatchDispatcherHostedService.cs](AscLocal.Sync.Server/Service/SyncBatchDispatcherHostedService.cs) →
[BatchHandlerManager.cs](AscLocal.Sync.Server/Service/BatchHandlerManager.cs) →
[BatchHandler.cs](AscLocal.Sync.Server/Service/BatchHandler.cs) →
[MappingService.cs](AscLocal.Sync.Server/Service/MappingService.cs) (только точка входа
`GetOrAddEntityReturningLocalIdentifierAsync`, c. 36) →
[AckSenderHostedService.cs](AscLocal.Sync.Server/Service/AckSenderHostedService.cs).
Контракт: [SyncMessageBase.cs](AscLocal.Sync.Shared/Messages/SyncMessageBase.cs) с MessagePack
`[Union]` и 32 типа сообщений. Здесь собираются вместе все темы курса: хабы, Channels,
hosted services, EF, идентификаторы `long`/`Ulid`, идемпотентность.

**Закрытие пробелов.** Прогнать `00-Карта/Открытые вопросы.md` — всё, что осталось непонятым за
7 недель, закрыть или явно признать отложенным. Прогнать чек-лист готовности из раздела 8.

**В MiniVizor.** Финальный проход: тесты зелёные, docker-compose поднимается одной командой,
README дописан, архитектурная схема нарисована.

**Неделя закрыта, если:** могу на доске нарисовать путь данных в datavizor от прибора до экрана
десктоп-клиента и отдельно — от локальной установки до сервера синхронизации; чек-лист раздела 8
закрыт не менее чем на 80%.

---

## 5. Пет-проект MiniVizor

Один проект на все 8 недель, не пять учебных приложений. Отдельный репозиторий вне рабочего.
Домен сознательно упрощённый и близкий к datavizor: объекты (аналог скважин), каналы телеметрии,
значения каналов, суточные сводки. Это даёт двойную отдачу — каждая неделя одновременно
продвигает портфолио и делает рабочий код понятнее, потому что паттерны те же.

Итоговый состав к неделе 8:

- `net8.0`, PostgreSQL + EF Core + миграции, snake_case-именование;
- `Controller → Service → EF` с `OneOf`-ошибками и `ProblemDetails`, DTO рядом с сервисом,
  ручной маппинг extension-методами — сознательно повторяет соглашения datavizor;
- Identity + роли + фильтрация выборок по правам пользователя (аналог `FilterByUser`);
- SignalR-хаб + singleton-кэш + Quartz-рассылка раз в секунду;
- `BackgroundService`-генератор телеметрии;
- xUnit + `WebApplicationFactory` + Testcontainers;
- React + TypeScript фронт: список, фильтры, пагинация, живой график, состояния загрузки и ошибок;
- docker-compose, CI, README со схемой архитектуры.

Чего **не** добавляем, несмотря на соблазн: микросервисы, Kubernetes, Kafka, сложный CQRS,
MediatR, глубокий DDD, много архитектурных паттернов. При восьминедельном горизонте это плохой
обмен времени на практическую готовность. Отдельно учесть: MediatR, AutoMapper и MassTransit
перешли на коммерческие лицензии — знать, что они есть в легаси, но в новый код не тащить.

## 6. Ежедневный ритм (3–4 часа)

| Блок | Время | Что именно |
|---|---|---|
| Код | 90 мин | конкретная функция MiniVizor — не чтение, а написание |
| Разбор datavizor | 45 мин | один файл или один документ из `docs-ru/`, с заметкой по шаблону «Разбор файла» |
| SQL или внутренности .NET | 30 мин | задачи на SQL либо тема из недели 7, проговаривание вслух |
| Заметки | 15 мин | дневник, пополнение `Открытые вопросы`, теги `#собеседование` |

Правила:

- Документацию читаем **только под текущую задачу**, не «от корки до корки».
- AI-инструменты — ускоритель: объяснить ошибку компиляции, отревьюить код, придумать тестовые
  сценарии, провести mock-интервью. Но принимать решение, не разобравшись, почему оно работает,
  нельзя: на интервью и в реальном проекте нужно уметь самому изменить код и диагностировать сбой.
- Непонятое не копим в голове — сразу в `00-Карта/Открытые вопросы.md`, оттуда либо в заметку,
  либо в `10-Проект-datavizor/Вопросы к команде.md`.

## 7. Где всё хранится: Obsidian

Vault: `c:\MyProjecs\obsidian\obsidian\`. Весь курс — в одной папке верхнего уровня
`Обучение .NET\`, остальные заметки vault не затрагиваются.

```
Обучение .NET\
  00-Карта\
    Карта обучения.md        точка входа, граф ссылок на все разделы
    PLAN.md                  копия этого плана
    Трекер недель.md         8 строк, чек-боксы, фактические часы
    Дневник.md               ежедневные записи
    Открытые вопросы.md      очередь непонятого
  10-Проект-datavizor\       обзор, путь запроса, разборы файлов, вопросы к команде
  20-Язык-C#\                типы и память, LINQ, async, исключения, IDisposable
  30-ASP.NET-Core\           DI и времена жизни, middleware, Options, Identity, ProblemDetails
  40-БД-EF-PostgreSQL\       SQL, индексы, транзакции, EF Core, миграции, N+1
  50-Realtime-и-фон\         SignalR, Quartz, BackgroundService, кэши, Channels
  60-Тесты-и-инфра\          xUnit, моки, Testcontainers, Docker, CI
  70-Внутренности-dotnet\    GC, boxing, state machine async, ValueTask, потокобезопасность
  80-Пет-проект-MiniVizor\   решения, журнал, отличия от datavizor
  99-Шаблоны\                Разбор файла, Тема, День
```

Соглашения:

- Одна заметка — одна тема. Имя — существительное на русском (`Времена жизни сервисов в DI.md`).
- Связи — `[[wiki-ссылки]]`; теги — `#c-sharp #ef-core #signalr #собеседование #datavizor`.
- Тег `#собеседование` на всё, что встречается в типовых вопросах, — потом фильтруется в один
  список для повторения.
- Заметка «Разбор файла» обязательно содержит путь в репозитории, зачем файл существует,
  3–5 новых для меня конструкций и что осталось непонятным.
- Термины домена не переписываем — ссылаемся на [GLOSSARY.md](GLOSSARY.md) в репозитории.

## 8. Чек-лист готовности

Проверяем не «прочитал», а «могу объяснить и могу сделать». Прогон — в неделю 8, частичный — в
конце недель 4 и 6.

**Язык и платформа**

- [ ] Объясню разницу значимых и ссылочных типов и что при этом происходит со стеком и кучей
- [ ] Объясню boxing/unboxing и приведу пример, где он случается незаметно
- [ ] Объясню поколения GC, LOH и зачем нужен `IDisposable`
- [ ] Объясню, чем `async/await` в .NET отличается от event loop в JS
- [ ] Объясню `Task` vs `ValueTask` и зачем `ConfigureAwait(false)` в библиотечном коде
- [ ] Напишу потокобезопасный доступ к общему состоянию и объясню выбор примитива

**ASP.NET Core**

- [ ] Объясню `Transient`/`Scoped`/`Singleton` и что ломает captive dependency
- [ ] Объясню, почему порядок middleware критичен, и напишу свой middleware
- [ ] Объясню паттерн Options и валидацию конфигурации при старте
- [ ] Объясню, как в datavizor конфигурация приходит из БД и что будет с новой опцией,
      не добавленной в `EfConfigurationDefaults`

**БД и EF Core**

- [ ] Напишу запрос с JOIN, GROUP BY и подзапросом без подсказок
- [ ] Объясню индексы, прочитаю план запроса, назову причину медленного запроса
- [ ] Объясню уровни изоляции транзакций и какие проблемы каждый решает
- [ ] Объясню `IEnumerable` vs `IQueryable` и отложенное выполнение
- [ ] Покажу N+1 в логах SQL и починю его двумя способами
- [ ] Добавлю миграцию и объясню, как она попадает на прод в этом проекте

**Безопасность**

- [ ] Объясню разницу аутентификации и авторизации, роли и политики
- [ ] Объясню, зачем нужен `FilterByUser` и что утечёт без него
- [ ] Реализую разграничение доступа по данным поверх `IQueryable`

**Реальное время и фон**

- [ ] Напишу SignalR-хаб с типизированным клиентом
- [ ] Объясню, почему подписки в datavizor хранятся не в группах
- [ ] Напишу `BackgroundService` и объясню его жизненный цикл
- [ ] Объясню producer/consumer на `Channel` и что такое бэкпрешер

**Качество и эксплуатация**

- [ ] Напишу юнит-тест с моком и интеграционный тест через `WebApplicationFactory`
- [ ] Соберу приложение в Docker и подниму его с БД одной командой
- [ ] Настрою CI со сборкой и тестами

**Проект**

- [ ] Нарисую путь данных datavizor от прибора до экрана десктоп-клиента
- [ ] Нарисую поток синхронизации и объясню роль `MappingService`
- [ ] Объясню архитектуру MiniVizor и внесу в него небольшое изменение на месте

## 9. Ресурсы (минимально достаточный набор)

**Внутренние — приоритет.** [docs-ru/](docs-ru/) (23 документа, порядок чтения в
[docs-ru/README.md](docs-ru/README.md)), [GLOSSARY.md](GLOSSARY.md), шесть ADR в
[docs-ru/adr/](docs-ru/adr/), сам код. Лучший источник — реальный репозиторий с реальными
инженерными стандартами.

**Внешние.**

- Microsoft Learn: официальные пути по C#, ASP.NET Core, EF Core — бесплатно и актуально.
  Читать выборочно под задачу.
- Джеффри Рихтер, «CLR via C#» — **не целиком**: только главы про типы, память, GC и потоки
  (для недели 7).
- «C# in a Nutshell» — как справочник, не как курс.
- YouTube: Nick Chapsas (современный .NET, производительность), Milan Jovanović
  (архитектура, EF Core) — короткие практические разборы.
- Exercism, трек C# — только неделя 1, для набивания руки на синтаксисе.

Чего в этом списке сознательно нет: многочасовых видеокурсов «с нуля». При 8 неделях и
8 годах инженерного опыта это худший обмен времени на результат.
