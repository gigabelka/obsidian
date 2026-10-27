# Как работает проект: обзор на схемах

Это вход в проект. Страница целиком отвечает на вопрос «что за что отвечает», показывает главные
схемы и отправляет в подробные документы. Прочитайте её подряд; остальные страницы открывайте по
мере надобности.

Если вы знаете систему снаружи (как клиент API), начните с раздела
[Путь обычного HTTP-запроса](#путь-обычного-http-запроса). Если разбираетесь, почему что-то
тормозит или не приходит в реальном времени, — с
[Горячего пути](#горячий-путь-живые-значения-приборов).

## Коротко для новичка

- Решение состоит из **7 проектов**. Почти весь код — в `AscLocal.Core`. Оба хоста только
  собирают зависимости и конвейер.
- **Два хоста, одна БД.** `AscLocal.WebApi` — REST API и SignalR. `AscLocal.Sync.Server` —
  приём данных от локальных установок.
- Один и тот же код работает **в двух ролях**: локальная установка на буровой и центральная,
  которая собирает данные многих локальных. Роль задаётся настройками.
- **Живые тренды не читаются из БД.** Они лежат в кэшах в памяти и рассылаются клиентам раз в
  секунду.
- **Доступ к данным — два слоя.** Политика отвечает «можно ли вызвать эндпоинт», `FilterByUser` —
  «какие строки вернуть».
- **Синхронизация — отдельный протокол** с батчами и подтверждениями. Это не репликация БД.
- Новый код по умолчанию кладём в `AscLocal.Core`, а не в хост.

## Что это за система

Datavizor Server (имя решения — `AscLocal`) собирает, хранит и отдаёт буровые инженерные данные:
показания полевых приборов секунда за секундой, архивы, суточные значения, буровые операции и
журналы скважин, которые ведут инженеры.

Ключ к пониманию всей архитектуры — **система существует в двух формах развёртывания из одного и
того же кода**:

- **локальная установка** — стоит на буровой, работает с приборами и клиентами на площадке;
- **центральная установка** — агрегирует данные многих локальных.

Роль определяется конфигурацией, а не сборкой. Один и тот же `AscLocal.WebApi` может быть и тем,
и другим.

> **Простыми словами.** Это одна программа, которую ставят в двух местах и по-разному настраивают.
> Отдельной «серверной» и «клиентской» сборки нет.

```mermaid
graph TB
    subgraph FIELD["буровая площадка"]
        DEV["полевой прибор<br/>(опросник DevClient)"]
        CL["desktop-клиенты<br/>инженеров"]
        subgraph L["локальная установка"]
            API["AscLocal.WebApi"]
            DB[("PostgreSQL<br/>+ TimescaleDB")]
        end
    end

    subgraph CENTER["центральный контур"]
        SYNC["AscLocal.Sync.Server<br/>приём батчей"]
        CAPI["AscLocal.WebApi<br/>(IsCentral = true)"]
        CDB[("PostgreSQL")]
        CCL["desktop-клиенты<br/>центра"]
    end

    DEV -->|"значения каналов,<br/>SignalR + MessagePack"| API
    CL <-->|"REST + SignalR"| API
    API <--> DB

    API -->|"<b>батчи сущностей</b><br/>надёжно, с ACK"| SYNC
    SYNC --> CDB
    API -.->|"<b>живые тренды</b><br/>без гарантий, DropOldest"| CAPI
    CAPI <--> CDB
    CCL <--> CAPI
```

Между установками идут **два независимых потока**, и путать их не надо:

| Поток | Чем идёт | Гарантии | Где описан |
|---|---|---|---|
| Батчи сущностей (справочники, журнал, телеметрия) | `Sync.Server`, хаб `/synchronization` | надёжно: ACK, указатели, три слоя идемпотентности | [synchronization.md](synchronization.md) |
| Живые тренды для экрана | `DesktopHub` центральной установки | негарантированно: при отставании пакеты вытесняются | [synchronization.md](synchronization.md#другое-направление-живые-тренды-на-центральный-сервер) |

Второй поток существует только ради задержки. Надёжность по тем же данным обеспечивает первый.

> **Зачем это знать.** Если «данные не дошли до центра», сначала поймите, о каком потоке речь.
> Батчи можно потерять только вместе с сервером, тренды теряются штатно.

## Семь проектов и кто от кого зависит

```mermaid
graph BT
    BASE["<b>AscLocal</b> · 14 файлов<br/>ServiceBase, модель ошибок, enum-ы"]
    CFG["<b>Configuration.Shared</b> · 47<br/>конфигурация из БД, классы опций"]
    IDN["<b>AscLocal.Identity</b> · 15<br/>Identity, роли, политики"]
    SSH["<b>Sync.Shared</b> · 35<br/>контракт синхронизации"]
    CORE["<b>AscLocal.Core</b> · 401<br/>вся бизнес-логика:<br/>EF-модель, сервисы, хабы, Quartz, кэши"]
    API["<b>AscLocal.WebApi</b> · 43<br/>хост: REST + SignalR"]
    SRV["<b>AscLocal.Sync.Server</b> · 14<br/>хост: приём батчей"]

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

Числа — количество файлов `.cs`. Они говорят главное: **оба хоста тонкие**. Они собирают DI и
конвейер middleware, а всё поведение живёт в `AscLocal.Core`. Отвечая на вопрос «в какой проект
положить новый код», по умолчанию отвечайте «`AscLocal.Core`».

`Configuration.Shared` и `Sync.Shared` не зависят ни от чего — это сделано нарочно, чтобы их
можно было использовать по обе стороны соединения.

> **Простыми словами.** `AscLocal.Core` — это «мозг», хосты — это «розетки»: они подключают мозг к
> сети и к базе.

## Что происходит при старте хоста

```mermaid
graph TD
    S(["dotnet run"])
    C1["AddConfigurationFromDbForDatavizor:<br/>читает configuration_values из БД<br/><i>ещё до построения приложения</i>"]
    C2{"строки для приложения<br/>есть?"}
    C3["провайдер САМ вставляет дефолты<br/>из EfConfigurationDefaults"]
    D["регистрация сервисов:<br/>AddCore, AddIOptionsInstances,<br/>Identity, SignalR, Quartz"]
    F1{"SynchronizationClientConnectionOptions<br/>:Enabled?"}
    F2{"CentralServerHubConnectionOptions<br/>:Enabled и не IsCentral?"}
    H1["+ SynchronizationClientHostedService"]
    H2["+ TrendsToCentralServerClientHostedService"]
    B["app = builder.Build()"]
    M["конвейер middleware,<br/>MapControllers + 3 хаба + /_health"]
    MG{"Development?"}
    MIG["ApplyMigraions():<br/>Database.Migrate() обоих контекстов"]
    ID["IdentityInitializer.InitIdentityDbData()<br/><i>в любом окружении</i>:<br/>EnsureCreatedAsync, роли, админ"]
    R(["RunAsync"])

    S --> C1 --> C2
    C2 -- нет --> C3 --> D
    C2 -- да --> D
    D --> F1
    F1 -- да --> H1 --> F2
    F1 -- нет --> F2
    F2 -- да --> H2 --> B
    F2 -- нет --> B
    B --> M --> MG
    MG -- да --> MIG --> ID
    MG -- нет --> ID
    ID --> R

    style C1 fill:#d4edda,stroke:#2e8b57
```

Два момента здесь неочевидны и регулярно сбивают новичка.

1. **Конфигурация читается из БД раньше, чем приложение построено.** Поэтому без доступной БД хост
   не стартует вообще. А значение из `appsettings.json` может ничего не решать: строка в таблице
   перекрывает файл. Подробно: [configuration.md](configuration.md).
2. **`InitIdentityDbData()` выполняется в любом окружении** и внутри вызывает
   `EnsureCreatedAsync()`. На пустой БД вне Development это создаст схему **без истории миграций**,
   которая потом конфликтует с SQL-скриптами. Поэтому в прод схему накатывают **до** первого
   запуска: [database-and-migrations.md](database-and-migrations.md#накат-в-прод).

> **Осторожно.** Порядок «сначала скрипты, потом первый запуск» — не формальность. Если запустить
> хост на пустой БД в Staging или Production, схема появится, но `__EFMigrationsHistory` будет
> пустой, и идемпотентные скрипты начнут конфликтовать с уже созданными таблицами.

## Три роли одного развёртывания

```mermaid
graph LR
    CFG[/"конфигурация"/]
    R1["<b>обычная локальная</b><br/>оба флага выключены"]
    R2["<b>локальная, питающая<br/>сервер синхронизации</b>"]
    R3["<b>локальная, стримящая<br/>тренды в центр</b>"]
    R4["<b>центральная</b><br/>приёмник"]

    CFG --> R1
    CFG -->|"SynchronizationClientConnectionOptions:Enabled = true"| R2
    CFG -->|"CentralServerHubConnectionOptions:Enabled = true<br/>и IsCentral = false"| R3
    CFG -->|"CentralServerHubConnectionOptions:IsCentral = true"| R4
```

Роли не исключают друг друга: одна установка обычно и шлёт батчи, и стримит тренды. На центральной
установке `TrendsOperationsJob` сразу возвращается: рассылать ему там нечего.

> **Простыми словами.** «Локальная» и «центральная» — это не разные сборки, а разные наборы
> включённых фоновых сервисов. Флаги в конфигурации решают, какие сервисы вообще появятся.

## Слои: как устроен код внутри хоста

Слоя репозиториев и библиотеки маппинга нет. Цепочка намеренно короткая.

```mermaid
graph LR
    CTL["<b>Controller</b><br/>AppServiceControllerBase&lt;TService&gt;<br/>маршрут api/{Controller}/{Action}<br/>+ политика авторизации"]
    SVC["<b>Service</b><br/>ServiceBase&lt;ApplicationDbContext, TSelf&gt;<br/>регистрируется вручную в AddCore()"]
    FLT["<b>FilterByUser</b><br/>сужение строк по привязкам"]
    EF["<b>EF Core</b><br/>ApplicationDbContext"]
    MAP["MapToDto() — ручные<br/>extension-методы, 28 файлов"]

    CTL -->|"вызов"| SVC -->|"IQueryable"| FLT --> EF
    EF --> MAP --> SVC
    SVC -->|"OneOf&lt;TDto, ErrorBase&gt;"| CTL
```

| Слой | Где лежит | Чем отличается от привычного |
|---|---|---|
| Контроллер | `AscLocal.WebApi/Controllers`, 35 штук | маршрут и `[Authorize]` наследуются от базы, объявлять не нужно |
| Сервис | `AscLocal.Core/Services/<Feature>/` | регистрируется **вручную**, сканирования сборок нет |
| DTO и маппер | рядом с сервисом | AutoMapper не используется, мапперы написаны руками |
| Ошибки | `AscLocal/Errors` | исключений нет, возвращается `OneOf`; `ErrorType` и есть HTTP-код |

> **Зачем это знать.** Если сервис «не находится» в DI, почти всегда забыта строка
> `services.AddScoped<...>()` в `AddCore()`. Компилятор об этом не скажет.

## Путь обычного HTTP-запроса

```mermaid
sequenceDiagram
    autonumber
    actor U as пользователь
    participant MW as конвейер middleware
    participant C as Controller
    participant S as Service
    participant F as FilterByUser(IUserAccessor)
    participant DB as PostgreSQL

    U->>MW: GET /api/Well/GetAll (cookie Identity.Application)
    MW->>MW: UseAuthentication (если Auth:Enabled)<br/>UseAuthorization — проверка политики
    MW->>C: действие контроллера
    C->>S: GetAll(...)
    S->>F: DbContext.RefWells.AsQueryable()
    alt админ или аноним
        F-->>S: запрос без фильтра
    else обычный пользователь
        F-->>S: + Where(достижимо из привязок пользователя)
    end
    S->>DB: SQL
    DB-->>S: строки
    S->>S: MapToDto()
    S-->>C: OneOf#lt;List#lt;WellDto#gt;, ErrorBase#gt;
    C-->>U: 200 + JSON или ProblemDetails
```

Главное, что нужно унести: **политика отвечает на вопрос «можно ли вызвать», `FilterByUser` — на
вопрос «какие строки вернуть»**. Это два разных механизма. Второй легко забыть, и из-за этого в
коде есть несколько мест, где чужие данные видны. Они перечислены в
[data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).

> **Осторожно.** Если вы добавили эндпоинт и политику, но не добавили `FilterByUser`, вы, скорее
> всего, только что открыли чужую иерархию. Это самая дорогая ошибка в этой кодовой базе.

## Горячий путь: живые значения приборов

Это самая своеобразная часть системы. **На пути от прибора до экрана клиента нет ни одного
запроса к БД.**

```mermaid
sequenceDiagram
    autonumber
    participant D as прибор
    participant H as DevClientHub
    participant P as TrendsProcessingService
    participant K as singleton-кэши<br/>(7 штук, IMemoryCache)
    participant J as TrendsOperationsJob
    participant SUB as IDesktopHubSubStore
    participant DH as DesktopHub
    participant C as desktop-клиент

    D->>H: SendDeviceInfo, затем SendTrends
    H->>P: ReceiveDeviceCacheModel
    P->>K: записать текущие значения

    C->>DH: AddOrUpdateDeviceTrendsAndOperationsSub(["SN-1"])
    DH->>SUB: запомнить подписку по ConnectionId

    loop Quartz, каждую 1 секунду
        J->>K: прочитать
        J->>SUB: кому слать
        J->>DH: адресно по ConnectionId
        DH-->>C: updateDeviceTrends + updateDrillingOperations
    end
```

Почему так:

- клиентов несколько, приборов несколько, частота — раз в секунду; запросы в БД от каждого клиента
  конкурировали бы со вставкой телеметрии в ту же таблицу;
- подписка несёт **список серийных номеров**, а группы SignalR такое выразить не могут — поэтому
  подписки лежат в своём singleton-хранилище, а не в группах;
- данные **проталкиваются по такту**, а не запрашиваются.

Обоснование записано в [adr/0001-caches-on-hot-path.md](adr/0001-caches-on-hot-path.md), детали —
в [architecture.md](architecture.md#горячий-путь-данных-кэши-вместо-бд) и
[realtime-signalr.md](realtime-signalr.md).

> **Простыми словами.** Прибор пишет значения в память процесса. Раз в секунду фоновое задание
> берёт их оттуда и рассылает тем клиентам, кто подписан на эти серийные номера. База данных в
> этом цикле не участвует вообще.

> Практическое следствие для диагностики: **тормоза и пропажи в UI почти всегда оказываются
> проблемой кэша или задания Quartz, а не SQL.** Начинайте с них, а не с профилирования запросов.

Архив (исторические графики) идёт другим путём — через БД, кэширующий декоратор и прореживание
LTTB; см. [architecture.md](architecture.md#горячий-путь-данных-кэши-вместо-бд).

## Две предметные области в одной БД

```mermaid
graph TB
    subgraph T["Телеметрия — что измерил прибор"]
        direction LR
        TT["Listcode → ChannelValue<br/>Channel, ChannelDescriptor<br/>DrillingOperationValue, DailyParamValue"]
        TN["большой объём, гипертаблицы TimescaleDB,<br/>читается из кэшей"]
    end
    subgraph W["Журнал скважины — что записал инженер"]
        direction LR
        WW["WellCard → Stage → суточные рапорты<br/>MeasurementRow, PlanRow, WellWorks"]
        WN["малый объём, доступ сужается<br/>по пользователю"]
    end
    X1["серийный номер прибора / скважина"]
    X2["синхронизация на центральную установку"]

    T --- X1 --- W
    T --- X2 --- W
```

Области почти независимы и пересекаются ровно в двух точках. Это объясняет, почему в одном решении
соседствуют два совершенно разных стиля работы с данными. Подробно — в [domain.md](domain.md).

Идентификаторы тоже двух видов: `long` для справочников и телеметрии, `Ulid` — для карточек
скважин и всего, что на них ссылается. Причина — карточку создают **офлайн на кусте**, и
идентификатор, выданный локальной БД, столкнулся бы с чужим при синхронизации
([adr/0006](adr/0006-long-and-ulid-identifiers.md)).

> **Простыми словами.** `long` — обычный номер, который выдаёт база. `Ulid` — строка из 26
> символов, которую клиент может придумать сам, не спрашивая сервер. Для офлайн-работы на буровой
> это критично.

## Что работает в фоне

```mermaid
graph LR
    subgraph Q["Quartz, AscLocal.Core/Jobs/Quartz.cs"]
        J1["TrendsOperationsJob · 1 с"]
        J2["TimeSendingJob · 1 с"]
        J3["DailyValuesJob · 5 мин"]
        J4["DailyValuesCacheUpdatingJob · 15 мин"]
        J5["ReportsGenerationJob · cron 00:15"]
    end
    subgraph HS["HostedService-ы"]
        S1["SynchronizationClientHostedService<br/><i>по флагу</i>"]
        S2["TrendsToCentralServerClientHostedService<br/><i>по флагу</i>"]
        S3["Sync.Server: SyncBatchDispatcher + AckSender<br/><i>всегда</i>"]
    end
    CL["клиенты"]
    K[("кэши")]
    DB[("БД")]

    J1 --> CL
    J2 --> CL
    J3 --> CL
    J4 --> K
    J5 --> DB
    S1 --> DB
    S2 --> CL
    S3 --> DB
```

Ни одно задание не несёт `[DisallowConcurrentExecution]`, в том числе секундные. Поэтому их работа
обязана оставаться чтением кэшей без блокировок.

> **Осторожно.** Если секундное задание начнёт ходить в БД или ждать блокировку, следующий запуск
> наложится на предыдущий. Именно так появляются «странные» всплески нагрузки.

## Куда идти дальше

| Хочу понять | Документ |
|---|---|
| Как собрать и запустить, что будет при первом старте | [getting-started.md](getting-started.md) |
| Слои, кэши, задания Quartz подробно | [architecture.md](architecture.md) |
| Почему конфигурация в БД и как добавить опцию | [configuration.md](configuration.md) |
| Таблицы, идентификаторы, миграции, накат в прод | [database-and-migrations.md](database-and-migrations.md) |
| Роли, политики и построчное сужение доступа | [data-access-and-security.md](data-access-and-security.md) |
| Хабы, подписки, MessagePack | [realtime-signalr.md](realtime-signalr.md) |
| Протокол синхронизации и как добавить сущность | [synchronization.md](synchronization.md) |
| Что означают сущности предметной области | [domain.md](domain.md) |
| Какой контроллер за что отвечает | [api-surface.md](api-surface.md) |
| Отчёты xlsx | [reports.md](reports.md) |
| CI, развёртывание, логи, известные проблемы | [operations-and-deployment.md](operations-and-deployment.md) |
| «Не работает вот это» | [troubleshooting.md](troubleshooting.md) |
| Стиль кода и соглашения | [conventions.md](conventions.md) |
| Почему приняли то или иное решение | [adr/](adr) |
