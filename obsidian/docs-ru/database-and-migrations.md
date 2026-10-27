# База данных, модель предметной области и миграции

Эта страница о том, как устроена БД проекта. Здесь — какие в ней сущности, почему идентификаторы
двух видов и как менять схему миграциями.

Читайте её перед первой правкой EF-модели и перед накатом схемы на прод.

## Коротко для новичка

- В одной БД PostgreSQL живут два `DbContext` (класса EF Core для чтения и записи таблиц) с **независимыми** историями миграций: `ApplicationDbContext` (домен и Identity) и `EfConfigurationDbContext` (только конфигурация).
- Миграция — класс с изменениями схемы, EF превращает его в SQL. Стартовый проект для `dotnet ef` — всегда `AscLocal.WebApi`.
- Создать миграцию мало: SQL-скрипт в `Migrations/Scripts/` нужно переэкспортировать в том же изменении.
- Прод накатывается скриптами, а не `dotnet ef database update`. Порядок: `config-schema.sql` → `main-schema.sql` → `timescaledb.sql`.
- `main-schema.sql` сейчас отстаёт на две миграции. Накат трёх скриптов на свежую БД даёт неполную схему.
- В Development миграции применяет только WebApi. `AscLocal.Sync.Server` не мигрирует ни в каком окружении.
- Идентификаторы: справочники и журнал — `long`, карточки скважин и синхронизация — `Ulid` (26 символов строкой).
- Навигации обязаны быть `virtual`, иначе lazy loading (автоподгрузка связанных сущностей) молча не работает.

## Два DbContext, одна БД

| Контекст | Проект | Что покрывает |
|---|---|---|
| [ApplicationDbContext](../AscLocal.Core/Data/ApplicationDbContext.cs) | `AscLocal.Core` | всю предметную область **и** таблицы Identity (наследуется от `IdentityCustomDbContext`) |
| [EfConfigurationDbContext](../AscLocal.Configuration.Shared/Data/EfConfigurationDbContext.cs) | `AscLocal.Configuration.Shared` | только `configuration.configuration_values` |

```mermaid
graph TB
    subgraph PG["одна БД PostgreSQL"]
        direction LR
        T1[("таблицы предметной области<br/>+ таблицы Identity")]
        T2[("configuration.configuration_values")]
        H1[("__EFMigrationsHistory<br/>42 миграции")]
        H2[("своя история<br/>7 миграций")]
    end

    AC["<b>ApplicationDbContext</b><br/>AscLocal.Core<br/>Ignore&lt;ConfigurationValue&gt;()"]
    EC["<b>EfConfigurationDbContext</b><br/>AscLocal.Configuration.Shared"]

    API["WebApi: читает конфигурацию ДО build,<br/>затем работает с доменом"]
    SRV["Sync.Server: только домен,<br/>EfConfigurationDbContext не регистрирует"]

    AC --> T1
    AC --> H1
    EC --> T2
    EC --> H2
    API --> AC
    API --> EC
    SRV --> AC
```

> **Простыми словами.** База одна, но «хозяев» схемы два. Каждый ведёт свою историю миграций и
> не знает о чужой.

Они живут в **одной** БД PostgreSQL, но имеют **независимые истории миграций**. Поэтому в
`ApplicationDbContext.OnModelCreating` есть `modelBuilder.Ignore<ConfigurationValue>()`: эта
строка убирает сущность конфигурации из модели домена. А в `Migrations/Scripts/` лежит отдельный
скрипт схемы на каждый контекст: `main-schema.sql` и `config-schema.sql`. Третий файл,
`timescaledb.sql`, написан вручную, а не экспортирован — см. [TimescaleDB](#timescaledb).

Оба зарегистрированы с одинаковой настройкой провайдера — Npgsql, lazy-loading прокси,
именование snake_case:

```csharp
options.UseLazyLoadingProxies()
       .UseNpgsql(connectionString)
       .UseSnakeCaseNamingConvention();
```

Следствия, с которыми вы столкнётесь сразу:

- **Навигационные свойства должны быть `virtual`**, иначе lazy loading молча не работает.
- Имена таблиц и колонок в SQL — snake_case, а в C# — PascalCase. В сыром SQL используйте
  имена в snake_case (`channels_values`, `listcode_id`).
- `AppContext.SetSwitch("Npgsql.EnableLegacyTimestampBehavior", true)` устанавливается в обоих
  хостах, в конструкторе `ApplicationDbContext` и в диспетчере синхронизации. Почти все колонки —
  `timestamp without time zone`, а значения `DateTime` трактуются как локальные/неуказанные.
  Никогда не рассчитывайте, что преобразование в UTC произойдёт само.
- В конструкторе `EfConfigurationDbContext` такой строки нет. Она ему не нужна: таблица
  конфигурации хранит только строки.
- Обоснование записано в
  [adr/0005-legacy-timestamp-behavior.md](adr/0005-legacy-timestamp-behavior.md).

## Модель предметной области

`ApplicationDbContext` группирует свои `DbSet` так, как на самом деле поделена предметная
область:

| Область | Сущности |
|---|---|
| Инфраструктура синхронизации | `Mappings`, `Traces` (`UniqueTrace`), `RefEntityTypes`, `Pointers` |
| Прибор и телеметрия | `Listcode`, `Channels`, `ChannelDescriptors`, `ChannelsValues`, `ChannelsValuesNew`, `DevicesSetpoints`, `DrillingOperationValues`, `DailyParamValues`, `DeviceUsages` |
| Состояние пользователя | `ChannelPositions`, `DailyParamPositions`, `UserPreferences`, `PublicClientConfigurations`, `PrivateClientConfigurations` |
| Справочные данные | `RefDevice`, `RefDepartments`, `RefBrigades`, `RefFields`, `RefClusters`, `RefWells`, `RefBHAComponentTypes`, `RefFluidTypes`, `RefWellWorkStatuses`, `DrillingOperations`, `RefWorkModeOperations`, `AutodrillingStatuses`, `DevicesSetpointsTypes`, `DailyParams` |
| Журнал скважины / карточка скважины | `WellCards`, `Stages`, `DailyActivities`, `DailyGeneralInformation`, `Engineers`, `EngineerInStage`, `BHAComponentInfos`, `FluidInfos`, `MeasurementRows`, `PlanRows`, `WellCardWorks`, `WellWorkOperations` |

`DbSet` для отчётов нет — отчёты генерируются по запросу в файлы xlsx.

### Иерархия справочников

```mermaid
erDiagram
    RefDepartment ||--o{ RefDepartment : "ParentDepartmentId — самоссылка"
    RefDepartment ||--o{ RefBrigade : "DepartmentId"
    RefDepartment ||--o{ RefField : "DepartmentId"
    RefField ||--o{ RefCluster : "FieldId"
    RefCluster ||--o{ RefWell : "ClusterId"
    RefField ||--o{ RefWell : "FieldId (денормализация)"

    RefDepartment {
        long Id PK "засеян Id=1 — пустое подразделение"
    }
    RefBrigade {
        long Id PK
        long DepartmentId FK
    }
    RefField {
        long Id PK
        long DepartmentId FK
    }
    RefCluster {
        long Id PK
        long FieldId FK
    }
    RefWell {
        long Id PK
        long ClusterId FK
        long FieldId FK "денормализовано"
        double Lat
        double Lng
    }
```

`RefDepartment` засеян записью `Id = 1` («пустое подразделение»). Денормализованный
`RefWell.FieldId` существует затем, чтобы построчная фильтрация доходила до департамента без
соединения через куст — см.
[data-access-and-security.md](data-access-and-security.md#иерархия-и-привязки).

### Агрегат `WellCard`

[WellCard.cs](../AscLocal.Core/Models/Entities/WellCard.cs) — точка соединения всего журнала.
У неё есть:

- внешние ключи на `RefWellWorkStatus`, `RefBrigade`, `RefField`, `RefCluster`, `RefWell`;
- дочерние `Stages` / `MeasurementRows` / `PlanRows`;
- необязательная связь 1:1 `WellCardWorks`;
- привязки доступа пользователей;
- `TraceId` → `UniqueTrace`, указывающий установку, откуда пришла карточка.

```mermaid
erDiagram
    WellCard ||--o{ Stage : "WellCardId (Ulid)"
    WellCard ||--o{ MeasurementRow : "WellCardId (Ulid)"
    WellCard ||--o{ PlanRow : "WellCardId (Ulid)"
    WellCard ||--o| WellWorks : "1:1, PK = WellCardId"
    WellWorks ||--o{ WellWorkOperation : "WellCardWorksSummaryId"
    Stage ||--o{ DailyActivity : "StageId"
    Stage ||--o{ DailyGeneralInformation : "StageId"
    Stage ||--o{ BHAComponentInfo : "StageId"
    Stage ||--o{ FluidInfo : "StageId"
    Stage ||--o{ EngineerInStage : "StageId"
    Engineer ||--o{ EngineerInStage : "EngineerId"
    RefWell ||--o{ WellCard : "WellId"
    RefBrigade ||--o{ WellCard : "BrigadeId"
    UniqueTrace ||--o{ WellCard : "TraceId"

    WellCard {
        Ulid Id PK "= Ulid.NewUlid(), ValueGeneratedNever, max 26"
        long RefWellWorkStatusId FK
        long BrigadeId FK
        long FieldId FK
        long ClusterId FK
        long WellId FK
        long TraceId FK "откуда пришла карточка"
    }
    Stage {
        long Id PK
        Ulid WellCardId FK
    }
    WellWorks {
        Ulid WellCardId PK "собственного Id нет"
    }
    WellWorkOperation {
        long Id PK
        Ulid WellCardWorksSummaryId FK
    }
```

Помимо `UserWellCards` (привязка `UserWellCardReadAccess`, которую читает `FilterByUser`),
у `WellCard` есть ещё прямая навигация `ICollection<User> Users`. Ни один из фильтров доступа её
не использует. Считайте её унаследованной, пока не доказано обратное.

### Три таблицы привязок доступа — без `DbSet`

Привязки пользователя к данным живут в трёх связующих сущностях. Ни одна из них **не объявлена
как `DbSet`**: добраться до них можно только через навигации. Поиск по `ApplicationDbContext` их
не найдёт, хотя именно они определяют, что увидит пользователь.

| Сущность | Поля | Навигация, через которую доступна |
|---|---|---|
| `UserDeparmentReadAccess` (опечатка в имени) | `long UserId`, `long DeparmentId` (опечатка) | `RefDepartment.UserDeparments` |
| `UserBrigadeReadAccess` | `long UserId`, `long BrigadeId` | `RefBrigade.UserBrigades` |
| `UserWellCardReadAccess` | `long UserId`, `Ulid WellCardId` | `WellCard.UserWellCards` |

Собственных привязок у месторождения, куста и скважины нет: до них доступ доходит транзитивно
через департамент. Подробнее — в
[data-access-and-security.md](data-access-and-security.md#построчное-сужение-filterbyuser).

### Конфигурация сущностей и начальные данные

32 класса `IEntityTypeConfiguration<T>` лежат в
[Models/EntityConfigurations](../AscLocal.Core/Models/EntityConfigurations) и применяются разом
через `ApplyConfigurationsFromAssembly`. Такой класс описывает одну сущность: ключи, индексы,
длины, связи.

Немало настроек осталось прямо в `OnModelCreating`. Прочитайте его, прежде чем решать, что
сущность не настроена. Там живут:

- identity-колонки (значение `Id` генерирует сама БД, `GENERATED ALWAYS AS IDENTITY`);
- альтернативный ключ `Channel` `(Code, Num)` плюс значения по умолчанию и длины
  `Channel.Measure` и `Channel.Symbol`;
- уникальный индекс `ChannelValue` `(ListcodeId, DateTime)`;
- составной первичный ключ `ChannelValueNew` `(ListcodeId, DateTime)`;
- необязательные колонки `TraceId` у `DailyParamValue` / `DevicesSetpoints` /
  `DrillingOperationValue`;
- `DailyParamValue.Date`, отображённая на `date`;
- `OnDelete(Restrict)` для `DevicesSetpoints`, `ChannelValue` и `DrillingOperationValue`.

`CreateData(modelBuilder)` засевает справочные данные, без которых приложение работать не может:
22 канала телеметрии, 19 буровых операций (с цветами по умолчанию), 12 операций режима работы,
3 статуса автобурения, 3 дескриптора каналов по умолчанию, 38 суточных параметров, 3 статуса
работ по скважине, 1 тип бурового раствора, 12 типов компонентов КНБК, 4 типа уставок,
«пустое подразделение» и строки `RefEntityType`, получаемые рефлексией из перечисления
`EntityTypes`.

Перечисление `EntityTypes` находится в
[Models/Entities/RefEntityType.cs](../AscLocal.Core/Models/Entities/RefEntityType.cs), **а не** в
`Models/Enums.cs`. В `Models/Enums.cs` лежат `RefWellWorkStatusEnum`, `ChannelCodeEnum`,
`WorkModeEnum`, `DrillingOperationEnum` и `DailyParamEnum`.

Поскольку идентификаторы справочников засеяны фиксированными значениями, несколько из них
одновременно служат значениями перечислений (`RefWellWorkStatusEnum`, `WorkModeEnum`,
`EntityTypes`). Не перенумеровывайте их.

## Идентификаторы: `long` против `Ulid`

| Стратегия | Где используется | Зачем |
|---|---|---|
| `long`, PostgreSQL `GENERATED ALWAYS AS IDENTITY` | справочники, телеметрия, дочерние сущности журнала | компактно, дёшево индексировать, генерирует БД |
| `Ulid`, хранится как строка из 26 символов | `WellCard.Id` и внешние ключи, которые на него ссылаются: `Stage.WellCardId`, `MeasurementRow.WellCardId`, `PlanRow.WellCardId`, `WellWorks.WellCardId` (он же ключ этой сущности — собственного `Id` у `WellWorks` нет), `UserWellCardReadAccess.WellCardId` и, на шаг дальше, `WellWorkOperation.WellCardWorksSummaryId` → `WellWorks`; а также `Mapping.LocalUlid`/`GlobalUlid` и `Pointer.LastProcessedUlid` | карточки скважин создаются **офлайн на буровой** и синхронизируются позже; идентификатор, выданный клиентом, не может столкнуться между установками |

`Ulid` — идентификатор из 26 символов, который сортируется по времени. В проекте он хранится
строкой, поэтому в SQL с ним работают как с обычной строкой.

Обратите внимание: дочерние сущности журнала сохраняют собственный `Id` типа `long`. `Stage`,
`MeasurementRow`, `PlanRow` и `WellWorkOperation` — это сущности с ключом `long` и внешним ключом
`Ulid`, а не сущности с ключом `Ulid`.

Хранение Ulid настроено один раз в `ConfigureConventions`:
`.Properties<Ulid>().HaveConversion<UlidToStringConverter>()`. Именно эта строка превращает
каждое свойство `Ulid` в строковую колонку.

Уточнения по отдельным сущностям применены непоследовательно:

- `WellCardConfiguration` задаёт и `ValueGeneratedNever()`, и `HasMaxLength(26)`;
- `StageConfiguration` — только `HasMaxLength(26)`;
- `UniqueTraceConfiguration` — только `ValueGeneratedNever()`;
- конфигурации `MeasurementRow`, `PlanRow`, `WellCardWorks` и `WellWorkOperation` не задают ни
  того, ни другого — эти колонки получают значения по умолчанию из соглашения;
- у `UserWellCardReadAccess` класса конфигурации нет вовсе.

Кто на самом деле выдаёт идентификатор карточке: сама сущность. `WellCard.Id` объявлен с
инициализатором `= Ulid.NewUlid()`, то есть значение появляется в момент создания объекта в C#.
`ValueGeneratedNever()` лишь запрещает БД его перебивать. Поэтому карточка имеет идентификатор
ещё до `SaveChanges` — на этом и держится офлайновое создание на кусте.

По сети Ulid идёт через `UlidMessagePackResolver` и объявляется Swagger как `string`
(`MapType<Ulid>` в `Program.cs`). Само решение записано в
[adr/0006-long-and-ulid-identifiers.md](adr/0006-long-and-ulid-identifiers.md).

## TimescaleDB

Значения каналов — временные ряды. При наличии расширения они хранятся в гипертаблицах.
Гипертаблица — таблица, которую TimescaleDB делит на части по времени.

Миграция
[20260924070739_ChannelsValuesNew_Duplicate.cs](../AscLocal.Core/Migrations) проверяет
`extname = 'timescaledb'` перед вызовом `create_hypertable(...)` для `channels_values_new`.
Диапазон — 1 день, включено колоночное хранение, `segmentby = 'listcode_id'`, плюс политика
колоночного хранения через сутки.

Написанный вручную
[Migrations/Scripts/timescaledb.sql](../AscLocal.Core/Migrations/Scripts/timescaledb.sql) — 45
строк — делает аналогичное для `channels_values`:

- создаёт расширение;
- переключает ключ таблицы на `(listcode_id, date_time)`;
- вызывает `create_hypertable` с диапазоном в 1 день;
- добавляет хэш-измерение на 4 части по `listcode_id`;
- включает колоночное хранение с `segmentby = 'listcode_id'`;
- задаёт политику колоночного хранения через три дня.

Две вещи, которые нужно знать:

- он защищён проверкой `__EFMigrationsHistory` по идентификатору `20260430120000_TimeScaleDb`;
- при успехе **сам вставляет эту строку в `__EFMigrationsHistory`** — идентификатор миграции,
  за которым нет класса миграции.

Благодаря этому повторный запуск скрипта остаётся пустой операцией. Но это же значит, что
удалить эту строку — единственный способ заставить скрипт выполниться снова.

Массовая вставка значений каналов полностью обходит EF — см.
[synchronization.md](synchronization.md#массовые-пути).

## Работа с миграциями

Стартовый проект — **всегда** `AscLocal.WebApi`. В нём строка подключения и манифест
инструментов, который фиксирует `dotnet-ef` 8.0.8.

Восстановите инструменты один раз. Обратите внимание на флаг: манифест лежит не в корне
репозитория и помечен `"isRoot": true`, а поиск манифеста идёт *вверх* по каталогам. Поэтому
голый `dotnet tool restore` из корня ничего не находит.

Передайте манифест явно (`--configfile` — это NuGet.config, а не манифест) или выполните команду
из каталога `AscLocal.WebApi`:

```bash
dotnet tool restore --tool-manifest AscLocal.WebApi/.config/dotnet-tools.json
```

Оба контекста также содержат design-time фабрику
(`ApplicationDbContextDesignTimeFactory`, `EfConfigurationDbContextDesignTimeFactory`). Это
класс, который `dotnet ef` использует, чтобы создать контекст без запуска хоста. Фабрика читает
`appsettings.json` с `optional: false` из `AppContext.BaseDirectory` — каталога **выходных файлов
сборки**, а не каталога проекта — и берёт `ConnectionStrings:DefaultConnection` из конфигурации
стартового проекта.

Поэтому `dotnet ef` работает без запущенного хоста. И поэтому неверная строка подключения в
`AscLocal.WebApi/appsettings.Development.json` ломает команды миграций, а не приложение. Если
`dotnet ef` падает с «appsettings.json not found», сначала соберите проект.

### Миграции предметной области (`ApplicationDbContext`)

```bash
dotnet ef migrations add <Name> -p ./AscLocal.Core -s ./AscLocal.WebApi -c ApplicationDbContext

dotnet ef migrations script --idempotent -p ./AscLocal.Core -s ./AscLocal.WebApi \
  -c ApplicationDbContext -o ./AscLocal.Core/Migrations/Scripts/main-schema.sql
```

### Миграции конфигурации (`EfConfigurationDbContext`)

```bash
dotnet ef migrations add <Name> -p ./AscLocal.Configuration.Shared -s ./AscLocal.WebApi \
  -c EfConfigurationDbContext

dotnet ef migrations script --idempotent -p ./AscLocal.Configuration.Shared -s ./AscLocal.WebApi \
  -c EfConfigurationDbContext -o ./AscLocal.Core/Migrations/Scripts/config-schema.sql
```

> **Осторожно. Переэкспортируйте SQL-скрипт в том же изменении, что и миграцию.**
>
> Прод накатывается скриптами, а не `dotnet ef database update`. Поэтому миграция без
> обновлённого скрипта — это миграция, которая никогда не попадёт в прод. Для этого в
> репозитории есть субагент,
> [.claude/agents/ef-migrations.md](../.claude/agents/ef-migrations.md).

> ⚠️ **Сейчас это правило нарушено: `main-schema.sql` отстаёт от миграций.** В скрипте история
> доведена до `20260903120630_Update_ChannelValuesChartsVisualSettings_Schema`, а в
> `AscLocal.Core/Migrations` есть ещё две более поздние миграции:
>
> | Миграция | Что в ней | Чего не будет в схеме, накатанной скриптом |
> |---|---|---|
> | `20260924070739_ChannelsValuesNew_Duplicate` | `create_hypertable` для `channels_values_new` | гипертаблицы новых значений каналов |
> | `20260928070700_Remove_ChartsConfs_Tables_And_Add_ClientConfs_Tables` | таблицы `*_client_configurations` | таблиц, на которых держится весь `ClientConfigurationController` |
>
> Практическое следствие: **накат трёх скриптов на свежую БД сейчас даёт неполную схему.** Пока
> скрипт не переэкспортирован, после наката нужно догнать схему через
> `dotnet ef database update` или переэкспортировать `main-schema.sql` командой выше.
> `config-schema.sql` при этом актуален — в нём все 7 миграций контекста конфигурации.

Раскладка: в [AscLocal.Core/Migrations](../AscLocal.Core/Migrations) лежат 42 миграции
(`20240829105526_InitialCreate` →
`20260928070700_Remove_ChartsConfs_Tables_And_Add_ClientConfs_Tables`, то есть август 2024 →
сентябрь 2026) и снимок модели. Имя — это префикс-временная метка EF и далее либо PascalCase,
либо стиль «подчёркивание-глагол» (`Add_NavProps`,
`Remove_ChartsConfs_Tables_And_Add_ClientConfs_Tables`).

В `AscLocal.Configuration.Shared/Migrations` лежат 7 миграций и собственный снимок. Все они —
изменения значений конфигурации по умолчанию.

## Накат в прод

В **Development** `ApplyMigraions()` вызывает `Database.Migrate()` для обоих контекстов при
старте: сначала `EfConfigurationDbContext`, затем `ApplicationDbContext`.

Это происходит **только в хосте WebApi**. `AscLocal.Sync.Server` не применяет миграции ни в каком
окружении и регистрирует лишь `ApplicationDbContext`, так что контекст конфигурации там вообще
недоступен. Поэтому сервер синхронизации ожидает БД, которую какой-то другой процесс уже привёл
к актуальному состоянию.

В остальных окружениях *миграции* автоматически не применяются, но утверждение «схему ничто не
трогает» было бы слишком сильным. `IdentityInitializer.InitIdentityDbData()` выполняется при
**каждом** старте в **любом** окружении и внутри вызывает `EnsureCreatedAsync()`.

Для пустой БД вне Development это создаёт схему из текущей модели без истории миграций, которая
затем конфликтует с SQL-скриптами. Поэтому накатывайте скрипты на свежую БД **до** первого
запуска.

Идемпотентный скрипт — тот, который можно запускать повторно без последствий. Идемпотентные
скрипты из [AscLocal.Core/Migrations/Scripts](../AscLocal.Core/Migrations/Scripts) применяются в
таком порядке:

1. `config-schema.sql` — таблица конфигурации и её засеянные значения по умолчанию.
2. `main-schema.sql` — схема предметной области и справочные данные.
3. `timescaledb.sql` — гипертаблицы, только там, где доступно расширение TimescaleDB.

```mermaid
graph LR
    A["dotnet ef migrations add &lt;Name&gt;<br/>→ класс миграции в репозитории"]
    B["dotnet ef migrations script --idempotent<br/>→ переэкспорт SQL-скрипта"]
    C{"какое<br/>окружение?"}
    D["Development:<br/>ApplyMigraions() при старте WebApi<br/>Database.Migrate() для обоих контекстов"]
    E["прод:<br/>1. config-schema.sql<br/>2. main-schema.sql<br/>3. timescaledb.sql"]
    F[("БД")]
    X(["шаг B пропущен →<br/>миграция в прод не попадёт"])

    A --> B --> C
    C -- Development --> D --> F
    C -- прод --> E --> F
    A -.-> X

    style X fill:#f8d7da,stroke:#b22222
    style B fill:#d4edda,stroke:#2e8b57
```

Все три идемпотентны (защищены проверками `__EFMigrationsHistory`), поэтому повторный запуск
безопасен. Но сначала всё равно сделайте резервную копию БД: `main-schema.sql` — это около 4600
строк, и часть миграций удаляет и пересоздаёт таблицы. И помните про предупреждение выше: на
сегодня `main-schema.sql` отстаёт от миграций на две штуки.
