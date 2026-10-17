# План обучения: C#/.NET через реверс-инжиниринг datavizor-server

> **Цель.** За 8 недель выйти на уровень, при котором я самостоятельно прохожу весь путь запроса —
> HTTP → ASP.NET Core → бизнес-логика → EF Core → SQL → ответ клиенту — умею объяснить каждое
> звено и внести изменение в реальный бэкенд.
>
> **Способ.** Не «язык → фреймворк → БД → проект», а наоборот: **сначала разобрать работающую
> систему**, понять слои, модули, взаимодействия и технологии, и только потом брать синтаксис C#
> и ООП — уже зная, какую задачу каждая конструкция решала.
>
> **Горизонт:** 2026-10-19 → 2026-12-13. **Бюджет:** ~20 ч/нед, ≈160 часов.
> **Фаза 1** — недели 1–3, разбор. **Фаза 2** — недели 4–8, язык и глубина.
>
> **Где ведутся заметки:** Obsidian, vault `c:\MyProjecs\obsidian\obsidian\`, папка `Обучение .NET\`.
> Рабочее место фазы 1 — `Обучение .NET/05-Реверс-инжиниринг/`.

---

## 1. Почему так, а не классически

1. **Мотивация идёт от системы.** После 8 лет коммерческой разработки учить `for` и классы в
   вакууме — потеря недели. Вопрос «почему здесь синглтон, а не scoped» сам приводит к теме.
2. **Я уже знаю эту систему снаружи.** Её API-контракты и бизнес-логику я использовал с фронтенда.
   Это стартовое преимущество, которого не даст ни один учебный проект.
3. **Архитектурное понимание — то, что отличает senior от джуна** и чего нельзя нагнать за
   неделю перед интервью. Синтаксис нагоняется, понимание устройства продакшн-системы — нет.
4. **Результат фазы 1 — собственные схемы**, с которыми можно рассказывать проект. Это сильнее
   пересказа чужой документации.
5. **Язык изучается точечно.** К неделе 4 уже видно, какие конструкции в этом коде реально
   работают, а какие в нём не встречаются вообще.

### Честная оговорка: условие входа

Читать C# совсем без языка нельзя. `OneOf<ClusterDto, NotFound>`, `IQueryable<T>` с
extension-методами, `partial class`, `Hub<IDesktopHub>`, `async Task<ActionResult<T>>` — это не
угадывается из опыта TypeScript. Поэтому неделя 1 открывается блоком **читательской грамотности**
(2 дня, ~8 ч): не синтаксис для письма, а умение *читать* объявления. Это нотация перед чтением
схемы, а не отступление от замысла. Писать код начинаем в фазе 2.

## 2. Метод разбора

Три инструмента, в этом порядке приоритета:

| Инструмент | Что даёт | Чем опасен |
|---|---|---|
| **Динамика** — запустить и наблюдать | факты: что реально происходит, в каком порядке, с какими данными | медленно, видно только то, что выполняется |
| **Статика** — читать код и искать по нему | полную картину, включая неисполняемые ветки | легко утонуть; 2129 строк `MappingService` не читаются подряд |
| **Документация** — `docs-ru/`, 6 ADR | готовые ответы и обоснования решений | **обесценивает разбор, если открыть слишком рано** |

### Главное правило: гипотеза до документации

`docs-ru/` и ADR — **проверка, а не источник**. Читаются в конце недели, после того как гипотеза
сформулирована и проверена экспериментом. Если открыть раньше, реверс-инжиниринг вырождается в
чтение документации, то есть в обычное обучение с другим порядком глав.

Отсюда ключевой артефакт фазы 1 — **журнал гипотез** (`05-Реверс-инжиниринг/Журнал гипотез.md`):

```
Гипотеза: значения приборов кладутся в БД, а десктоп читает их запросом.
Проверил: breakpoint в контроллерах — не срабатывает; EF-логи при подключении прибора пустые.
Документация (ADR 0001): значения живут в singleton-кэшах, Quartz раз в секунду рассылает их.
Расхождение: я искал чтение, а система построена на push. БД на горячем пути не участвует.
```

Расхождения ценнее попаданий: именно они показывают, где моя фронтенд-интуиция подводит. И это
же лучший материал для собеседования — демонстрирует способ думать, а не выученный факт.

## 3. Инструментарий наблюдения

| Инструмент | Как и что смотреть |
|---|---|
| **Swagger** | `http://localhost:5000/swagger` — вся REST-поверхность, 35 контроллеров, схемы DTO. Запросы отправляются прямо оттуда |
| **Дебаггер** | точки останова в контроллере, сервисе, Quartz-задании, хабе; Step Into по слоям; окно Call Stack — готовая диаграмма вызова |
| **Логи EF (SQL)** | по умолчанию **не видно**: `Microsoft.EntityFrameworkCore` стоит на `Error`. Локально опустить до `Information` → видно генерируемый SQL. `EnableSensitiveDataLogging` не включён, значения параметров скрыты |
| **`/serilogs`** | SignalR-хаб живых логов, подключиться клиентом SignalR |
| **`/_health`** | состояние БД и DevClient; доступен только с localhost (`.RequireHost`) |
| **PostgreSQL напрямую** | `psql`: `\dt` список таблиц, `\d <table>` структура и индексы, `information_schema`, `EXPLAIN ANALYZE` для планов |
| **Rider / Visual Studio** | Find Usages, Call Hierarchy, Type Hierarchy — главные инструменты статики. По `.csproj` → граф зависимостей проектов |
| **Поиск по коду** | ищем не имена, а *следы*: `AddSingleton`, `AddHostedService`, `: Hub<`, `IJob`, `virtual` — каждый такой поиск даёт список однотипных мест |

## 4. Безопасность локального запуска

Проверить **до** первого запуска — иначе локальный инстанс начнёт говорить с боевым контуром:

- [ ] **`CentralServerHubConnectionOptions:Enabled` = `true` в базовом `appsettings.json`**, и URL
      там боевой. `appsettings.Development.json` переопределяет **только строку подключения**,
      остальное наследуется. Заглушить локально, иначе инстанс начнёт стримить тренды на
      продакшн-сервер.
- [ ] **Локальные переопределения — переменными окружения, а не правкой файлов.**
      `appsettings.json` и `appsettings.Development.json` отслеживаются git; правка даёт diff и
      риск закоммитить. Формат: `CentralServerHubConnectionOptions__Enabled=false`,
      `Logging__LogLevel__Microsoft.EntityFrameworkCore=Information`.
- [ ] **В `appsettings.json` лежит строка подключения к общей БД с учётными данными.** Не трогать,
      не копировать в заметки, локально работать только со своей БД.
- [ ] **Development-строка подключения указывает на локальный PostgreSQL** (`localhost:5432`,
      база `datavizor`). Поднять свой экземпляр, не переиспользовать чужой.
- [ ] **В Development `ApplyMigraions()` накатывает миграции обоих контекстов при старте** — и
      только в WebApi. То есть пустая локальная БД сама получит всю схему. `Sync.Server` не
      накатывает ничего.
- [ ] **Quartz работает раз в секунду** → логи шумные. Это не поломка, а наблюдаемый факт
      горячего пути.
- [ ] **`SynchronizationClientConnectionOptions:Enabled` = `false`** по умолчанию. Включать
      осознанно, на неделе 3, вместе со вторым хостом.
- [ ] После фазы 1 `git status` не должен показывать изменённых `appsettings*.json`. Этот файл
      (`PLAN.md`) — личный артефакт и в репозитории уже есть, его правки нормальны. Любой другой
      изменённый отслеживаемый файл означает, что настройку сделали правкой файла вместо
      переменной окружения.

---

# ФАЗА 1. Разбор системы (недели 1–3)

**Правило всех трёх недель: код не пишем.** Результат недели — схемы и заметки, а не коммиты.
Единственное исключение — локальные переменные окружения и уровни логирования.

## Неделя 1 (19–25.10) — Чёрный ящик: топология и границы

### Дни 1–2: читательская грамотность C# (~8 ч)

Цель — понимать, что написано, **не умея это написать**. Источник — сам код, не курс. Берём пять
коротких файлов и разбираем построчно, выписывая каждую непонятную конструкцию:

| Файл | Что из нотации встретится |
|---|---|
| [FluidTypeDto.cs](AscLocal.Core/Services/RefServices/FluidType/FluidTypeDto.cs) | `record`, позиционные параметры, nullable `?` |
| [IUserAccessor.cs](AscLocal/Services/IUserAccessor.cs) | интерфейс, сигнатуры методов |
| [ServiceBase.cs](AscLocal/Services/ServiceBase.cs) | дженерики с двумя параметрами, ограничения `where`, protected-поля |
| [FluidTypeMapper.cs](AscLocal.Core/Models/Mapper/FluidTypeMapper.cs) | `static class`, extension-методы (`this` в параметре), LINQ-цепочка |
| [TimeSendingJob.cs](AscLocal.Core/Jobs/SignalR/TimeSendingJob.cs) | `async Task`, конструктор с инъекцией, атрибуты, реализация интерфейса |

Минимум нотации, который нужен: объявление класса и интерфейса; `record` против `class`;
дженерик `<T>` и ограничение `where`; атрибут `[Something]`; `async Task<T>` и `await`;
extension-метод; `partial class`; `OneOf<A, B>`; `virtual`; `?`, `!`, `=>`.

### Дни 3–5: система снаружи

1. **Поднять и запустить.** Локальный PostgreSQL → проверить чеклист раздела 4 →
   `dotnet run --project AscLocal.WebApi --launch-profile "WebApi.DEVELOPMENT"`. Убедиться, что
   схема накатилась в пустую базу сама. Отдельно запустить `Sync.Server` (профиль `http`,
   `localhost:5292`). Открыть оба Swagger, `/_health`, подключиться к `/serilogs`.
2. **Топология.** Сколько процессов; какие порты; какие протоколы (REST, SignalR с JSON и
   MessagePack); кто инициирует соединение в каждой паре; что у процессов общее. → `Карта топологии`
3. **Поверхность API.** 35 контроллеров сгруппировать по областям **по именам и сигнатурам, не
   читая реализацию**. Хабы — по их интерфейсам (`IDesktopHub`, `IDevClientHub`). Вопрос к каждой
   группе: это справочник, журнал, телеметрия, отчёты или администрирование?
4. **Схема БД как артефакт.** `psql`: сколько таблиц, какие самые «тяжёлые» по назначению, где
   составные ключи, какие индексы. Зафиксировать расхождение: **44 `DbSet<>` в контексте,
   47 файлов сущностей, 57 `CREATE TABLE` в схеме** — выдвинуть гипотезу, откуда разница.
   → `Схема БД — археология`
5. **Инвентарь технологий.** `Directory.Packages.props`: для каждого значимого пакета ответить
   «какую задачу решает и что заменяет в моей фронтенд-картине мира». → `Инвентарь технологий`

| Пакет | Роль | Ближайший аналог из моего опыта |
|---|---|---|
| EF Core + Npgsql | ORM и доступ к PostgreSQL | Prisma / TypeORM |
| SignalR + MessagePack | двусторонний realtime-транспорт | socket.io / нативный WebSocket |
| Quartz | планировщик заданий внутри процесса | cron / node-cron |
| Serilog | структурное логирование | pino / winston |
| `OneOf` | результат-объединение вместо исключений | discriminated union |
| ASP.NET Core Identity | пользователи, роли, claims | passport + своя схема |
| `Ulid` | сортируемый идентификатор | ulid в npm |
| MiniExcel | генерация xlsx | exceljs |
| Swashbuckle | OpenAPI из кода | swagger-jsdoc |

### Контрольные вопросы недели 1

Отвечать **до** сверки, письменно, в `Контрольные вопросы`:

1. Сколько процессов составляют систему и зачем их два, если БД одна?
2. Кто кому «звонит», когда к системе подключается полевой прибор?
3. Почему `/_health` доступен только с localhost, а Swagger — нет?
4. При первом запуске в пустой базе появился администратор, которого никто не создавал. Откуда?
5. Какие два протокола сериализации используются в хабах и почему не один?

### Сверка в конце недели 1

`docs-ru/getting-started.md`, `docs-ru/architecture.md` (первая половина),
`docs-ru/api-surface.md`. Расхождения — в журнал гипотез.

---

## Неделя 2 (26.10–01.11) — Белый ящик: слои и монтажная схема

1. **Граф зависимостей проектов.** Построить самому по `ProjectReference` в семи `.csproj`,
   нарисовать стрелками, затем сверить с `Контрольные ответы`. Вопросы: какие зависимости здесь
   осознанное решение, а какие — компромисс? Почему проект с бизнес-логикой знает и про Identity,
   и про wire-контракт синхронизации? Что было бы, если развернуть одну из стрелок?
   → `Граф зависимостей проектов`
2. **DI как монтажная схема системы.** Сначала [AscLocal.Sync.Server/DI.cs](AscLocal.Sync.Server/DI.cs)
   (122 строки, с русскими комментариями, читается целиком), затем
   [ServiceCollectionExtensions.cs](AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) (470).
   Выписать: какие сервисы зарегистрированы синглтонами и почему именно эти; где регистрация
   через фабрику и зачем (это декоратор); какие hosted services стартуют и от каких флагов
   конфигурации это зависит.
   **Вывод недели:** состав работающей системы определяется не только кодом, но и конфигурацией.
3. **Трассировка холодного пути.** Breakpoint в
   [FluidTypesController](AscLocal.WebApi/Controllers/FluidTypesController.cs), запрос из Swagger,
   Step Into до обращения к БД. Включить EF-логи локально — увидеть сгенерированный SQL. Затем то
   же для [ClusterController](AscLocal.WebApi/Controllers/ClusterController.cs) и **заметить
   разницу в SQL**: откуда взялось условие, которого нет в коде контроллера? Сначала гипотеза,
   потом поиск по коду.
4. **Трассировка горячего пути.** Убедиться, что значения приборов идут **не** через контроллеры:
   найти, куда попадает присланное в `DevClientHub`, и кто это потом рассылает. Breakpoint в
   Quartz-задании — проверить, что оно срабатывает раз в секунду. Вопрос: почему рассылает
   задание, а не сам хаб?
5. **Конфигурация: источники и приоритет.** Откуда берётся значение опции — `appsettings.json`,
   `appsettings.Development.json`, переменные окружения, таблица `ConfigurationValue` в БД.
   **Эксперимент:** поменять значение в таблице и посмотреть, что победит. Найти, что происходит,
   если для приложения в таблице строк нет вообще.
6. **Две диаграммы последовательности** — холодный и горячий путь, своими руками, без подглядывания
   в документацию. → `Два пути данных`

### Контрольные вопросы недели 2

1. Почему кэши зарегистрированы синглтонами, а сервисы данных — нет? Что сломается при обратном?
2. Почему рассылку подписчикам делает Quartz-задание, а не хаб в момент получения значения?
3. Что произойдёт с системой при `Auth:Enabled=false`? Какие именно вызовы в пайплайне исчезнут?
4. Откуда в SQL-запросе `ClusterController` появилось условие, которого нет в коде контроллера?
5. Я добавил новую опцию в `appsettings.json`, развернул на чистую БД — её значение не применилось.
   Почему?
6. Где в системе есть декоратор и что он добавляет к обёрнутому сервису?

### Сверка в конце недели 2

`docs-ru/architecture.md` целиком, `docs-ru/configuration.md`,
ADR [0001](docs-ru/adr/0001-caches-on-hot-path.md), ADR [0003](docs-ru/adr/0003-configuration-from-database.md).

---

## Неделя 3 (02–08.11) — Подсистемы и сквозные механизмы

Пять подсистем, по одной на день. Для каждой — заметка `Подсистема-<имя>` по шаблону: схема,
абзац «за что отвечает», абзац «чем платит», контрольный вопрос.

### 1. Разграничение доступа

[IQueryableFiltersByUserExtesions.cs](AscLocal.Core/Extentions/IQueryableFiltersByUserExtesions.cs)
(~13 перегрузок `FilterByUser`), [IUserAccessor.cs](AscLocal/Services/IUserAccessor.cs) и
[AspNetUserAccessor.cs](AscLocal.WebApi/Extensions/Identity/AspNetUserAccessor.cs),
[AuthorizationPolicies.cs](AscLocal.Identity/Constants/AuthorizationPolicies.cs),
[RoleNames.cs](AscLocal.Identity/Constants/RoleNames.cs),
[IdentityInitializer.cs](AscLocal.WebApi/Extensions/Identity/IdentityInitializer.cs).

**Вопрос:** почему доступ фильтруется внутри `IQueryable`, а не политиками? Что именно утечёт,
если в новой выборке забыть вызов?

### 2. Обработка ошибок

[AscLocal/Errors/](AscLocal/Errors/) — `ErrorBase`, `ErrorType`, `NotFoundError`, `ConflictError`,
`ValidationError`; `OneOf<TDto, NotFound, Error>` в сервисах; `result.Match(...)` и
`GetProblemDetails` в [CustomControllerBase.cs](AscLocal.WebApi/Abstract/CustomControllerBase.cs).

**Вопрос:** почему ошибки возвращаются значением, а не бросаются исключением? Чем это похоже на
discriminated union в TypeScript и чем отличается?

### 3. Горячий путь и кэши

[Services/Cache/](AscLocal.Core/Services/Cache/) (от `DailyValuesCacheService.cs` к
`CentralServerChannelMappingCacheService.cs`), декоратор
[CachedArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/CachedArchiveDataRetrievalService.cs)
над [ArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/ArchiveDataRetrievalService.cs),
[LttbDownsampler.cs](AscLocal.Core/Services/Archive/LttbDownsampler.cs),
[Jobs/Quartz.cs](AscLocal.Core/Jobs/Quartz.cs) и все расписания.

**Вопрос:** чем система платит за отказ от БД на горячем пути? Что произойдёт при рестарте и
что с этим сделано?

### 4. Синхронизация

Поток: [SyncHub.cs](AscLocal.Sync.Server/Realtime/SyncHub.cs) →
[ProducerConsumerChannel.cs](AscLocal.Sync.Server/Channels/ProducerConsumerChannel.cs) →
[SyncBatchDispatcherHostedService.cs](AscLocal.Sync.Server/Service/SyncBatchDispatcherHostedService.cs) →
[BatchHandlerManager.cs](AscLocal.Sync.Server/Service/BatchHandlerManager.cs) →
[BatchHandler.cs](AscLocal.Sync.Server/Service/BatchHandler.cs) →
[MappingService.cs](AscLocal.Sync.Server/Service/MappingService.cs) (2129 строк — только точка
входа `GetOrAddEntityReturningLocalIdentifierAsync`, c. 36) →
[AckSenderHostedService.cs](AscLocal.Sync.Server/Service/AckSenderHostedService.cs).
Контракт: [SyncMessageBase.cs](AscLocal.Sync.Shared/Messages/SyncMessageBase.cs) — MessagePack
`[Union]` и 32 типа сообщений.

**Лабораторная (главный эксперимент фазы 1):** включить
`SynchronizationClientConnectionOptions__Enabled=true` переменной окружения, поднять оба хоста,
увидеть в логах отправку батча и получение ack. Поставить breakpoint в `BatchHandler`.

**Вопрос:** зачем нужен `MappingService` и что случится, если двум установкам выдать одинаковый
`UniqueTrace`?

### 5. Отчёты

[ReportController.cs](AscLocal.WebApi/Controllers/ReportController.cs) →
[DailyValuesReportService.cs](AscLocal.Core/Services/DailyValues/DailyValuesReportService.cs),
шаблоны в [AscLocal.WebApi/ExcelTemplates/](AscLocal.WebApi/ExcelTemplates/), генерация по cron
из конфигурации.

**Вопрос:** где хранится сгенерированный отчёт и что будет при двух одновременных запросах?

### Сквозной артефакт недели 3

**`Карта системы`** — одна страница: кто за что отвечает, кто с кем говорит, где границы
подсистем. Это главный результат фазы 1: с этой схемы в фазе 2 заходим в язык, с неё же
рассказываем проект на собеседовании.

### Контрольные вопросы недели 3

1. Нарисовать оба пути данных по памяти, без подсказок.
2. Объяснить назначение каждого из 7 проектов одной фразой.
3. Назвать три решения в системе, которые я бы оспорил, и чем бы их заменил.
4. Что нужно сделать, чтобы добавить новый тип синхронизируемой сущности? Перечислить все места.
5. Какие сущности используют `long`, какие `Ulid`, и почему не единообразно?

### Сверка в конце недели 3 и итог фазы

`docs-ru/data-access-and-security.md`, `docs-ru/realtime-signalr.md`, `docs-ru/synchronization.md`,
`docs-ru/reports.md`, ADR [0002](docs-ru/adr/0002-two-migration-sets-one-database.md),
[0004](docs-ru/adr/0004-filter-by-user.md), [0005](docs-ru/adr/0005-legacy-timestamp-behavior.md),
[0006](docs-ru/adr/0006-long-and-ulid-identifiers.md).

**Итог фазы 1:** прогон всех контрольных вопросов трёх недель, сравнение с
`Контрольные ответы`, честная фиксация расхождений. Процент попаданий не важен — важно, что
каждое расхождение объяснено.

---

# ФАЗА 2. Язык и глубина (недели 4–8)

Принцип: каждая тема входит через вопрос **«я это видел в datavizor — как это устроено и как это
написать самому»**. Пет-проект `MiniVizor` — не учебный CRUD, а **реконструкция понятых
механизмов** вертикальными срезами.

## Неделя 4 (09–15.11) — Язык и ООП как они применены здесь

**Язык.** Значимые и ссылочные типы, стек и куча. `record` / `class` / `struct` — и почему DTO
здесь `record`. Nullable reference types. Дженерики с ограничениями (`ServiceBase<TContext, TService>`).
Extension-методы — на них построены и маппинг, и `FilterByUser`. Pattern matching и `switch`.
Исключения, `IDisposable`, `using`.

**ООП в том виде, в каком он здесь применён** — это важнее учебникового:

| Приём | Где в datavizor | Что заменяет |
|---|---|---|
| интерфейс + DI вместо наследования | все сервисы, `IUserAccessor`, `IArchiveDataRetrievalService` | наследование реализации |
| абстрактная база с общим поведением | `ServiceBase`, `CustomControllerBase`, `AppServiceControllerBase` | копипаст в каждом классе |
| `partial class` для разбиения | `DesktopHub` на 5 файлов | файл на 500 строк |
| декоратор | `CachedArchiveDataRetrievalService` над `ArchiveDataRetrievalService` | флаг `useCache` внутри сервиса |
| композиция | сервис держит контекст и `IUserAccessor` полями | god-object |
| типизированный контракт | `Hub<IDesktopHub>`, `IDevClientHub` | строковые имена методов |

**Реконструкция:** каркас `MiniVizor.Core` + `MiniVizor.WebApi`, первая связка
`Controller → Service` с `OneOf<Dto, NotFound>`, ручной маппер extension-методом, класс Options
с `IValidateOptions` и `ValidateOnStart()`.

**Критерий:** могу объяснить, почему здесь интерфейс, а не базовый класс, — и наоборот.

## Неделя 5 (16–22.11) — SQL и EF Core вглубь

Полная неделя на самый большой пробел. В фазе 1 схему я уже читал — теперь пишу запросы.

**SQL:** JOIN всех видов, GROUP BY и агрегаты, подзапросы и CTE, первичные и внешние ключи,
индексы (B-tree, составные, покрывающие) и почему индекс не используется, план запроса
(`EXPLAIN ANALYZE`), транзакции и уровни изоляции, грязное и фантомное чтение.

**EF Core:** change tracker и его цена, `AsNoTracking()` для всех GET, `IQueryable` против
`IEnumerable` и expression trees, отложенное выполнение, N+1, `.Include()` против проекции в
`.Select()`, миграции. Специфика проекта: snake_case через `EFCore.NamingConventions`,
lazy-loading прокси и `virtual`-навигации, `EnableLegacyTimestampBehavior = true` (ADR 0005),
смешанные `long`/`Ulid` (ADR 0006), два набора миграций в одной БД (ADR 0002).

**Реконструкция:** PostgreSQL + EF Core со snake_case, 2–3 сущности со связями, миграции,
выборка с фильтром и пагинацией через проекцию в DTO. Отдельно — **воспроизвести N+1 и починить
двумя способами**.

**Критерий:** показываю N+1 в логах SQL и объясняю оба способа починки; читаю план запроса.

## Неделя 6 (23–29.11) — Асинхронность и конкурентность

`async/await` поверх ThreadPool, а не event loop — ключевое отличие от моего опыта. `Task` против
`ValueTask`, `CancellationToken` (в этом проекте — по соглашению во всех асинхронных методах),
`ConfigureAwait(false)` в библиотечном коде, дедлоки и почему `.Result` опасен. Потокобезопасность:
`lock`, `SemaphoreSlim`, `ConcurrentDictionary` как основа кэшей и хранилища подписок.
`BackgroundService` / `IHostedService` и их жизненный цикл. `System.Threading.Channels` как
producer/consumer с бэкпрешером. SignalR и Quartz — уже понятые в фазе 1, теперь пишем сами.

**Реконструкция:** realtime-путь целиком — SignalR-хаб, singleton-кэш, Quartz-рассылка раз в
секунду, `BackgroundService`-генератор телеметрии, React-страница с живым графиком.

**Критерий:** значение, созданное фоновым сервисом, доезжает до React без перезагрузки страницы;
объясняю, почему состояние в синглтоне требует потокобезопасной коллекции.

## Неделя 7 (30.11–06.12) — Внутренности .NET и безопасность

**Внутренности (темы собеседований).** Стек и куча, boxing/unboxing, `string` и immutability,
поколения GC и Large Object Heap, `IDisposable` и финализаторы, `async/await` как state machine,
`Task` против `ValueTask` на уровне аллокаций, `IHttpClientFactory` и исчерпание сокетов.
Обзорно: `IMemoryCache` против `IDistributedCache`, брокеры сообщений.

Живые примеры вместо теории — всё уже разобрано в фазе 1: декоратор с кэшем, LTTB-даунсэмплинг,
`InfiniteExponentialReconnectRetryPolicy`, `ProducerConsumerChannel`.

**Безопасность.** Identity, роли, политики, разграничение по данным, `ProblemDetails` и единый
формат ошибок.

**Реконструкция:** свой аналог `FilterByUser` поверх `IQueryable`, роли, единый формат ошибок по
образцу `AscLocal/Errors/`. Профилирование самого тяжёлого запроса, индекс под реальный фильтр,
зафиксированный замер «было/стало».

**Критерий:** сознательно сделал в MiniVizor утечку чужих данных и закрыл её фильтром; заметки
с тегом `#собеседование` по всем темам недели проговариваю вслух без подсказок.

## Неделя 8 (07–13.12) — Качество и сборка результата

xUnit (факты, теории, фикстуры), моки (NSubstitute или Moq), интеграционные тесты через
`WebApplicationFactory` и Testcontainers, Docker и docker-compose, переменные окружения и секреты,
CI на GitHub Actions.

Отдельно зафиксировать: **в datavizor тестовых проектов нет**, CI поднимает контейнер и проверяет,
что `/swagger/index.html` отдаёт 200, против общей БД. Это честный ответ на вопрос о тестовой
культуре — «в продукте было так, в своём проекте я сделал так, как считаю правильным».

**Финал:** рассказать архитектуру datavizor по своим схемам из фазы 1 — вслух, по `Карта системы`,
не подглядывая в `docs-ru/`. Прогнать чек-лист готовности.

**Критерий:** сторонний человек по README поднимает MiniVizor одной командой и видит зелёные
тесты в CI; чек-лист закрыт не менее чем на 80%.

---

## 5. MiniVizor как реконструкция

Один проект, отдельный репозиторий вне рабочего, старт на неделе 4. Домен близок к datavizor:
объекты (аналог скважин), каналы телеметрии, значения каналов, суточные сводки.

Смысл выбора домена: **каждый срез воспроизводит механизм, который я уже понял в фазе 1**. Это
сильнейшая проверка понимания — пересказать можно и чужими словами, воспроизвести нельзя.

| Неделя | Срез | Какой механизм datavizor воспроизводит |
|---|---|---|
| 4 | каркас, `Controller → Service`, `OneOf`, маппер, Options | слои запроса и возврат ошибок значением |
| 5 | PostgreSQL + EF Core, сущности, миграции, пагинация | модель данных и доступ к ней |
| 6 | хаб, кэш, Quartz, `BackgroundService`, React-график | горячий путь: push вместо чтения из БД |
| 7 | роли, фильтр по пользователю, единый формат ошибок | разграничение доступа по данным |
| 8 | тесты, docker-compose, CI, README | то, чего в datavizor нет — делаем по-своему |

Сознательно повторяю: ошибки через `OneOf` и `Match`, ручной маппинг extension-методами, DTO и
фильтр рядом с сервисом, snake_case, фильтрация прав внутри `IQueryable`, `CancellationToken`
везде. Сознательно иначе: есть тесты, `AsNoTracking()` без исключений, без lazy-loading прокси.

**Не добавляю:** микросервисы, Kubernetes, Kafka, CQRS, MediatR, глубокий DDD. При горизонте
8 недель — плохой обмен. MediatR, AutoMapper и MassTransit к тому же стали коммерческими: знать,
что встречаются в легаси, в новый код не тащить.

## 6. Ежедневный ритм

**Фаза 1 (недели 1–3)** — 3–4 часа:

| Блок | Время | Что именно |
|---|---|---|
| Наблюдение | 90 мин | запустить, трассировать дебаггером, смотреть логи и SQL, щупать БД |
| Статика | 60 мин | читать код по следам наблюдения; Find Usages, Call Hierarchy |
| Схемы и гипотезы | 45 мин | рисовать, формулировать гипотезы, вести журнал |
| Нотация | 15 мин | выписывать непонятные конструкции языка в очередь на неделю 4 |

Документацию в течение недели **не открываем** — только в день сверки.

**Фаза 2 (недели 4–8)** — 3–4 часа:

| Блок | Время | Что именно |
|---|---|---|
| Код | 90 мин | срез MiniVizor — писать, а не читать |
| Тема | 45 мин | одна тема недели по [[Шаблон-Тема]], с привязкой к месту в datavizor |
| SQL или внутренности | 30 мин | задачи, проговаривание вслух |
| Заметки | 15 мин | дневник, очередь открытых вопросов |

## 7. Карта «тема → файлы репозитория»

Справочник на все 8 недель. В фазе 1 — куда смотреть при разборе; в фазе 2 — где искать живой
пример изучаемой конструкции. Порядок чтения документации — [docs-ru/README.md](docs-ru/README.md);
термины — [GLOSSARY.md](GLOSSARY.md).

| Тема | Документ (сверка) | Код (от простого к сложному) |
|---|---|---|
| Общая картина: два хоста, одна БД | [architecture.md](docs-ru/architecture.md) | [Program.cs](AscLocal.WebApi/Program.cs) WebApi (121 стр.), [Program.cs](AscLocal.Sync.Server/Program.cs) Sync.Server (89) |
| DI, времена жизни, сборка пайплайна | [architecture.md](docs-ru/architecture.md) | [DI.cs](AscLocal.Sync.Server/DI.cs) (122), затем [ServiceCollectionExtensions.cs](AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) (470: `AddCore` c. 89, `AddIOptionsInstances` c. 229), [ApplicationBuilderExtensions.cs](AscLocal.WebApi/Extensions/ApplicationBuilderExtensions.cs) |
| Простейшая связка Controller→Service→EF | [api-surface.md](docs-ru/api-surface.md) | [FluidTypesController.cs](AscLocal.WebApi/Controllers/FluidTypesController.cs) (50) + [FluidTypeService.cs](AscLocal.Core/Services/RefServices/FluidType/FluidTypeService.cs) (36) + [FluidTypeDto.cs](AscLocal.Core/Services/RefServices/FluidType/FluidTypeDto.cs) + [FluidTypeMapper.cs](AscLocal.Core/Models/Mapper/FluidTypeMapper.cs) |
| Базовые абстракции слоёв | [conventions.md](docs-ru/conventions.md) | [CustomControllerBase.cs](AscLocal.WebApi/Abstract/CustomControllerBase.cs), [AppServiceControllerBase.cs](AscLocal.WebApi/Abstract/AppServiceControllerBase.cs), [ServiceBase.cs](AscLocal/Services/ServiceBase.cs) |
| Ошибки без исключений (`OneOf`) | [conventions.md](docs-ru/conventions.md) | [AscLocal/Errors/](AscLocal/Errors/), `result.Match(...)` в [ClusterController.cs](AscLocal.WebApi/Controllers/ClusterController.cs) |
| Эталонный CRUD + доступ по пользователю | [data-access-and-security.md](docs-ru/data-access-and-security.md), ADR [0004](docs-ru/adr/0004-filter-by-user.md) | [ClusterController.cs](AscLocal.WebApi/Controllers/ClusterController.cs) (105) + [ClusterService.cs](AscLocal.Core/Services/RefServices/Cluster/ClusterService.cs) (166) |
| `FilterByUser` и Identity | [data-access-and-security.md](docs-ru/data-access-and-security.md) | [IQueryableFiltersByUserExtesions.cs](AscLocal.Core/Extentions/IQueryableFiltersByUserExtesions.cs), [IUserAccessor.cs](AscLocal/Services/IUserAccessor.cs), [AspNetUserAccessor.cs](AscLocal.WebApi/Extensions/Identity/AspNetUserAccessor.cs), [AuthorizationPolicies.cs](AscLocal.Identity/Constants/AuthorizationPolicies.cs), [RoleNames.cs](AscLocal.Identity/Constants/RoleNames.cs), [IdentityInitializer.cs](AscLocal.WebApi/Extensions/Identity/IdentityInitializer.cs) |
| EF-модель, миграции, типы ID | [database-and-migrations.md](docs-ru/database-and-migrations.md), ADR [0002](docs-ru/adr/0002-two-migration-sets-one-database.md) · [0005](docs-ru/adr/0005-legacy-timestamp-behavior.md) · [0006](docs-ru/adr/0006-long-and-ulid-identifiers.md) | [ApplicationDbContext.cs](AscLocal.Core/Data/ApplicationDbContext.cs) (477), [Models/EntityConfigurations/](AscLocal.Core/Models/EntityConfigurations/) (32 файла), [main-schema.sql](AscLocal.Core/Migrations/Scripts/main-schema.sql) (4638 стр. — выборочно) |
| Конфигурация из БД | [configuration.md](docs-ru/configuration.md), ADR [0003](docs-ru/adr/0003-configuration-from-database.md) | [EfConfigurationProvider.cs](AscLocal.Configuration.Shared/Services/EfConfigurationProvider.cs) (42), [EfConfigurationDefaults.cs](AscLocal.Configuration.Shared/Data/EfConfigurationDefaults.cs) (283), [EfConfigurationDbContext.cs](AscLocal.Configuration.Shared/Data/EfConfigurationDbContext.cs) |
| Options + валидация при старте | [configuration.md](docs-ru/configuration.md) | [ArchiveDataOptions.cs](AscLocal.Configuration.Shared/Options/AscLocal/ArchiveDataOptions.cs) + [ArchiveDataOptionsValidator.cs](AscLocal.Configuration.Shared/Options/AscLocal/Validators/ArchiveDataOptionsValidator.cs), [OptionsServiceBase.cs](AscLocal.Core/Services/Options/OptionsServiceBase.cs) |
| SignalR | [realtime-signalr.md](docs-ru/realtime-signalr.md) | [IDesktopHub.cs](AscLocal.Core/Hubs/DesktopHub/IDesktopHub.cs) (14) → [MainDesktopHub.cs](AscLocal.Core/Hubs/DesktopHub/MainDesktopHub.cs) (101) → [IDesktopHubSubStore.cs](AscLocal.Core/Hubs/DesktopHub/Subscribers/IDesktopHubSubStore.cs), [DevClientHub.cs](AscLocal.Core/Hubs/DevClientHub/DevClientHub.cs) (96) |
| Фон и расписания | [architecture.md](docs-ru/architecture.md) | [Jobs/Quartz.cs](AscLocal.Core/Jobs/Quartz.cs) (80), [TimeSendingJob.cs](AscLocal.Core/Jobs/SignalR/TimeSendingJob.cs) (38) |
| Горячий путь: кэши вместо БД | ADR [0001](docs-ru/adr/0001-caches-on-hot-path.md) | [DailyValuesCacheService.cs](AscLocal.Core/Services/Cache/DailyValuesCacheService.cs) (32), [CachedArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/CachedArchiveDataRetrievalService.cs) (142) над [ArchiveDataRetrievalService.cs](AscLocal.Core/Services/Archive/ArchiveDataRetrievalService.cs) (526), [LttbDownsampler.cs](AscLocal.Core/Services/Archive/LttbDownsampler.cs) (125) |
| `BackgroundService` / `IHostedService` | [synchronization.md](docs-ru/synchronization.md) | [AckSenderHostedService.cs](AscLocal.Sync.Server/Service/AckSenderHostedService.cs) (37), [SyncBatchDispatcherHostedService.cs](AscLocal.Sync.Server/Service/SyncBatchDispatcherHostedService.cs) (55) |
| Channels и бэкпрешер | [synchronization.md](docs-ru/synchronization.md) | [ProducerConsumerChannel.cs](AscLocal.Sync.Server/Channels/ProducerConsumerChannel.cs) (45) |
| Протокол синхронизации | [synchronization.md](docs-ru/synchronization.md) (277 стр.) | [SyncHub.cs](AscLocal.Sync.Server/Realtime/SyncHub.cs) (58) → [BatchHandlerManager.cs](AscLocal.Sync.Server/Service/BatchHandlerManager.cs) (51) → [BatchHandler.cs](AscLocal.Sync.Server/Service/BatchHandler.cs) (153) → [MappingService.cs](AscLocal.Sync.Server/Service/MappingService.cs) (2129), [SyncMessageBase.cs](AscLocal.Sync.Shared/Messages/SyncMessageBase.cs) |
| Отчёты xlsx | [reports.md](docs-ru/reports.md) | [ReportController.cs](AscLocal.WebApi/Controllers/ReportController.cs) (49) + [DailyValuesReportService.cs](AscLocal.Core/Services/DailyValues/DailyValuesReportService.cs) (146) |
| Эксплуатация | [operations-and-deployment.md](docs-ru/operations-and-deployment.md), [troubleshooting.md](docs-ru/troubleshooting.md) | [.gitlab-ci.yml](.gitlab-ci.yml), [Dockerfile](AscLocal.WebApi/Dockerfile), [DevClientHealthCheck.cs](AscLocal.Core/Health/DevClientHealthCheck.cs) |
| Предметная область | [domain.md](docs-ru/domain.md), [GLOSSARY.md](GLOSSARY.md) | [Models/Entities/](AscLocal.Core/Models/Entities/) (47 файлов) |

**Стек по факту:** `net8.0`, PostgreSQL 14+ (+ TimescaleDB), EF Core 8.0.29 + Npgsql +
`EFCore.NamingConventions`, SignalR + MessagePack, Quartz 3.18.2, Serilog, ASP.NET Core Identity,
`OneOf`, `Ulid`, Swashbuckle, MiniExcel, `SonarAnalyzer.CSharp`. Версии — централизованно в
`Directory.Packages.props`.

## 8. Соответствия TypeScript → C#

Нужны на неделе 1 для чтения и на неделе 4 для письма. Всё, что в этой таблице, **не учим
отдельно** — осваиваем сопоставлением.

| TypeScript | C# |
|---|---|
| `interface`, `type` | `interface`, `class`, `record` |
| `string \| null`, strict null checks | `string?` (nullable reference types, включены) |
| `Promise<T>`, `async/await` | `Task<T>`, `async/await` |
| `.map` / `.filter` / `.reduce` | LINQ: `.Select()` / `.Where()` / `.Aggregate()` |
| generics | generics + ограничения `where T : class` |
| discriminated unions + narrowing | pattern matching; для результатов сервисов — `OneOf<T, …>` |
| декораторы | атрибуты `[ApiController]`, `[Authorize]`, `[Route]` |
| npm, `package.json` | NuGet, `.csproj` (версии — в `Directory.Packages.props`) |
| Express middleware | ASP.NET Core middleware pipeline |

**Переносится без изучения:** проектирование API-контрактов, отладка, code review, Git, CI/CD,
ответственность за production, работа со сложными системами.

**Принципиально новое — здесь основное время:** значимые и ссылочные типы и память; GC;
`IEnumerable` против `IQueryable` и отложенное выполнение; многопоточность поверх ThreadPool
вместо event loop; DI и времена жизни; SQL, индексы, транзакции; EF Core и change tracker.

## 9. Чек-лист готовности

Прогон: частичный — конец фазы 1 (блок «Архитектура») и неделя 6, полный — неделя 8.

**Архитектура datavizor (фаза 1)**

- [ ] Нарисую топологию: процессы, порты, протоколы, кто инициирует соединения
- [ ] Нарисую холодный путь: HTTP → контроллер → сервис → EF → SQL → ответ
- [ ] Нарисую горячий путь: прибор → хаб → кэш → Quartz → подписчики → десктоп
- [ ] Нарисую поток синхронизации и объясню роль `MappingService`
- [ ] Объясню назначение каждого из 7 проектов одной фразой и граф их зависимостей
- [ ] Объясню, откуда система берёт конфигурацию и какой источник побеждает
- [ ] Назову три архитектурных решения проекта, их цену и чем бы я их заменил

**Язык и платформа**

- [ ] Объясню разницу значимых и ссылочных типов и что происходит со стеком и кучей
- [ ] Объясню boxing/unboxing и приведу пример, где он случается незаметно
- [ ] Объясню поколения GC, LOH и зачем нужен `IDisposable`
- [ ] Объясню, чем `async/await` в .NET отличается от event loop в JS
- [ ] Объясню `Task` против `ValueTask` и зачем `ConfigureAwait(false)` в библиотечном коде
- [ ] Напишу потокобезопасный доступ к общему состоянию и объясню выбор примитива

**ООП и проектирование**

- [ ] Объясню, почему в этом коде интерфейс + DI, а не наследование реализации
- [ ] Объясню, что даёт `partial class` и когда он начинает мешать
- [ ] Реализую декоратор и объясню, чем он лучше флага внутри сервиса
- [ ] Объясню дженерик-ограничения на примере `ServiceBase<TContext, TService>`

**ASP.NET Core**

- [ ] Объясню `Transient`/`Scoped`/`Singleton` и что ломает captive dependency
- [ ] Объясню, почему порядок middleware критичен, и напишу свой middleware
- [ ] Объясню паттерн Options и валидацию конфигурации при старте
- [ ] Объясню, что будет с новой опцией, не добавленной в `EfConfigurationDefaults`

**БД и EF Core**

- [ ] Напишу запрос с JOIN, GROUP BY и подзапросом без подсказок
- [ ] Объясню индексы, прочитаю план запроса, назову причину медленного запроса
- [ ] Объясню уровни изоляции транзакций и какие проблемы каждый решает
- [ ] Объясню `IEnumerable` против `IQueryable` и отложенное выполнение
- [ ] Покажу N+1 в логах SQL и починю двумя способами
- [ ] Добавлю миграцию и объясню, как она попадает на прод в этом проекте

**Безопасность**

- [ ] Объясню разницу аутентификации и авторизации, роли и политики
- [ ] Объясню, зачем нужен `FilterByUser` и что утечёт без него
- [ ] Реализую разграничение доступа по данным поверх `IQueryable`

**Реальное время и фон**

- [ ] Напишу SignalR-хаб с типизированным клиентом
- [ ] Объясню, почему подписки здесь хранятся не в группах
- [ ] Напишу `BackgroundService` и объясню его жизненный цикл
- [ ] Объясню producer/consumer на `Channel` и что такое бэкпрешер

**Качество и эксплуатация**

- [ ] Напишу юнит-тест с моком и интеграционный тест через `WebApplicationFactory`
- [ ] Соберу приложение в Docker и подниму его с БД одной командой
- [ ] Настрою CI со сборкой и тестами

## 10. Ресурсы

**Фаза 1 — внешних материалов почти нет.** Источник один: работающая система, её код и её БД.
Документация проекта (`docs-ru/`, 6 ADR, `GLOSSARY.md`) — только как сверка в конце недели.
Единственное внешнее на фазу 1 — справка по нотации C# при разборе непонятной конструкции
(Microsoft Learn, по одному вопросу).

**Фаза 2 — минимально достаточный набор:**

- **Microsoft Learn** — официальные пути по C#, ASP.NET Core, EF Core. Выборочно, под задачу.
- **Джеффри Рихтер, «CLR via C#»** — не целиком: главы про типы, память, GC и потоки (неделя 7).
- **«C# in a Nutshell»** — справочник, не курс.
- **YouTube: Nick Chapsas, Milan Jovanović** — короткие практические разборы современного .NET.
- **Exercism, трек C#** — неделя 4, только чтобы руки привыкли к письму.

Чего нет сознательно: многочасовых курсов «C# с нуля». При 8 неделях, 8 годах инженерного опыта
и доступе к живой продакшн-системе это худший обмен времени на результат.
