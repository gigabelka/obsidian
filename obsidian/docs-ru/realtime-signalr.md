# Реальное время: хабы SignalR

## Хабы

```mermaid
graph TB
    DEV["полевой прибор<br/>(опросник DevClient)"]
    CL["desktop-клиент"]
    LOC["локальная установка<br/>(клиент центрального)"]
    LOGS["просмотрщик логов"]

    subgraph W["AscLocal.WebApi"]
        DH["/DesktopHub<br/>Hub&lt;IDesktopHub&gt;<br/>5 partial-файлов"]
        DCH["/DevClientHub<br/>Hub&lt;IDevClientHub&gt;"]
        SL1["/serilogs"]
    end
    subgraph S["AscLocal.Sync.Server"]
        SH["/synchronization<br/>SyncHub"]
        SL2["/serilogs"]
    end

    DEV -->|"MessagePack:<br/>SendTrends, SendDeviceInfo"| DCH
    CL -->|"подписки, JSON или MessagePack"| DH
    LOC -->|"SendTrendsToCentralServer,<br/>SendWellCardDtosToCentralServer"| DH
    LOC -->|"батчи сущностей, MessagePack"| SH
    SL1 --> LOGS
    SL2 --> LOGS
```

| Хаб | Маршрут | Хост | Назначение |
|---|---|---|---|
| [DesktopHub](../AscLocal.Core/Hubs/DesktopHub) | `/DesktopHub` | WebApi | живые тренды, буровые операции, суточные значения и время сервера для desktop-клиентов; также обмен локальный ↔ центральный сервер |
| [DevClientHub](../AscLocal.Core/Hubs/DevClientHub) | `/DevClientHub` | WebApi | входящие значения каналов и информация о приборе от опросника полевых приборов |
| Хаб Serilog | `/serilogs` | оба | потоковая передача логов в реальном времени (пакет `Serilog.Sinks.AspNetCore.App.SignalR`); метод у клиента — `ReceiveLogs` |
| [SyncHub](../AscLocal.Sync.Server/Realtime/SyncHub.cs) | `/synchronization` | Sync.Server | батчи сущностей от локальных установок — см. [synchronization.md](synchronization.md) |

Маршруты WebApi берутся из самих классов хабов и отображаются в
[Program.cs](../AscLocal.WebApi/Program.cs): `DesktopHub.Route` — статическое **свойство**,
`DevClientHub.Route` — `const`. На сервере синхронизации `/synchronization` — голый строковый
литерал в его собственном `Program.cs`, за которым нет константы: если вы его меняете, найдите
литерал поиском и поправьте также опцию `HubName` клиента.

Имя клиентского метода хаба логов задано в двух хостах по-разному: WebApi берёт его из
конфигурации (`Serilog:WriteTo:2:Args:HubMethod`), а Sync.Server зашивает строку `"ReceiveLogs"`
в коде. Поменяете значение в конфигурации — получите два хоста, говорящих разными методами.

## DesktopHub

`DesktopHub` — один `public partial class DesktopHub : Hub<IDesktopHub>`, разнесённый по пяти
файлам по функциональности. Публичные методы каждой части — это то, что клиенты могут вызывать:

| Файл | Методы, вызываемые клиентом |
|---|---|
| [MainDesktopHub.cs](../AscLocal.Core/Hubs/DesktopHub/MainDesktopHub.cs) | `OnConnectedAsync`, `OnDisconnectedAsync` (очищает каждый словарь подписок **и** идентификаторы карточек скважин соединения), `CheckContentLanguage`, `AddOrUpdateLanguageSub`, `RemoveLanguageSub` |
| [TrendsOperationsHub.cs](../AscLocal.Core/Hubs/DesktopHub/TrendsOperationsHub.cs) | `AddOrUpdateDeviceTrendsAndOperationsSub(string[] devicesIds)`, `RemoveDeviceTrendsAndOperationsSub` |
| [DailyValuesHub.cs](../AscLocal.Core/Hubs/DesktopHub/DailyValuesHub.cs) | `AddOrUpdateDeviceDailyValuesSub(string[] devicesIds)`, `RemoveDeviceDailyValuesSub` |
| [GlobalServerHub.cs](../AscLocal.Core/Hubs/DesktopHub/GlobalServerHub.cs) | `AddOrUpdateCentralServerDeviceTrendsSub(string[] devicesIds)`, `AddOrUpdateNotifySub`, `RemoveCentralServerDeviceTrendsSub`, `RemoveNotifySub`, `SendTrendsToCentralServer(DeviceTrendsWithOperation)`, `SendWellCardDtosToCentralServer(List<WellCardExtendendDto>)`, `RemoveDevicesFromCentralServer(List<string>)` |
| [PermanentConnectHub.cs](../AscLocal.Core/Hubs/DesktopHub/PermanentConnectHub.cs) | `AddPermanentConnectSub`, `RemovePermanentConnectionSub` |

`GlobalServerHub.cs` — это **принимающая** сторона потока на центральный сервер: на центральной
установке эти методы вызывают локальные установки. Отправляющая сторона —
[TrendsToCentralServerClientHostedService.cs](../AscLocal.Core/Services/Central/TrendsToCentralServerClientHostedService.cs),
которая разрешает имена методов через `nameof` относительно `DesktopHub`: переименуете метод
там — компилятор рассогласование на другом конце провода *не* поймает, а в рамках одной сборки
две стороны согласует только `nameof`.

### Контракт «сервер → клиент»

[IDesktopHub.cs](../AscLocal.Core/Hubs/DesktopHub/IDesktopHub.cs) — обратите внимание на
намеренно строчные имена методов, совпадающие с JavaScript-клиентом:

| Метод | Полезная нагрузка |
|---|---|
| `updateDeviceTrends` | `IEnumerable<DeviceTrendsDto>` |
| `updateDeviceDailyValues` | `IEnumerable<DeviceDailyValuesDto>` |
| `updateDrillingOperations` | `IEnumerable<CurrentDrillingOperationDto>` |
| `showContentLanguage`, `showContentLanguageBySub` | `string` |
| `showServerTime` | `DateTime` |
| `notifyDeviceListUpdated` | — |

### Подписки — это не группы SignalR

Хаб **не** использует `Groups.AddToGroupAsync`. Вместо этого он пишет в
[IDesktopHubSubStore](../AscLocal.Core/Hubs/DesktopHub/Subscribers/IDesktopHubSubStore.cs) —
singleton с шестью `ConcurrentDictionary<connectionId, TSub>`:

| Словарь | Тип подписки |
|---|---|
| `ContentLanguageSubs` | `Subscriber` |
| `TrendsOperationsSubs` | `TrendsOperationsSub` (несёт список серийных номеров приборов) |
| `DailyValuesSubs` | `DailyValuesSub` |
| `GlobalServerSubs` | `GlobalServerSub` |
| `GlobalNotifySubs` | `NotifySubscriber` |
| `PermaConnectSubs` | `Subscriber` |

Рассылка поделена между заданиями Quartz и хабом, и это разделение неочевидно. Задания из
[AscLocal.Core/Jobs/SignalR](../AscLocal.Core/Jobs/SignalR) обходят **три** из шести словарей,
читают singleton-кэши и отправляют нужным идентификаторам соединений:

| Словарь | Кто рассылает | Периодичность |
|---|---|---|
| `TrendsOperationsSubs` | `TrendsOperationsJob` | каждую 1 с |
| `PermaConnectSubs` | `TimeSendingJob` | каждую 1 с |
| `DailyValuesSubs` | `DailyValuesJob` | каждые 5 мин (его кэш отдельно прогревает `DailyValuesCacheUpdatingJob`, каждые 15 мин) |
| `GlobalServerSubs` | сам хаб, в `GlobalServerHub.cs` | при каждом входящем `SendTrendsToCentralServer` |
| `GlobalNotifySubs` | сам хаб, в `GlobalServerHub.cs` | **только** из `SendWellCardDtosToCentralServer` |
| `ContentLanguageSubs` | сам хаб, только `Clients.Caller` | по запросу |

Так что утверждение «хаб никогда ничего не отправляет сам» неверно: весь поток на центральный
сервер и уведомления исходят из методов хаба. Чего хаб не делает никогда — это *запланированной*
рассылки.

Две особенности `GlobalServerHub.cs`, которые видны только в коде:

- `notifyDeviceListUpdated` рассылается подписчикам **лишь** из
  `SendWellCardDtosToCentralServer`. Метод `RemoveDevicesFromCentralServer` список приборов
  меняет (`RemoveWellCardDtos`), но подписчиков об этом **не уведомляет** — удалённый прибор
  останется в списке у клиента до следующей отправки карточек. Третий вызов того же метода —
  одиночный `Clients.Caller` внутри `AddOrUpdateNotifySub`, то есть не рассылка, а ответ
  подписавшемуся.
- `SendTrendsToCentralServer` начинается с `if (_subStore.GlobalServerSubs.IsEmpty) return;`.
  На центральной установке, где никто не подписан, **входящие тренды от локальных установок
  молча отбрасываются**. Это не ошибка приёма и не попадёт в логи.

Полный цикл жизни подписки на тренды выглядит так:

```mermaid
sequenceDiagram
    autonumber
    participant C as desktop-клиент
    participant H as DesktopHub
    participant S as IDesktopHubSubStore<br/>(singleton)
    participant J as TrendsOperationsJob
    participant K as кэши

    C->>H: connect /DesktopHub
    H->>H: OnConnectedAsync — только логирует
    C->>H: AddOrUpdateDeviceTrendsAndOperationsSub(["SN-1","SN-2"])
    H->>S: TrendsOperationsSubs[connectionId] = {SN-1, SN-2}

    loop каждую 1 с, пока соединение живо
        J->>S: перебрать TrendsOperationsSubs
        J->>K: значения по SN-1, SN-2
        J->>H: Clients.Client(connectionId)
        H-->>C: updateDeviceTrends + updateDrillingOperations
    end

    C->>H: disconnect
    H->>S: OnDisconnectedAsync чистит все 6 словарей<br/>и карту _connectionCardIds
```

Почему так устроено: подписка несёт *серийные номера приборов*, нужные соединению; плановая
отправка управляется фиксированным тактом, а не поступлением данных, а полезная нагрузка
собирается один раз за такт из кэшей в памяти. Группы не могут выразить список приборов для
каждого соединения, а чтение из БД на каждый секундный такт в секунду бы не уложилось.

Практическое следствие: **`OnDisconnectedAsync` обязан удалять соединение из каждого словаря**,
иначе задания продолжат собирать полезную нагрузку для мёртвых соединений. Сейчас он очищает
все шесть плюс карту идентификаторов карточек скважин по соединениям, которую заполняет
`GlobalServerHub.cs`. Если вы добавляете новый вид подписки, добавьте его в хранилище, в очистку
в `MainDesktopHub.cs` и туда, что его рассылает, — задание в `Jobs/SignalR` для плановой
рассылки или сам метод хаба для событийного трафика (см. таблицу выше).

## DevClientHub

[DevClientHub.cs](../AscLocal.Core/Hubs/DevClientHub/DevClientHub.cs) —
`Hub<IDevClientHub>, IDevClientHub`, входящий путь для полевых приборов:

| Метод | Направление | Полезная нагрузка |
|---|---|---|
| `SendDeviceInfo` | прибор → сервер | [DeviceInfoMessage](../AscLocal.Core/Hubs/DevClientHub/Messages/DeviceInfoMessage.cs) |
| `SendTrends` | прибор → сервер | [ChannelValuesMessage](../AscLocal.Core/Hubs/DevClientHub/Messages/ChannelValuesMessage.cs) |
| `SendShutdownSignal()` | сервер → прибор | — |
| `SendHealthCheckPing()` | сервер → прибор | возвращает `bool` |

Интерфейс общий для обоих концов, поэтому класс хаба обязан реализовать все четыре метода — но
два члена «сервер → прибор» в хабе **бросают `NotSupportedException`**. Их вызывают только через
`IHubContext<DevClientHub>` на сервере, который отправляет их прибору; вызов на экземпляре хаба —
ошибка программиста, и исключение об этом говорит.

Оговорка об адресации: `DevClientHub.Client()` выбирает «какой-то» опросник
(`_hubClients.FirstOrDefault().Value`), но
[DevClientOptionsController.cs](../AscLocal.WebApi/Controllers/DevClientOptionsController.cs)
отправляет `SendShutdownSignal` через `Clients.All` — то есть **всем** подключённым опросникам
сразу, а не выбранному. При одном приборе на установке разницы нет, при нескольких — есть.

Входящие значения попадают в `TrendsProcessingService`, который заполняет singleton-кэши
(`DeviceInfoCacheService`, `DeviceTrendsCacheService`, `AdditionalChannelsValuesCacheService`,
`OperationsCacheService`). Ничто на этом пути не пишет в БД синхронно. Очередь
`Channel<List<DeviceTrendsWithOperation>>`, которую читает отправитель на центральный сервер,
наполняется шагом позже — заданием `TrendsOperationsJob`, а не сервисом обработки.

Две особенности этого хаба легко упустить:

- Он держит **статический** `ConcurrentDictionary<connectionId, DevClientHubClient>`
  подключённых опросников, а `Client()` возвращает `_hubClients.FirstOrDefault().Value` — первую
  произвольную запись. Поэтому проверка живости и сигнал остановки адресуются *какому-то*
  опроснику, а не выбранному: конструкция предполагает один опросник приборов на установку.
  Свойство `ConnectionClient` обращается к этому словарю напрямую по индексу, так что при
  отсутствии записи бросает `KeyNotFoundException`, а не возвращает null.
- Порядок вызовов — неявный контракт: `SendTrends` бросает `HubException`, если `DeviceInfo` не
  задан, поэтому прибор должен сначала вызвать `SendDeviceInfo`.

`SendHealthCheckPing` обслуживает
[DevClientHealthCheck.cs](../AscLocal.Core/Health/DevClientHealthCheck.cs), который сообщает
задержку обмена с подключённым опросником через `GET /_health`. Учтите: `/_health` в **обоих**
хостах объявлен с `.RequireHost("localhost", "127.0.0.1")`, то есть снаружи недоступен — внешний
мониторинг этим эндпоинтом опрашивать нельзя, только локальный агент на той же машине. См.
[operations-and-deployment.md](operations-and-deployment.md#проверки-здоровья).

Конфигурация прибора передаётся в обратную сторону: `DevClientOptionsController` записывает
строки DevClient в таблицу конфигурации и уведомляет прибор по этому хабу. См.
[configuration.md](configuration.md).

## Протоколы: JSON и MessagePack

Оба протокола включены для каждого хаба, настраиваются в `ConfigureAndAddSignalR` в
[ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs):

- **JSON** — `ReferenceHandler.IgnoreCycles`, null пропускаются, плюс
  [ExceptionJsonConverter.cs](../AscLocal.Core/ExceptionJsonConverter.cs).
- **MessagePack** — `CompositeResolver.Create(UlidMessagePackResolver.Instance, NativeDateTimeResolver.Instance, NativeGuidResolver.Instance, StandardResolver.Instance)`
  с `MessagePackSecurity.UntrustedData`. `NativeDateTimeResolver` обеспечивает неизменность
  значений `timestamp without time zone` при передаче туда и обратно; `UlidMessagePackResolver`
  обрабатывает идентификаторы карточек скважин.
- `EnableDetailedErrors = true`.

Ограничения размера сообщений (`MaximumReceiveMessageSize`):

| Хаб | Лимит | Где задан |
|---|---|---|
| `DesktopHub` | 128 КБ | `ConfigureAndAddSignalR` |
| `DevClientHub` | 1 МБ | `ConfigureAndAddSignalR` |
| `SyncHub` | `SyncHub:MaxMessageSizeMb`, по умолчанию 10 МБ | [AscLocal.Sync.Server/DI.cs](../AscLocal.Sync.Server/DI.cs) |

> Один и тот же набор резолверов настраивается в **трёх** местах: `ConfigureAndAddSignalR`,
> [SynchronizationClientHostedService.cs](../AscLocal.Core/Services/Synchronization/SynchronizationClientHostedService.cs)
> и [AscLocal.Sync.Server/DI.cs](../AscLocal.Sync.Server/DI.cs). Если вы меняете резолверы,
> меняйте все три, иначе два конца разойдутся во время выполнения с ошибкой десериализации, а
> не с ошибкой компиляции.

## Исходящие соединения с хабами

Там, где этот сервер выступает *клиентом* SignalR (клиент синхронизации, отправитель трендов на
центральный сервер), соединение использует
[InfiniteExponentialReconnectRetryPolicy.cs](../AscLocal.Core/Services/InfiniteExponentialReconnectRetryPolicy.cs):
задержка `min(MaxRetryDelaySecs, 2^n)` плюс джиттер, повторы бесконечно. Размыкателя цепи и пути
«сдаться» нет намеренно — буровая может быть недоступна часами.

Два исходящих соединения **не** используют один протокол:

| Клиент | Протокол |
|---|---|
| [SynchronizationClientHostedService.cs](../AscLocal.Core/Services/Synchronization/SynchronizationClientHostedService.cs) | MessagePack с набором резолверов выше (он ещё раз вызывает `AddMessagePackProtocol()` без настроек перед настроенным вызовом — избыточно, побеждает последняя регистрация) |
| [TrendsToCentralServerClientHostedService.cs](../AscLocal.Core/Services/Central/TrendsToCentralServerClientHostedService.cs) | **JSON** — он ни разу не вызывает `AddMessagePackProtocol`, поэтому поток трендов на центральный сервер согласуется как JSON |

Имена методов в этом исходящем потоке разрешаются через `nameof` относительно `DesktopHub`,
поэтому переименование метода хаба переименовывает и вызов по сети.

> **Ловушка пространств имён.** Класс хаба находится в пространстве имён
> `AscLocal.Core.DesktopHub`, а `IDesktopHub` и типы подписчиков — в
> `AscLocal.Core.Hubs.DesktopHub`. Поэтому задания записаны как
> `IHubContext<DesktopHub.DesktopHub, IDesktopHub>`.
