# Синхронизация

## Какую задачу она решает

Установка Datavizor находится на буровой с ненадёжной связью. У неё своя локальная БД с локально
генерируемыми идентификаторами. Центральная установка должна в итоге получить те же данные, но у
неё своё пространство идентификаторов, общее для многих площадок.

Поэтому синхронизация — это не репликация: каждую входящую сущность нужно **отобразить** из
«(установка, локальный id)» в локальный id на принимающей стороне, причём родители должны быть
отображены раньше детей. Эта таблица отображений — сердце всей подсистемы.

## Три стороны

| Сторона | Код | Роль |
|---|---|---|
| Клиент синхронизации | [SynchronizationClientHostedService.cs](../AscLocal.Core/Services/Synchronization/SynchronizationClientHostedService.cs) в `AscLocal.Core`, размещается в WebApi | читает локальные сущности, отправляет батчи, двигает указатели по ACK |
| Сервер синхронизации | [AscLocal.Sync.Server](../AscLocal.Sync.Server) | принимает батчи, отображает идентификаторы, пишет, подтверждает |
| Общий контракт | [AscLocal.Sync.Shared](../AscLocal.Sync.Shared) | `Batch`, типы сообщений, интерфейсы хабов |

Клиент работает только при `SynchronizationClientConnectionOptions:Enabled` равном `true`.

## Контракт передачи

[Batch.cs](../AscLocal.Sync.Shared/Batch.cs) — единица передачи *и* идемпотентности:

```csharp
[MessagePackObject]
class Batch { Guid Id; List<SyncMessageBase> Messages; }
```

[Interfaces.cs](../AscLocal.Sync.Shared/Interfaces.cs):

| Интерфейс | Метод |
|---|---|
| `IFromClientToServer` | `SendSyncMessagesAsync(Batch)` |
| `IFromServerToClient` | `ReceiveAck(Ack)` |
| `ISyncMessageWithDateTime` | маркер: несёт `DateTime` (клиент двигает указатель по времени) |
| `ISyncMessageWithUpdatedAt` | маркер: несёт `UpdatedAt` |

[SyncMessageBase.cs](../AscLocal.Sync.Shared/Messages/SyncMessageBase.cs) — абстрактный
`[MessagePackObject]` с **32 атрибутами `[Union(n, ...)]`** — полиморфизм MessagePack. Поля базы:

| Поле | Ключ | Смысл |
|---|---|---|
| `Guid UniqueTrace` | 0 | идентичность отправляющей установки Datavizor |
| `long UniqueTraceId` | 1 | собственный локальный id строки trace этой установки |

> **Индексы union — это версионируемый формат передачи.** Добавлять новый индекс в конец
> безопасно; вставка, перестановка или удаление ломает каждого клиента, который не развёрнут
> синхронно. Всегда добавляйте в конец.

В [Messages/](../AscLocal.Sync.Shared/Messages) 31 тип сообщения сущностей плюс `Ack`:

| Группа | Сообщения |
|---|---|
| Справочные данные | `RefWell`, `RefCluster`, `RefField`, `RefDevice`, `RefBrigade`, `RefDepartment`, `RefDailyParam`, `RefDrillingOperation`, `RefFluidType`, `RefBHAComponentType`, `RefWellWorkStatus`, `RefAutodrillingStatus`, `RefDeviceSetpointType` |
| Журнал скважины | `WellCard` (id — Ulid), `Stage`, `BHAComponentInfo`, `FluidInfo`, `DailyActivity`, `DailyGeneralInformation`, `Engineer`, `EngineerInStage`, `PlanRow`, `MeasurementRow` |
| Большой объём | `Channel`, `ChannelValue`, `Listcode`, `DeviceSetpoint`, `DeviceUsage`, `DrillingOperationValue`, `DailyParamValue` |
| Начальная загрузка | `UniqueTraceSyncMessage` — несёт только поля базы; устанавливает идентичность установки раньше, чем можно отображать что-либо ещё |

[Ack.cs](../AscLocal.Sync.Shared/Messages/Ack.cs) несёт `long? LastId`, `Ulid? LastUlid` и
`Guid BatchId`, плюс `[IgnoreMember] string ConnectionId`, используемый только для внутренней
маршрутизации сервера (никогда не сериализуется). Из двух полей идентификатора на деле
используется лишь `LastId`: клиент читает `ack.LastId ?? 0`, а свой Ulid-указатель двигает по
отправленному сообщению, а не по `LastUlid`.

У `ChannelValueSyncMessage` есть соглашение, которое стоит знать: `IsSegmentStart` вычисляется как
`DateTime.Millisecond == 999`.

## Конвейер на сервере

```mermaid
sequenceDiagram
    autonumber
    participant C as локальная установка<br/>(SynchronizationClientHostedService)
    participant H as SyncHub<br/>/synchronization
    participant QI as ProducerConsumerChannel#lt;SyncBatch#gt;<br/>unbounded, 1 читатель
    participant D as SyncBatchDispatcherHostedService
    participant M as BatchHandlerManager<br/>singleton
    participant B as BatchHandler<br/>один на ConnectionId
    participant S as MappingService<br/>scoped
    participant DB as PostgreSQL
    participant QA as ProducerConsumerChannel#lt;Ack#gt;
    participant A as AckSenderHostedService

    C->>H: SendSyncMessagesAsync(Batch{Id, Messages})
    Note over H: БД не трогает —<br/>только оборачивает и пишет в канал
    H->>QI: SyncBatch(ConnectionId, BatchId, Messages)
    QI->>D: ReadAsync
    D->>M: GetOrCreate(traceId, connectionId)
    M->>B: AddBatchAsync(batch) в личный канал

    Note over B: строго по порядку в пределах<br/>одного соединения
    B->>B: новый IServiceScope на каждый батч
    alt массовый тип (6 типов)
        B->>S: AddRangeReturningIdsAsync
        S->>DB: INSERT ... ON CONFLICT DO NOTHING
    else остальные типы
        loop по каждому сообщению
            B->>S: GetOrAddEntityReturningLocalIdentifierAsync
            S->>DB: транзакция на сущность
        end
    end

    B->>QA: Ack{BatchId, LastId/LastUlid}
    Note over B: _lastProcessedBatchId<br/>присваивается только здесь
    QA->>A: ReadAllAsync
    A-->>C: ReceiveAck(ack)
```

Почему он выглядит именно так:

- **Хаб не делает работу.** [SyncHub.cs](../AscLocal.Sync.Server/Realtime/SyncHub.cs) только
  оборачивает батч и пишет его в канал. Ни один вызов БД не выполняется в потоке хаба.
- **Один обработчик на соединение** даёт порядок в пределах установки без глобальной блокировки:
  батчи одной площадки обрабатываются строго по порядку, разные площадки — параллельно.
  [BatchHandlerManager.cs](../AscLocal.Sync.Server/Service/BatchHandlerManager.cs) — это
  `ConcurrentDictionary<connectionId, BatchHandler>` за методом
  `GetOrCreate(traceId, connectionId)`; `OnDisconnectedAsync` завершает и удаляет обработчик с
  10-секундной защитой. Каждый обработчик владеет каналом без ограничения размера и задачей-циклом
  и открывает новый `IServiceScope` на каждый батч.
- **Сужение возможностей.**
  [ProducerConsumerChannel.cs](../AscLocal.Sync.Server/Channels/ProducerConsumerChannel.cs)
  зарегистрирован дважды поверх одного экземпляра — как `IChannelProducer<T>` и
  `IChannelConsumer<T>`, — так что хаб может только писать, а диспетчер — только читать.

### Идемпотентность

Три независимых слоя, потому что переподключение посреди батча — норма, а не крайний случай:

```mermaid
graph TD
    IN["повторно присланный батч"]
    L1{"слой 1<br/>BatchId == _lastProcessedBatchId?"}
    SHORT["переотправить ACK,<br/>ничего не обрабатывать"]
    L2{"слой 2<br/>IsRef(тип)? — 15 типов"}
    FIND["поиск по полному совпадению строки:<br/>нашли → переиспользовать, нет → вставить"]
    L3["слой 3<br/>массовая вставка значений каналов:<br/>ON CONFLICT (listcode_id, date_time) DO NOTHING"]
    OTHER["журнал и телеметрия:<br/>таблица Mapping + ограничения БД"]

    IN --> L1
    L1 -- да --> SHORT
    L1 -- нет --> L2
    L2 -- да --> FIND
    L2 -- нет --> OTHER
    OTHER --> L3
```

Слой 1 покрывает **только** батч, который уже был подтверждён: батч, обработанный с ошибкой, в
`_lastProcessedBatchId` не попадает и при повторе обрабатывается с нуля. Реальную нагрузку
поэтому несут слои 2 и 3.

1. [BatchHandler.cs](../AscLocal.Sync.Server/Service/BatchHandler.cs) помнит
   `_lastProcessedBatchId`, но присваивает его **только после успешной отправки ACK**.
   Поэтому короткое замыкание покрывает ровно один случай: батч, который уже подтверждён и чей
   ACK просто отправляется повторно. Батч, обработанный с ошибкой, не запоминается вовсе и при
   повторе **обрабатывается заново с нуля**, поэтому реальную нагрузку несут слои 2 и 3.
2. Создание сущностей идёт через поиск «найти по полному совпадению строки, иначе вставить»,
   так что повторно присланная справочная строка не дублируется. Этот поиск (`searchDbContext`)
   подключён для типов, которые принимает `IsRef(...)`, — их пятнадцать: тринадцать типов `Ref*`
   **плюс `Channel` и `UniqueTrace`**; типы журнала и телеметрии вместо этого опираются на
   таблицу отображений и ограничения БД.
3. Массовая вставка значений каналов использует `ON CONFLICT (listcode_id, date_time) DO NOTHING`.

`BatchHandler` также отслеживает `OneOf<long, Ulid>? _lastProcessedLocalId` и подтверждает
только при ненулевом значении; признаки ошибки — отрицательный `long` и `Ulid.Empty`. Перед
решением об ACK они нормализуются в `null` **только на пути по отдельному сообщению** — массовый
путь присваивает `ids[^1]` как есть, так что отрицательный id из неудавшейся вставки диапазона
попадает в ACK.

### `MappingService`

[MappingService.cs](../AscLocal.Sync.Server/Service/MappingService.cs) — центральный и самый
тяжёлый класс подсистемы (~2100 строк). В нём два диспетчерских `switch`:
`GetOrAddEntityReturningLocalIdentifierAsync` для одиночных сущностей и
`AddRangeReturningIdsAsync` для массовых типов. Неизвестный тип сообщения бросает
`UnknownEntityException`.

**Таблица отображений.** [Mapping.cs](../AscLocal.Core/Models/Entities/Mapping.cs) с
[MappingConfiguration.cs](../AscLocal.Core/Models/EntityConfigurations/MappingConfiguration.cs):
составной первичный ключ `(DbTrace, EntityTypeId, LocalId, LocalUlid)`, внешний ключ на
`RefEntityType`, необязательные `GlobalId`/`GlobalUlid`, `CreatedAt`.

Одна таблица хранит оба вида идентификаторов. Перегрузки для `long` фильтруют по
`LocalUlid == Ulid.Empty`, перегрузки для `Ulid` — по `LocalId == 0`. Помните об этом, когда
пишете запрос к `Mapping` вручную.

**Идентичность установки.** [UniqueTrace.cs](../AscLocal.Core/Models/Entities/UniqueTrace.cs) —
это `long Id` + уникальный `Guid Unique`. На стороне клиента
[UniqueTraceInstanceService.cs](../AscLocal.Core/Services/Synchronization/UniqueTraceInstanceService.cs)
лениво читает или создаёт единственную строку, идентифицирующую эту установку. `EntityTypes`
(значения 1–35) находится в
[RefEntityType.cs](../AscLocal.Core/Models/Entities/RefEntityType.cs).

**Кэширование.** `IMemoryCache` с `SizeLimit = 10_000`, ключ
`mapping:{trace}:{entityType}:{localId}`, скользящее истечение 10 минут, защищено двойной
проверкой под `SemaphoreSlim(1,1)`. (Асимметрия, о которой стоит знать: перегрузка для `long`
перепроверяет кэш внутри блокировки, перегрузка для `Ulid` — нет.)

**Шаблон создания.** `GetOrAddEntityAsync<TMessage, TEntity>` параметризуется
`requiredMappingsSelector` (какие типы родительских сущностей уже должны быть отображены),
поиском `searchDbContext`, `entityFactory`, действием `addToDbContext` и необязательным
`updateEntity`. Вызов, нашедший существующее отображение и не имеющий `updateEntity`, сразу
возвращается; иначе он выполняется в явной транзакции, откатывается при сбое и возвращает `-1`.
`GetRequiredMappingsAsync` бросает `UnknownEntityException`, если отображения родителя нет, —
**именно эта проверка обеспечивает порядок «родитель раньше ребёнка»**, и именно поэтому порядок
отправки на клиенте — жёсткий контракт, а не оптимизация.

### Массовые пути

`ShouldUseRangeVersion(...)` — в
[BatchHandler.cs](../AscLocal.Sync.Server/Service/BatchHandler.cs), а не в `MappingService` —
направляет типы большого объёма `ChannelValue`, `Listcode`, `DeviceSetpoint`,
`DrillingOperationValue`, `MeasurementRow` и `PlanRow` с пути по отдельным сообщениям на
множественный: преобразовать все строки, отбросить те, чьи родители не отображены (посчитав
сбои по типам родителей в одну строку лога), затем вставить одним оператором внутри одной
транзакции. Те же шесть типов образуют `switch` в `AddRangeReturningIdsAsync`, поэтому оба
списка нужно поддерживать согласованными.

Значения каналов используют сырой SQL с параметрами-массивами, а не EF:

```sql
INSERT INTO CHANNELS_VALUES (...)
SELECT * FROM UNNEST(@listcodes, @datetimes, @values, @traces)
ON CONFLICT (listcode_id, date_time) DO NOTHING
```

после чего `ExecuteUpdateAsync` обновляет `RefDevice.LastConnectionDate` по каждому серийному
номеру. Преобразование выполняется параллельно через `Task.WhenAll`.

## Конвейер на клиенте

[SynchronizationClientHostedService.cs](../AscLocal.Core/Services/Synchronization/SynchronizationClientHostedService.cs)
реализует **оба** интерфейса хабов (он и отправляет, и принимает ACK).

```mermaid
flowchart TD
    START(["для каждого EntityTypes в _orderOfRequests<br/>(31 тип, от родителей к листьям)"])
    GET["SynchronizationService.Get*SyncMessages(batchSize, trace, ct)<br/>ограничено строкой Pointer"]
    EMPTY{"сообщения<br/>есть?"}
    SEND["batchId = Guid.NewGuid()<br/>зарегистрировать TaskCompletionSource&lt;Ack&gt;<br/>SendSyncMessagesAsync(batch)"]
    WAIT{"Task.WhenAny"}
    ERR["исключение при отправке"]
    BACK["Task.Delay(min(2^attempt, 30 с))<br/>ЕДИНСТВЕННЫЙ backoff"]
    TO["таймаут ACK (ResponseTimeoutSecs, 30 с)<br/>или потеря соединения"]
    RETRY["continue БЕЗ задержки"]
    ACK["получен Ack"]
    PTR["сдвинуть Pointer для этого типа"]
    NEXT(["следующий тип, Task.Delay(100)"])

    START --> GET --> EMPTY
    EMPTY -- нет --> NEXT
    EMPTY -- да --> SEND --> WAIT
    WAIT --> ERR --> BACK --> SEND
    WAIT --> TO --> RETRY --> SEND
    WAIT --> ACK --> PTR --> EMPTY

    style BACK fill:#d4edda,stroke:#2e8b57
    style RETRY fill:#f8d7da,stroke:#b22222
```

- **`_orderOfRequests`** — вручную упорядоченный `EntityTypes[]` из 31 элемента, обходящий дерево
  сущностей от родителей к листьям: `UniqueTrace` → справочные данные → `WellCard` / `Stage` /
  дочерние журнала → `Channel` / значения каналов. Он существует, чтобы удовлетворить проверку
  обязательных родителей на сервере. **Добавляя новый тип сущности, поставьте его в этот массив в
  правильное место.**

  Порядок не произволен — он повторяет граф обязательных родителей из
  `MappingService.GetLocalDependencyIdFromMessage`. Родитель должен быть отображён раньше, иначе
  сервер бросит `UnknownEntityException`:

  ```mermaid
  graph LR
      UT["UniqueTrace<br/>(шаг 1)"]
      DEP["RefDepartment"]
      BR["RefBrigade"]
      FL["RefField"]
      CLU["RefCluster"]
      WL["RefWell"]
      DVC["RefDevice"]
      WC["WellCard"]
      ST["Stage"]
      CHD["BHAComponentInfo<br/>FluidInfo<br/>DailyActivity<br/>DailyGeneralInformation<br/>EngineerInStage"]
      ENG["Engineer"]
      DU["DeviceUsage"]
      DPV["DailyParamValue"]
      VOL["Channel → Listcode → ChannelValue<br/>DeviceSetpoint, DrillingOperationValue"]

      UT --> DEP --> BR
      DEP --> FL --> CLU --> WL
      UT --> ST
      UT --> ENG
      ST --> CHD
      ENG --> CHD
      UT --> WC
      WC --> ST
      DVC --> DU
      BR --> DU
      UT --> DPV
      UT --> VOL

      style UT fill:#d4edda,stroke:#2e8b57
      style VOL fill:#cfe2ff,stroke:#1f4e99
  ```

  Четыре группы в самом массиве: `UniqueTrace` (1) → справочники (13) → журнал скважины (10) →
  объёмные данные (7).
- **Указатели.** [SynchronizationService.cs](../AscLocal.Core/Services/Synchronization/SynchronizationService.cs)
  — сторона чтения: по одному методу `Get*SyncMessages` на тип, каждый ограничен строкой
  [Pointer](../AscLocal.Core/Models/Entities/Pointer.cs)
  (`LastProcessedId`, `LastProcessedUlid`, `LastProcessedDateTime`, уникальна по `EntityTypeId`).
  По ACK указатель двигается по Ulid для `WellCardSyncMessage`, по `DateTime` для
  `ISyncMessageWithDateTime`, по `UpdatedAt` для `ISyncMessageWithUpdatedAt`, иначе — по
  `lastId` (который равен `0`, если в ACK нет идентификатора). Ветка выбирается по типу
  **последнего сообщения в батче**, поэтому батч никогда не должен смешивать типы сообщений.
  Но само *значение* даты берётся не у последнего сообщения, а как `Max(...)` по всему батчу
  (`SynchronizationClientHostedService.cs:395–414`) — то есть порядок сообщений внутри батча на
  сдвиг указателя не влияет, влияет только максимум.
- **Повтор при сбое — не везде одинаковый.** Экспоненциальная задержка
  `min(2^attempt, 30 с)` стоит **только** в `catch` вокруг `SendSyncMessagesAsync`, то есть
  срабатывает при ошибке самой отправки. Ветки «истёк `ResponseTimeoutSecs` в ожидании ACK» и
  «потеряно соединение» делают голый `continue` **без всякой задержки**: если сервер принимает
  батч, но не отвечает, клиент будет слать его заново вплотную. Это стоит помнить при разборе
  всплеска нагрузки на сервере синхронизации.
- **Значения каналов** намеренно ограничены одним батчем за проход, чтобы огромный накопленный
  объём телеметрии не вытеснял остальные типы сущностей.
- **Потеря соединения** обрабатывается заменяемым `CancellationTokenSource` плюс
  `WaitForConnectionAsync` (бюджет 30 секунд) поверх
  [InfiniteExponentialReconnectRetryPolicy](../AscLocal.Core/Services/InfiniteExponentialReconnectRetryPolicy.cs).

## Другое направление: живые тренды на центральный сервер

Это **отдельный механизм**, не часть протокола батчей. Живым значениям нужна малая задержка, а не
долговечность, поэтому они передаются потоком по `DesktopHub`, а не батчами с отображением.

```mermaid
graph LR
    J["TrendsOperationsJob<br/>раз в 1 с"]
    CH["Channel&lt;List&lt;DeviceTrendsWithOperation&gt;&gt;<br/><b>Bounded(100), DropOldest</b>"]
    T["TrendsToCentralServerClientHostedService<br/>проставляет Guid trace установки"]
    G["DesktopHub центральной установки<br/>GlobalServerHub.SendTrendsToCentralServer"]
    SUB{"GlobalServerSubs пуст?"}
    DROP(["тренды отбрасываются молча"])
    OUT["подписчики центральной установки"]

    J --> CH --> T -->|"JSON, не MessagePack"| G --> SUB
    SUB -- да --> DROP
    SUB -- нет --> OUT
    CH -.->|"отправитель не успевает →<br/>старые пакеты вытесняются"| DROP

    style DROP fill:#f8d7da,stroke:#b22222
```

**Этот путь негарантированный с двух сторон.** Канал объявлен как `Bounded(100)` с
`FullMode = DropOldest`: если отправитель отстаёт, самые старые пакеты трендов молча вытесняются
новыми. А на принимающей стороне `SendTrendsToCentralServer` сразу выходит, если на центральной
установке нет ни одного подписчика. Ни то, ни другое не логируется и не ретраится — в отличие от
протокола батчей, где потеря недопустима. Так и задумано: живым значениям нужна свежесть, а не
долговечность, долговечность обеспечивает синхронизация батчами по тем же данным.

[TrendsToCentralServerClientHostedService.cs](../AscLocal.Core/Services/Central/TrendsToCentralServerClientHostedService.cs)
читает `Channel<List<DeviceTrendsWithOperation>>`, наполняемый хабом приборов, проставляет в
каждый DTO `Guid` trace этой установки и вызывает `SendTrendsToCentralServer` на `DesktopHub`
центральной установки. Перед отправкой трендов он повторно отправляет карточки скважин при каждом
изменении набора серийных номеров приборов и не реже раза в 5 минут, чтобы центральный сервер мог
подписывать входящие значения.

Он сразу завершается, если `CentralServerHubConnectionOptions:Enabled` равно `false` **или**
`IsCentral` равно `true`. Принимающая сторона — файл
[GlobalServerHub.cs](../AscLocal.Core/Hubs/DesktopHub/GlobalServerHub.cs): это часть
(partial) `DesktopHub`, а не отдельный тип хаба, поэтому поиск класса `GlobalServerHub` ничего не
найдёт. Разрешение локальных id в глобальные кэширует `CentralServerChannelMappingCacheService`.
Заметьте также, что этот поток согласуется как JSON, а не MessagePack — см.
[realtime-signalr.md](realtime-signalr.md#исходящие-соединения-с-хабами).

## Добавление синхронизируемого типа сущности

1. Добавьте тип сообщения в [AscLocal.Sync.Shared/Messages](../AscLocal.Sync.Shared/Messages),
   унаследовав от `SyncMessageBase`, и **добавьте в конец** новый индекс
   `[Union(n, typeof(...))]` в `SyncMessageBase`.
2. Добавьте значение в `EntityTypes` в
   [Models/Entities/RefEntityType.cs](../AscLocal.Core/Models/Entities/RefEntityType.cs).
   Миграция здесь нужна **всегда**, а не «если нужно»: строки `RefEntityType` засеваются
   рефлексией по перечислению, поэтому новое значение — это новая строка посева, — плюс
   переэкспорт `main-schema.sql` (см. [database-and-migrations.md](database-and-migrations.md)).
3. Сервер: добавьте ветку в диспетчерский `switch` в `MappingService` и напишите соответствующий
   метод `GetOrAdd...` на основе `GetOrAddEntityAsync<TMessage, TEntity>`, объявив его
   обязательные отображения родителей. Если тип большого объёма, добавьте его также в
   `ShouldUseRangeVersion` в `BatchHandler` и в `switch` метода `AddRangeReturningIdsAsync`.
4. **Сервер, то, что легко упустить.** Ещё четыре `static switch` в том же файле не имеют
   поведения по умолчанию — каждый бросает `NotSupportedException` для неизвестного ему типа, во
   время выполнения, на первом же сообщении этого типа. Расширить нужно все четыре:

   | Член | На какой вопрос отвечает | Симптом, если забыли |
   |---|---|---|
   | `GetLocalPrimaryIdFromMessage<TMessage>` | удалённый id, который несёт сообщение | `NotSupportedException` на первом сообщении |
   | `GetLocalDependencyIdFromMessage<TMessage>` | id родителя по типу родительской сущности | `NotSupportedException` при разрешении родителей |
   | `GetGlobalIdFromEntity<TEntity>` | id для сохранения в строке `Mapping` | `NotSupportedException` при записи отображения |
   | `ShouldUseMappings` / `IsRef` | получает ли тип строку `Mapping` и ищется ли он по полному совпадению строки | исключения нет — молча нет строки отображения и нет дедупликации, то есть потеряна идемпотентность |

   Если сущность новая, добавьте также `DbSet<T>` в `ApplicationDbContext`.
5. Клиент: добавьте `Get<Type>SyncMessages` в `SynchronizationService`, ветку для `Pointer`,
   ветку в `switch` метода `GetMessagesAsync` и вставьте тип в `_orderOfRequests` **после** его
   родителей.
6. Оба конца нужно развёртывать вместе, либо, по меньшей мере, индексы union должны оставаться
   совместимыми.
7. Проверьте, запустив оба хоста с `SynchronizationClientConnectionOptions:Enabled = true` и
   наблюдая строки лога батчей и ACK (`BatchHandler` логирует время каждого батча,
   `MappingService` логирует число неотображённых родителей).
