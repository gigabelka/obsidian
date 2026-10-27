# Архитектура

## Два хоста, одна БД

```mermaid
graph TD
    DEV["полевой прибор<br/>(опросник DevClient)"]
    CLI["desktop / мобильные<br/>клиенты"]

    subgraph LOCAL["локальная установка"]
        API["<b>AscLocal.WebApi</b><br/>Controllers → Services → EF<br/>singleton-кэши живых значений<br/>задания Quartz<br/>/DesktopHub /DevClientHub /serilogs"]
    end

    SYNC["<b>AscLocal.Sync.Server</b><br/>/synchronization"]
    CENTRAL["центральная установка Datavizor<br/>(тот же код WebApi, IsCentral)"]
    DB[("PostgreSQL<br/>+ TimescaleDB")]

    DEV -->|"MessagePack поверх SignalR"| API
    CLI -->|"REST + SignalR"| API
    API --> DB
    API -.->|"клиент синхронизации<br/>(необязательно)"| SYNC
    API -.->|"поток живых трендов<br/>(необязательно)"| CENTRAL
    SYNC --> CENTRAL
    SYNC -->|"тот же ApplicationDbContext"| DB
```

- **[AscLocal.WebApi](../AscLocal.WebApi)** — основной хост: REST API для desktop-клиентов,
  SignalR для клиентов и для опросника полевых приборов, задания Quartz, кэши.
- **[AscLocal.Sync.Server](../AscLocal.Sync.Server)** — отдельный, намного меньший хост,
  принимающий батчи сущностей от локальных установок Datavizor и пишущий их через *тот же*
  `ApplicationDbContext` из `AscLocal.Core`.

Оба хоста тонкие: они собирают DI и конвейер middleware. Всё поведение живёт в
[AscLocal.Core](../AscLocal.Core) — 401 исходный файл против 43 в WebApi и 14 в Sync.Server.
Когда вы добавляете функциональность, ответ по умолчанию на вопрос «в какой проект?» —
`AscLocal.Core`.

Всего проектов семь, и зависимости между ними односторонние:

```mermaid
graph BT
    BASE["<b>AscLocal</b><br/>14 файлов<br/>ServiceBase, модель ошибок"]
    CFG["<b>Configuration.Shared</b><br/>47 файлов<br/>провайдер конфигурации из БД, опции"]
    IDN["<b>AscLocal.Identity</b><br/>15 файлов<br/>Identity, роли, политики"]
    SSH["<b>Sync.Shared</b><br/>35 файлов<br/>контракт синхронизации"]
    CORE["<b>AscLocal.Core</b><br/>401 файл<br/>вся бизнес-логика, EF, хабы, Quartz"]
    API["<b>AscLocal.WebApi</b><br/>43 файла — хост"]
    SRV["<b>AscLocal.Sync.Server</b><br/>14 файлов — хост"]

    IDN --> BASE
    CORE --> BASE
    CORE --> CFG
    CORE --> IDN
    CORE --> SSH
    API --> CORE
    API --> IDN
    API --> BASE
    SRV --> CORE
    SRV --> SSH

    style CORE fill:#d4edda,stroke:#2e8b57
    style API fill:#cfe2ff,stroke:#1f4e99
    style SRV fill:#cfe2ff,stroke:#1f4e99
```

Стрелка читается как «зависит от». Обратите внимание: `Configuration.Shared` и `Sync.Shared` не зависят
ни от чего — они нарочно сделаны листьями, чтобы их можно было переиспользовать по обе стороны
соединения.

Одно развёртывание может играть три роли, определяемые конфигурацией, а не кодом:

| Роль | Определяется |
|---|---|
| Локальная установка, питающая сервер синхронизации | `SynchronizationClientConnectionOptions:Enabled` |
| Локальная установка, передающая живые тренды на центральный сервер | `CentralServerHubConnectionOptions:Enabled` и не `IsCentral` |
| Центральная установка, принимающая эти потоки | `CentralServerHubConnectionOptions:IsCentral` |

Эти флаги меняют, *какие сервисы существуют* при старте, а не только их поведение — см.
[ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs)
(`AddSyncServices`, `AddTrendsStreamingServices`) и
[configuration.md](configuration.md#флаги-меняющие-граф-сервисов).

## Слои запроса: от контроллера к сервису и к EF

Слоя репозиториев и библиотеки маппинга нет. Цепочка намеренно короткая.

```mermaid
sequenceDiagram
    autonumber
    actor C as Клиент
    participant Ctl as AppServiceControllerBase#lt;TService#gt;
    participant Svc as ServiceBase#lt;ApplicationDbContext, TSelf#gt;
    participant F as IQueryable.FilterByUser(IUserAccessor)
    participant EF as ApplicationDbContext (EF Core)

    C->>Ctl: GET api/{Controller}/{Action}
    Note over Ctl: маршрут и [Authorize] —<br/>из CustomControllerBase
    Ctl->>Svc: вызов метода сервиса
    Svc->>F: IQueryable по сущности
    Note over F: сужение по привязкам пользователя —<br/>админ и аноним видят всё
    F->>EF: SQL
    EF-->>Svc: строки
    Svc-->>Ctl: OneOf#lt;TDto, ErrorBase#gt;
    alt успех
        Ctl-->>C: 200 + DTO
    else ошибка
        Ctl-->>C: ProblemDetails со статусом из ErrorType
    end
```

**Контроллер.** Наследует
[AppServiceControllerBase.cs](../AscLocal.WebApi/Abstract/AppServiceControllerBase.cs), который
наследует [CustomControllerBase.cs](../AscLocal.WebApi/Abstract/CustomControllerBase.cs),
несущий `[ApiController]`, `[Route("api/[controller]/[action]")]` и
`[Authorize(AuthenticationSchemes = "Identity.Application")]`. Поэтому почти каждый эндпоинт —
`api/{Controller}/{Action}` без явного объявления маршрута. База также предоставляет
`GetCurrentUserId()` и `GetProblemDetails(ErrorBase)`.

**Сервис.** Наследует [ServiceBase.cs](../AscLocal/Services/ServiceBase.cs) — обобщённый класс
CRTP с первичным конструктором (`ServiceBase<TContext, TService>`), чтобы внедряемый `ILogger`
был типизирован по конкретному сервису. Сервисы регистрируются **вручную** в `AddCore()`;
сканирования сборок нет, поэтому незарегистрированный новый сервис просто не разрешится.

**Результаты вместо исключений.** Сервисы возвращают `OneOf<...>`, а контроллер распаковывает
его через `result.Match(...)`. Сосуществуют два диалекта:

| Диалект | Форма | Где |
|---|---|---|
| Встроенные типы OneOf | `OneOf<TDto, NotFound>`, `OneOf<TDto, NotFound, Error>`, `OneOf<Success, NotFound, Error>` | более старый код, например [Services/DailyReports](../AscLocal.Core/Services/DailyReports) |
| Собственная модель ошибок | `OneOf<T, ErrorBase>` с `NotFoundError`, `ConflictError`, `ValidationError` (и несомым им record `PropertyValidationError`), `InternalError`, `ReferenceNotFoundError` | [AscLocal/Errors](../AscLocal/Errors), например [ClientConfigurationService.cs](../AscLocal.Core/Services/ClientConfiguration/ClientConfigurationService.cs) |

RFC 7807 собирается вручную методом `GetProblemDetails` базового контроллера. Фабрика
`ConfigureAndAddProblemDetails` в
[ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs)
объявлена, но **нигде не вызывается** — встроенный механизм `ProblemDetails` ASP.NET Core в
решении не подключён, и искать его настройки бесполезно.

**В новом коде предпочитайте диалект `ErrorBase`**: `ErrorType` *и есть* HTTP-статус
(`Validation = 400`, `Forbidden = 403`, `NotFound = 404`, `Conflict = 409`,
`ServerError = 500`), поэтому `GetProblemDetails` отображает его в RFC 7807 ProblemDetails
бесплатно. Одна оговорка: `ReferenceNotFoundError` отображается в **403**, а не в 404. Вторая:
в папке два пространства имён — всё это `AscLocal.Core.Errors`, кроме `ConflictError`, который
находится в `AscLocal.Errors`.

**DTO и мапперы.** DTO, фильтр и маппер лежат рядом с сервисом (`Services/<Feature>/`), а
сквозные транспортные DTO — в [Models/Dto](../AscLocal.Core/Models/Dto). Маппинг — написанные
вручную методы-расширения `MapToDto()` в [Models/Mapper](../AscLocal.Core/Models/Mapper) — 28
файлов, по одному на агрегат, без AutoMapper.

## Горячий путь данных: кэши вместо БД

Живые значения приборов никогда не читаются из БД на пути запроса. Поток такой:

```mermaid
sequenceDiagram
    autonumber
    participant D as опросник прибора
    participant H as DevClientHub
    participant P as TrendsProcessingService
    participant K as singleton-кэши
    participant J as TrendsOperationsJob (Quartz)
    participant S as IDesktopHubSubStore
    participant DH as DesktopHub
    participant W as desktop-клиенты
    participant CH as Channel к центральному серверу

    D->>H: SendTrends / SendDeviceInfo (MessagePack)
    H->>P: ReceiveDeviceCacheModel
    P->>K: DeviceTrendsCacheService,<br/>OperationsCacheService,<br/>DeviceInfoCacheService,<br/>AdditionalChannelsValuesCacheService

    loop каждую 1 секунду
        J->>K: прочитать текущие значения
        J->>S: кто подписан на эти серийники
        J->>DH: updateDeviceTrends + updateDrillingOperations
        DH->>W: push подписчикам
        opt включён клиент центрального сервера
            J->>CH: та же нагрузка в Bounded(100), DropOldest
        end
    end
```

БД на этом пути не участвует: ни одного запроса от прибора до экрана клиента.

`DailyValuesCacheService` на этом пути не лежит: его заполняет и читает `DailyValuesService`, а
прогревает `DailyValuesCacheUpdatingJob` каждые 15 минут.

Ключевые элементы:

- **Кэши** — [Services/Cache](../AscLocal.Core/Services/Cache), семь singleton'ов поверх
  `IMemoryCache`, у каждого свой префикс ключей. `CacheDurationOptions:Trends` (30 с в
  поставляемых значениях по умолчанию) управляет только **двумя** из них —
  `DeviceTrendsCacheService` и `AdditionalChannelsValuesCacheService`. Остальные задают срок
  жизни сами: `DeviceInfoCacheService` зашивает один день, `DailyValuesCacheService` и
  `OperationsCacheService` пишут записи вообще без `MemoryCacheEntryOptions` (то есть они никогда
  не истекают; `OperationsCacheService` — исключение только для ключа эмулируемой операции), а
  `SyncronizationChannelsValuesCacheService` опций не читает вовсе: он ставит
  `AbsoluteExpiration` на конец текущих суток и дополнительно включает дату в сам ключ
  (`sync_cv_for_{key}_{дата}`).

  Две оговорки к самому `CacheDurationOptions:Trends`. В `DeviceTrendsCacheService` он ставится
  **и** как `AbsoluteExpirationRelativeToNow`, **и** как `SlidingExpiration` — абсолютный срок
  всё равно обрезает запись через 30 с, поэтому скользящее окно там бесполезно. В
  `AdditionalChannelsValuesCacheService` опция управляет только ключом
  `additional_channel_value_{listcodeId}`, а второй ключ того же сервиса,
  `pressure_drop_calc_values_key`, зашивает `SlidingExpiration = 1 минута` литералом.

  | Кэш | Что хранит |
  |---|---|
  | `DeviceTrendsCacheService` | последние значения каналов по каждому прибору |
  | `DeviceInfoCacheService` | информация о приборе, присланная опросником |
  | `OperationsCacheService` | текущая буровая операция по каждому прибору |
  | `DailyValuesCacheService` | вычисленные суточные значения |
  | `AdditionalChannelsValuesCacheService` | производные/расчётные значения каналов |
  | `SyncronizationChannelsValuesCacheService` | значения каналов, подготовленные для клиента синхронизации (обратите внимание на опечатку) |
  | `CentralServerChannelMappingCacheService` | разрешение локальных ↔ центральных id каналов на центральной установке |

  Последний выделяется, но не потому, что обходит `IMemoryCache` — он использует его, как и
  остальные. Отличие в том, что он дополнительно внедряет `IServiceProvider`, чтобы разрешать
  scoped-зависимости по требованию, и что он кэширует **отрицательные** поиски. Записей у него
  три вида:

  | Ключ | Что хранит | Срок |
  |---|---|---|
  | `__central_mappings_{trace}_{type}_{localId}` | найденное отображение локального id в глобальный | `SlidingExpiration` 30 мин |
  | тот же ключ со значением `-1` | **отсутствие** отображения, чтобы неотображённый канал не вызывал запрос на каждое значение | абсолютный 30 с |
  | `__central_channel_{globalId}` | сущность `Channel` целиком | `SlidingExpiration` 30 мин |

  Негативное кэширование работает в двух местах — `GetGlobalIdByTraceTypeLocalId` и
  `ResolveChannelGlobalIdsAsync`. Trace карточки, равный `Guid.Empty`, намеренно **не**
  кэшируется.

  Рядом в `AddCore()` живут ещё три singleton'а, которые кэшами по имени не названы, но по сути
  ими являются: `DeviceInfoStore`, `CalculationChannelCodesSettingsService` (настройки кодов
  каналов) и `ArchiveDataLttbDownsamplerService`.
- **Push, а не pull** — хаб хранит подписки, рассылают задания Quartz. См.
  [realtime-signalr.md](realtime-signalr.md).
- **Чтение архива** идёт через `IArchiveDataRetrievalService`.
  [CachedArchiveDataRetrievalService.cs](../AscLocal.Core/Services/Archive/CachedArchiveDataRetrievalService.cs)
  декорирует настоящий
  [ArchiveDataRetrievalService.cs](../AscLocal.Core/Services/Archive/ArchiveDataRetrievalService.cs)
  и намеренно **не кэширует** окна, заканчивающиеся внутри «головы графика»
  (`ArchiveDataOptions:ChartHeadDurationSeconds`, 900 с), чтобы устаревший ответ архива не мог
  заслонить живые тренды. Более старые окна кэшируются с `SlidingExpiration`, равным
  `CacheOverPeriodDurationSeconds` (300 с) — это **не** абсолютный срок: пока окно продолжают
  запрашивать, оно живёт сколь угодно долго. Декоратор подключён явной лямбдой-фабрикой в
  `AddCore()`, а это значит, что
  **разрешение конкретного `ArchiveDataRetrievalService` молча обходит кэш** — всегда внедряйте
  интерфейс. Один член изъят из правила головы графика: `GetSpecialChannelIdsAsync` кэшируется
  безусловно, потому что набор идентификаторов каналов не меняется со временем. Четвёртый член,
  `MapWorkModeValuesToIds`, не кэшируется вообще — это прямой проброс в декорируемый сервис.
  ```mermaid
  graph LR
      CALLER["вызывающий код<br/>(ArchiveDataService)"]
      IFACE{{"IArchiveDataRetrievalService<br/>scoped"}}
      CACHED["CachedArchiveDataRetrievalService<br/>декоратор"]
      REAL["ArchiveDataRetrievalService<br/>scoped, EF"]
      MEM[("IMemoryCache<br/>arc_cv_* / arc_ops_* / arc_work_mode_*")]
      LTTB["ArchiveDataLttbDownsamplerService<br/>singleton → LttbDownsampler"]

      CALLER --> IFACE --> CACHED
      CACHED -->|"окно в «голове графика»<br/>(900 с) — мимо кэша"| REAL
      CACHED <-->|"окно старше головы<br/>sliding 300 с"| MEM
      CACHED --> REAL
      REAL --> LTTB
      CALLER -.->|"разрешение класса напрямую<br/>МОЛЧА обходит кэш"| REAL

      style REAL fill:#fff3cd,stroke:#b8860b
  ```

- **Даунсэмплинг** — графики прореживаются алгоритмом LTTB (Largest-Triangle-Three-Buckets):
  [LttbDownsampler.cs](../AscLocal.Core/Services/Archive/LttbDownsampler.cs) — алгоритм на
  `Span`,
  [ArchiveDataLttbDownsamplerService.cs](../AscLocal.Core/Services/Archive/ArchiveDataLttbDownsamplerService.cs)
  — оркестрация по сегментам.

Из-за такого устройства регрессия производительности в UI клиента гораздо чаще оказывается
проблемой кэша или Quartz, чем SQL. Начинайте с кэшей.

## Фоновые задания

Вся регистрация Quartz — в одном файле,
[AscLocal.Core/Jobs/Quartz.cs](../AscLocal.Core/Jobs/Quartz.cs):

| Задание | Расписание | Группа job / trigger | Что делает |
|---|---|---|---|
| [TrendsOperationsJob](../AscLocal.Core/Jobs/SignalR/TrendsOperationsJob.cs) | каждую 1 с | `desktopHubGroup` / `desktopHubGroup` | отправляет тренды и текущую буровую операцию подписчикам `DesktopHub`, запросившим эти серийные номера; также наполняет канал центрального сервера, когда включён этот клиент. На центральной установке (`CentralServerHubConnectionOptions:IsCentral`), где ему нечего делать, сразу возвращается |
| [TimeSendingJob](../AscLocal.Core/Jobs/SignalR/TimeSendingJob.cs) | каждую 1 с | `desktopHubGroup` / `desktopHubGroup` | отправляет время сервера подписчикам `PermaConnectSubs`; при пустом словаре выходит сразу. **Исключения глотает молча** (`catch { }`) — сбой здесь не попадёт в логи |
| [DailyValuesJob](../AscLocal.Core/Jobs/SignalR/DailyValuesJob.cs) | каждые 5 мин | `desktopHubGroup` / `desktopHubGroup` | отправляет суточные значения |
| [DailyValuesCacheUpdatingJob](../AscLocal.Core/Jobs/DailyValuesCacheUpdatingJob.cs) | каждые 15 мин | `desktopHubGroup` / **`cacheRefreshingGroup`** | пересчитывает и прогревает кэш суточных значений, без SignalR. Группы job и trigger у него разные — похоже на опечатку, но на работу не влияет |
| [ReportsGenerationJob](../AscLocal.Core/Jobs/ReportsGenerationJob.cs) | cron, `ReportsGenerationConfig:CronTriggerExpression` (по умолчанию `0 15 0 ? * * *` — 00:15) | `reportsGroup` / `reportsGroup` | формирует xlsx-отчёт за предыдущий день (триггер несёт и `StartNow()`, и cron-расписание; побеждает cron, поэтому `StartNow()` ничего не делает). **Результат отбрасывается** — см. [reports.md](reports.md#генерация-по-расписанию) |

```mermaid
graph LR
    subgraph SEC["каждую 1 с"]
        T1["TrendsOperationsJob"]
        T2["TimeSendingJob"]
    end
    subgraph MIN["реже"]
        T3["DailyValuesJob<br/>5 мин"]
        T4["DailyValuesCacheUpdatingJob<br/>15 мин"]
        T5["ReportsGenerationJob<br/>cron 00:15"]
    end

    K[("singleton-кэши")]
    SUB[("IDesktopHubSubStore")]
    DB[("PostgreSQL")]
    CL["desktop-клиенты"]
    GC(["результат отбрасывается"])

    T1 --> K
    T1 --> SUB --> CL
    T2 --> SUB
    T3 --> SUB
    T3 --> K
    T4 --> DB
    T4 --> K
    T5 --> DB
    T5 --> GC

    style GC fill:#f8d7da,stroke:#b22222
```

Три задания из пяти (`TrendsOperationsJob`, `TimeSendingJob`, `DailyValuesJob`) обслуживают
подписки `DesktopHub`, одно прогревает кэш, одно формирует отчёт.

`Quartz.Scheduler` выглядит как лазейка для кода вне DI — статическое свойство с закрытым
сеттером и мутатором `SetScheduler()`, — но **`SetScheduler()` не вызывается нигде в решении,
поэтому свойство всегда `null`**. Не стройте на нём ничего; разрешайте `ISchedulerFactory` из
DI. См. [operations-and-deployment.md](operations-and-deployment.md#известные-проблемы).

Ни одно задание не несёт `[DisallowConcurrentExecution]`, включая секундные — держите их работу
строго на чтении кэшей и без блокировок.

## Отчёты

Вывод в Excel построен на шаблонах через MiniExcel — `SaveAsByTemplateAsync(...)`, кроме
`DailyValuesReportService`, который по-прежнему вызывает синхронный `SaveAsByTemplate(...)`. Пять
шаблонов поставляются в [AscLocal.WebApi/ExcelTemplates](../AscLocal.WebApi/ExcelTemplates), а их
пути собраны в [StaticData/FileConstants.cs](../AscLocal.Core/StaticData/FileConstants.cs).
Генераторы: `DailyValuesReportService` в `Services/DailyValues` (суточный отчёт),
`MeasurementsService` в `Services/DailyReports` (замеры, план), `WorkDistributionService` в
`Services/WorkDistribution` (распределение работ, периоды работ). Подробности — в
[reports.md](reports.md).

## Куда дальше

- Модель данных и идентификаторы → [database-and-migrations.md](database-and-migrations.md)
- Построчное сужение доступа → [data-access-and-security.md](data-access-and-security.md)
- Хабы и подписки → [realtime-signalr.md](realtime-signalr.md)
- Протокол синхронизации → [synchronization.md](synchronization.md)
