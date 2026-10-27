# Конфигурация

Эта страница о том, откуда хосты берут настройки и как их менять. Настройки живут не только в
`appsettings.json`: последним подключается провайдер, который читает таблицу в БД, и он побеждает.
Ниже — как это устроено, справочник всех классов опций и чек-лист для новой настройки.

## Коротко для новичка

- Источники идут по порядку: `appsettings.json` → `appsettings.{Environment}.json` → переменные окружения / командная строка → таблица `configuration.configuration_values`. Побеждает последний.
- Таблица в БД перекрывает файл. Значение в `appsettings.json` может вообще ничего не решать, а ключи в таблице регистрозависимы: `archivedataoptions:EnableGapFix` не найдётся по ключу `ArchiveDataOptions:EnableGapFix`.
- Перечитывания нет. После правки опции хост нужно перезапустить.
- «Значение по умолчанию» живёт в данных (`EfConfigurationDefaults`, `appsettings.json`), а не в C#-классе.
- Новая опция без строки в `EfConfigurationDefaults` в чистой БД не появится.
- Шесть классов Datavizor проверяют значения на старте (`ValidateOnStart()`). Шесть классов DevClient проверяются только при сохранении.
- Секреты сейчас закоммичены. Для нового развёртывания берите переменные окружения.

## Конфигурация берётся из БД, а не только из JSON

Оба хоста добавляют собственный источник конфигурации **после** обычных JSON-файлов. Поэтому
значения из БД перекрывают `appsettings.json`. Провайдер конфигурации — объект, который отдаёт
`IConfiguration` пары «ключ — значение» из одного места. Порядок подключения задаёт приоритет:
побеждает последний провайдер.

```mermaid
graph TD
    A["appsettings.json"]
    B["appsettings.{Environment}.json"]
    C["переменные окружения / командная строка"]
    D["<b>EfConfigurationProvider</b><br/>configuration.configuration_values<br/>фильтр по Application"]
    R["IConfiguration — побеждает последний"]

    A --> B --> C --> D --> R

    D -.->|"строк для приложения нет →<br/>провайдер САМ вставляет дефолты"| DEF["EfConfigurationDefaults<br/>(JSON, зашитый в код)"]
    DEF -.-> D

    style D fill:#d4edda,stroke:#2e8b57
```

> **Простыми словами.** Настройки читаются слоями, и каждый следующий слой сильнее предыдущего.
> Строка в БД — самый сильный слой.

Отсюда главное следствие: **значение в `appsettings.json` может вообще ничего не решать**, если
в таблице есть строка с тем же ключом. Разбор «почему опция не подействовала» всегда начинается
с запроса к таблице, а не с чтения JSON.

Точки входа: `AddConfigurationFromDbForDatavizor(configuration)` в
[AscLocal.WebApi/Program.cs](../AscLocal.WebApi/Program.cs) и
`AddConfigurationFromDbForSynchronizationServer(...)` в
[AscLocal.Sync.Server/DI.cs](../AscLocal.Sync.Server/DI.cs). Обе читают
`ConnectionStrings:DefaultConnection` и падают, если его нет. После этого добавляют
[EfConfigurationSource.cs](../AscLocal.Configuration.Shared/Services/EfConfigurationSource.cs).

### Таблица

[ConfigurationValue.cs](../AscLocal.Configuration.Shared/Models/ConfigurationValue.cs) отображается на
`configuration.configuration_values` с составным первичным ключом `(Id, Application)`:

| Колонка | Смысл |
|---|---|
| `Id` | *плоский* ключ конфигурации, например `ArchiveDataOptions:EnableGapFix` |
| `Application` | какому приложению принадлежит строка: `Datavizor`, `SynchronizationServer`, `DevClient` |
| `Value` | значение, всегда строкой |
| `Comment` | свободная заметка для операторов |

Таблицу делят три приложения. Опции `DevClient` хранятся здесь же, хотя DevClient — *внешнее*
приложение (опросник полевых приборов). WebApi правит эти опции через `DevClientOptionsController`
и отправляет изменение прибору по `DevClientHub`.

### Поведение при загрузке — и две вещи, которые удивляют всех

`Load()` в
[EfConfigurationProvider.cs](../AscLocal.Configuration.Shared/Services/EfConfigurationProvider.cs)
работает так:

1. Если **для этого приложения нет строк**, он вставляет значения по умолчанию, зашитые в
   [EfConfigurationDefaults.cs](../AscLocal.Configuration.Shared/Data/EfConfigurationDefaults.cs),
   и использует их.
2. Иначе загружает в словарь конфигурации каждую строку `WHERE application = <app>`.

Посев разворачивает JSON-литерал через `config.AsEnumerable()`. Этот метод отдаёт и
**промежуточные** ключи секций и элементов массивов. Поэтому в только что засеянной таблице есть
строки вроде `ArchiveDataOptions`, `Serilog:WriteTo:0` и `Serilog:WriteTo:0:Args` с `Value = NULL`.
Они безвредны. Они же объясняют, почему строк намного больше, чем настоящих опций.

> **Осторожно. Ключи из БД — регистрозависимые, в отличие от всех остальных.**
>
> Базовый `ConfigurationProvider` создаёт свой словарь `Data` с
> `StringComparer.OrdinalIgnoreCase`. Но `Load()` **присваивает** в `Data` результат
> `ToDictionary(...)` без компаратора — и нечувствительность к регистру теряется. Так на обоих
> путях, и при посеве, и при обычной загрузке.
>
> На практике: строка `archivedataoptions:EnableGapFix` в таблице не будет найдена по ключу
> `ArchiveDataOptions:EnableGapFix`. А в `appsettings.json` или в переменной окружения такое
> написание сработало бы.
>
> Пишите ключи ровно так, как их объявляет класс опций.

> **Осторожно. Перечитывания нет.**
>
> Нет ни `reloadOnChange`, ни опроса, `OnReload()` не вызывается никогда. Изменённая опция
> начинает действовать только после перезапуска. Именно поэтому оба контроллера опций
> предоставляют эндпоинт `ShutdownApplication`: оператор сохраняет, затем процесс
> перезапускается.
>
> Несмотря на общее имя, эти два эндпоинта делают очень разное:
>
> | Контроллер | Что делает `ShutdownApplication` |
> |---|---|
> | [DatavizorOptionsController](../AscLocal.WebApi/Controllers/DatavizorOptionsController.cs) | останавливает **этот** хост через `IHostApplicationLifetime.StopApplication()` после задержки в 5 секунд |
> | [DevClientOptionsController](../AscLocal.WebApi/Controllers/DevClientOptionsController.cs) | останавливает **опросник приборов**: рассылает `SendShutdownSignal` по `DevClientHub` и не трогает `IHostApplicationLifetime` |

> **Осторожно. Новую опцию нужно добавить в `EfConfigurationDefaults`.**
>
> Фильтр по имени приложения — единственный фильтр. А провайдер *засевает* данные только тогда,
> когда у приложения нет ни одной строки.
>
> В существующей БД ключ, которого нет в таблице, просто отсутствует в конфигурации. Поэтому,
> добавляя класс опций или свойство, добавьте его в соответствующий JSON-литерал в
> `EfConfigurationDefaults`. И подумайте о миграции, которая вставит строку в уже существующие
> установки.
>
> На сегодня значения по умолчанию *полны*: у каждого свойства всех двенадцати классов опций
> есть ключ в JSON-литералах. Предупреждение — о том, чтобы так и оставалось, а не об известной
> дыре.

`EfConfigurationDbContext` дополнительно засевает те же значения через `HasData` для всех трёх
имён приложений. Поэтому свежая миграция их несёт.

> **Осторожно. «Значение по умолчанию» опции живёт в данных, а не в классе.**
>
> Сами классы опций в основном объявляют голые свойства без инициализаторов. Поэтому приведённые
> ниже числа — `Trends = 30`, `SyncHub:MaxMessageSizeMb = 10` — берутся из `EfConfigurationDefaults`
> и `appsettings.json`, а не из C#.
>
> Если ключа нет в обоих местах, привязка даст `0`, а не документированное значение.
>
> Три класса всё же содержат инициализаторы свойств. `ArchiveDataOptions` при этом инициализирует
> не два свойства, а **все пять** — просто три из них совпадают с засеянными данными и потому не
> бросаются в глаза.
>
> Расхождения безвредны лишь потому, что провайдер БД добавляется последним и всегда побеждает:
>
> | Свойство | Инициализатор в C# | `EfConfigurationDefaults` |
> |---|---|---|
> | `ArchiveDataOptions.EnableGapFix` | `false` | `true` |
> | `ArchiveDataOptions.MaxAllowedGapLengthSeconds` | `30` | `86400` (и `60` в `appsettings.json`) |
> | `ArchiveDataOptions.CacheOverPeriodDurationSeconds` | `300` | `300` — совпадает |
> | `ArchiveDataOptions.ChartHeadDurationSeconds` | `900` | `900` — совпадает |
> | `ArchiveDataOptions.HighPrecisionChannelCodes` | `[15074561]` | `[15074561]` — совпадает |
> | `AppConfiguration.AutoCreateWellCards` | `true` | `false` |
> | `DeviceOptions.Series` | `Ive14` | `Ive23v08` |
>
> Поэтому никогда не цитируйте инициализатор как «значение по умолчанию». Читайте строку, которая
> реально есть в установке.

## Запись опций во время работы

Запись опций идёт через
[OptionsServiceBase.cs](../AscLocal.Core/Services/Options/OptionsServiceBase.cs):

- **GET** фильтрует строки по `Application` и `Id.StartsWith(sectionName)`, строит конфигурацию
  в памяти и привязывает типизированный объект опций.
- **PUT** валидирует соответствующим `IValidateOptions<T>`, сериализует `{ section: options }`,
  разворачивает в ключи и **обновляет только уже существующие строки**. Совершенно новый ключ
  молча не вставляется. Это ещё одна причина, по которой значения по умолчанию должны быть
  полными.
- `AppConfiguration:ServerOptions:Uri` явно исключён из обновлений DevClient: прибор должен
  продолжать указывать на этот сервер. Исключение живёт в самом `OptionsServiceBase`, а не в
  `DevClientOptionsController`, и покрывает также написание ключа через `__`.

## Регистрация типизированного класса опций

Шаблон — `Configure<T>` + `IValidateOptions<T>` + `ValidateOnStart()`. Всё это в
`AddIOptionsInstances` в
[ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs).

Валидаторы лежат рядом с классом опций, в соседней папке `Validators/`. Одно исключение:
`CacheDurationOptionsValidator.cs` лежит прямо в `Options/`, потому что папки
`Options/Validators/` нет.

**Этому шаблону на самом деле следует только половина опций.**

Шесть классов Datavizor (`CacheDurationOptions`, `CalculationChannelCodesSettingsOptions`,
`DailyReportsGenerationOptions`, `SynchronizationClientConnectionOptions`,
`CentralServerHubConnectionOptions`, `ArchiveDataOptions`) получают `Configure<T>` +
`BindConfiguration` + `ValidateOnStart()`. Поэтому неверное значение роняет хост на старте, а не
при первом использовании. Секция у каждого из них привязывается **дважды**: сначала
`services.Configure<T>(configuration.GetSection(...))`, затем
`services.AddOptions<T>().BindConfiguration(...).ValidateOnStart()`. Второй вызов делает всё, что
нужно, первый избыточен. Не принимайте его за часть шаблона и не копируйте.

Шесть классов DevClient (`AppConfiguration`, `ConnectionOptions`, `DeviceOptions`, `PollOptions`,
`ServerOptions`, `WatcherConfiguration`) получают только регистрацию своего `IValidateOptions<T>`.
Ни `Configure<T>`, ни привязки, ни `ValidateOnStart()`. Их валидаторы срабатывают исключительно
при сохранении оператором, из `OptionsServiceBase.TryUpdateOptionsAsync`. Это сделано намеренно:
эти опции настраивают внешний процесс. Поэтому этот хост никогда не привязывает их к своим
типизированным опциям, и неверное значение DevClient не помешает запуску WebApi.

Чек-лист для новой опции:

1. Добавьте свойство (или весь класс с константой `SectionName`) в
   [AscLocal.Configuration.Shared/Options](../AscLocal.Configuration.Shared/Options).
2. Добавьте или расширьте валидатор `IValidateOptions<T>` в соседней папке `Validators/`.
3. Привяжите её в `AddIOptionsInstances` с `ValidateOnStart()`.
4. Добавьте её в JSON-литерал в `EfConfigurationDefaults` для нужного приложения.
5. Если она должна появиться в существующих БД, добавьте в
   `AscLocal.Configuration.Shared/Migrations` миграцию, вставляющую строку.
6. Если операторы должны её редактировать, добавьте пару GET/PUT в соответствующий
   `*OptionsController` и `*OptionsService`.

## Справочник опций

### Datavizor (WebApi)

| Класс | Секция | Основные свойства |
|---|---|---|
| [CacheDurationOptions](../AscLocal.Configuration.Shared/Options/CacheDurationOptions.cs) | `CacheDurationOptions` | `Trends` (секунды, 30 в поставляемых значениях по умолчанию, валидируется в диапазон 10–300) |
| [ArchiveDataOptions](../AscLocal.Configuration.Shared/Options/AscLocal/ArchiveDataOptions.cs) | `ArchiveDataOptions` | `EnableGapFix` и `MaxAllowedGapLengthSeconds` (см. предупреждение выше — три источника расходятся), `CacheOverPeriodDurationSeconds` (300), `ChartHeadDurationSeconds` (900), `HighPrecisionChannelCodes` (засеяно как `[15074561]`, в `appsettings.json` отсутствует) |
| [CalculationChannelCodesSettingsOptions](../AscLocal.Configuration.Shared/Options/AscLocal/CalculationChannelCodesSettingsOptions.cs) | `CustomCalculationChannelCodesSettingsOptions` | 15 необязательных переопределений кодов каналов (вес на крюке, глубина забоя, давление в манифольде, …) |
| [SynchronizationClientConnectionOptions](../AscLocal.Configuration.Shared/Options/AscLocal/SynchronizationClientConnectionOptions.cs) | `SynchronizationClientConnectionOptions` | `Enabled`, `Url`, `HubName`, `MaxRetryDelaySecs`, `BatchSize`, `ResponseTimeoutSecs` |
| [CentralServerHubConnectionOptions](../AscLocal.Configuration.Shared/Options/AscLocal/CentralServerHubConnectionOptions.cs) | `CentralServerHubConnectionOptions` | `Enabled`, `IsCentral`, `Url`, `HubName`, `MaxRetryDelaySecs` |
| [DailyReportsGenerationOptions](../AscLocal.Configuration.Shared/Options/AscLocal/DailyReportsGenerationOptions.cs) | `ReportsGenerationConfig` | `CronTriggerExpression`, `PathToReportsDirectory`, `ArchiveDepthMonth` |

Плюс простые ключи `Auth:Enabled`, `AllowedHosts`, `Logging:*` и вся секция `Serilog`.

`ConnectionStrings:DefaultConnection` — единственный ключ, которого намеренно **нет** в
`EfConfigurationDefaults` и быть не может. Он нужен провайдеру, чтобы открыть ту самую БД, из
которой он потом прочитал бы значения по умолчанию. Ключ приходит из `appsettings.json` или
окружения. А `AddConfigurationFromDbForDatavizor` и
`AddConfigurationFromDbForSynchronizationServer` бросают `InvalidOperationException`, если его нет.

`CentralServerHubConnectionOptionsValidator` кодирует полезное правило:

- `Url` **обязателен** при `Enabled && !IsCentral` и **запрещён** при `IsCentral`;
- `MaxRetryDelaySecs` должен быть от 10 до 30;
- `HubName` обязателен всегда;
- `Url`, если задан, должен использовать схему `http`, `https`, `ws` или `wss`.

`WatcherConfiguration.PeriodInSecs` должен оставаться меньше
`PollOptions.PingHealthDurationSecs`. Иначе наблюдатель опрашивает медленнее, чем окно проверки
живости, которое он должен охранять. Это ожидание **нигде не проверяется**: оно сохранилось
только комментарием в `EfConfigurationDefaults`, а `WatcherOptionsValidator` проверяет простой
диапазон 5–30 с. Проверяйте вручную при изменении любого из значений.

`PollOptionsValidator` проверяет не одно свойство, а **восемь**, каждое своим диапазоном. Так что
«10–30» относится только к первому из них:

| Свойство | Допустимый диапазон |
|---|---|
| `PingHealthDurationSecs` | 10–30 с |
| `LostConnectionTimeout` | 1–10 |
| `ReceiveAnswerTimeout` | 100–10 000 мс |
| `MaxConnectionRetries` | 1–5 |
| `MaxReadRetries` | 0–3 |
| `InfoPollFrequencyInMins` | 1–30 |
| `ValuesPollFrequencyInSecs` | 1–5 |
| `ChannelInfoResetAfterLongConnectionLostTimeout` | 1–60 |

`CacheDurationOptions` общий у двух приложений: существуют и
`DatavizorCacheDurationOptionsService`, и `DevClientCacheDurationOptionsService`, — хотя в таблице
выше он указан только у Datavizor.

### SynchronizationServer

| Ключ | Смысл |
|---|---|
| `SyncHub:MaxMessageSizeMb` | `MaximumReceiveMessageSize` SignalR для `/synchronization` (10 в поставляемых значениях по умолчанию, при использовании умножается на 1024×1024) |
| `Serilog:*` | приёмники и уровни для этого хоста |
| `Logging:LogLevel:*`, `AllowedHosts` | для этого приложения тоже засеяны, той же формы, что у Datavizor |

### DevClient (опросник полевых приборов, настраивается отсюда)

| Класс | Секция | Основные свойства |
|---|---|---|
| [AppConfiguration](../AscLocal.Configuration.Shared/Options/DevClient/AppConfiguration.cs) | `AppConfiguration` | `DeviceOptions`, `ServerOptions`, `AutoCreateWellCards` |
| [DeviceOptions](../AscLocal.Configuration.Shared/Options/DevClient/DeviceOptions.cs) | вложенная | `ConnectionOptions`, `PollOptions`, `TransportProtocol` (`Unknown = -1`, `Tcp`, `Com`), `Series` (`Ive14`, `Ive23v08`, `Ive23v09`) |
| [ConnectionOptions](../AscLocal.Configuration.Shared/Options/DevClient/ConnectionOptions.cs) | вложенная | `IP`, `Port`, `ComPort`, `SerialNumberOrNetAddress` |
| [PollOptions](../AscLocal.Configuration.Shared/Options/DevClient/PollOptions.cs) | вложенная | частоты опроса, таймауты, число повторов, `PingHealthDurationSecs` |
| [ServerOptions](../AscLocal.Configuration.Shared/Options/DevClient/ServerOptions.cs) | вложенная | `Uri` (эндпоинт `DevClientHub`), `MaxTrendsSenderClientRetryDelaySecs` |
| [WatcherConfiguration](../AscLocal.Configuration.Shared/Options/DevClient/WatcherConfiguration.cs) | `WatcherConfiguration` | `PeriodInSecs`, валидируется в диапазон 5–30 с |

## Флаги, меняющие граф сервисов

| Флаг | Эффект при старте |
|---|---|
| `Auth:Enabled` | при `false` `UseAuthentication()` **не** добавляется, а политика авторизации по умолчанию становится «разрешить всё» |
| `SynchronizationClientConnectionOptions:Enabled` | регистрирует `SynchronizationClientHostedService` + `SynchronizationService` (`AddSyncServices`) |
| `CentralServerHubConnectionOptions:Enabled` и не `IsCentral` | регистрирует `TrendsToCentralServerClientHostedService` (`AddTrendsStreamingServices`) |
| `ASPNETCORE_ENVIRONMENT=Development` | страница исключений разработчика, Swagger без защиты и автоматический `Database.Migrate()` для обоих контекстов — **только в хосте WebApi** |

Что стоит знать про эти флаги:

- **`Auth:Enabled = false`.** `AddAuthentication()`/`AddIdentity()` регистрируются **в любом
  случае**: схема в контейнере есть, просто мидлвара её не исполняет. Эндпоинты с явным
  `[Authorize(Policy = ...)]` по-прежнему требуют свои роли, так что это не распахнутая дверь. См.
  [data-access-and-security.md](data-access-and-security.md).
- **`SynchronizationClientConnectionOptions:Enabled`.** Сам `UniqueTraceInstanceService`
  регистрируется этим же методом **безусловно**, до проверки флага — то есть флаг меняет граф не
  целиком.
- **`ASPNETCORE_ENVIRONMENT=Development`.** `AscLocal.Sync.Server` не мигрирует никогда и ни в
  каком окружении и даже не регистрирует `EfConfigurationDbContext`.

Про Swagger стоит уточнить, потому что хосты ведут себя противоположно:

| Хост | Когда Swagger смонтирован | Чем защищён |
|---|---|---|
| WebApi | **всегда**, `UseSwagger()`/`UseSwaggerUI()` вызываются безусловно | вне Development добавляется `SwaggerAuthMiddleware` (пускает только админа) |
| Sync.Server | **только в Development** | ничем |

То есть окружение в WebApi управляет не наличием Swagger, а наличием защиты перед ним.

> **Осторожно.** Провайдер БД добавляется последним, поэтому он перекрывает файл, окружение и
> командную строку. Для этих флагов два источника активно расходятся:
>
> - `appsettings.json` поставляется с `CentralServerHubConnectionOptions:Enabled = true` и адресом мониторинга;
> - засеянные значения по умолчанию — с `false` и другим адресом.
>
> То же верно для `SynchronizationClientConnectionOptions:Url`. Всегда смотрите строку в
> `configuration.configuration_values`, а не файл.

## Секреты

Строки подключения сейчас закоммичены в `appsettings.json` и в блок `variables:` CI. Считайте их
скомпрометированными. Для нового развёртывания берите переменные окружения или хранилище
секретов — см. [operations-and-deployment.md](operations-and-deployment.md#известные-проблемы).
