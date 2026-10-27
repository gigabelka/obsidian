# Соглашения

Авторитетные правила стиля — в [.editorconfig](../.editorconfig) (11 КБ, заполнен полностью). Эта
страница описывает то, что `.editorconfig` выразить не может: договорённости, которые держатся на
дисциплине и ревью.

## Коротко для новичка

- Стиль: .NET 8, C# 12, `namespace` в file-scoped виде, 4 пробела, CRLF, `this.` не пишем.
- Версии пакетов — только в `Directory.Packages.props`. Версия в `.csproj` — ошибка.
- Комментарии, XML-доки и сообщения логов — на русском.
- В библиотечном коде каждый `await` — с `.ConfigureAwait(false)`, каждый метод принимает
  `CancellationToken`.
- Новый код пишем в новом стиле ошибок (`OneOf<T, ErrorBase>`), DTO держим рядом с сервисом.
- Два правила нельзя нарушать: `FilterByUser` в запросах по журналу и справочникам, и новая
  опция обязательно в `EfConfigurationDefaults`.
- В репозитории есть опечатки в именах. Их нельзя «исправлять по пути»: по правильному написанию
  ничего не находится.

## Язык и форматирование

| Правило | Значение |
|---|---|
| Платформа | .NET 8 (`net8.0`), C# 12 |
| Пространства имён | file-scoped (`namespace Foo;`), `csharp_style_namespace_declarations = file_scoped:warning`. Шесть написанных вручную файлов всё ещё используют блочные пространства имён: `Cultures.cs`, `Exceptions.cs` и `Models/Enums.cs` в проекте `AscLocal`, а также `Extentions/MemoryCacheExtensions.cs`, `Models/Dto/CurrentDrillingOperationDto.cs` и `Models/Dto/Reports/FileDto.cs` в `AscLocal.Core`. Сгенерированные миграции используют блочные пространства имён повсюду, поэтому голый grep по `*.cs` вводит в заблуждение |
| Отступы | 4 пробела |
| Окончания строк | CRLF |
| `this.` | на практике не используется. `.editorconfig` выражает это как предпочтение с серьёзностью `silent` (`dotnet_style_qualification_for_* = false:silent`), поэтому это дисциплина, а не диагностика |
| Nullable reference types | включены |
| Implicit usings | включены |
| Анализатор | `SonarAnalyzer.CSharp` в каждом проекте. Подавляйте точечно атрибутом **с указанием причины**, никогда не на весь проект. Сейчас в коде три подавления: `MappingService.cs` (правило `S1125`), `TrendsProcessingService.cs` (`S1125`) и `AccountController.cs` (`S1186`). У всех `Justification = "<Ожидание>"` — заглушка IDE, то есть причины нет. Не копируйте этот пример |

Версии пакетов управляются централизованно: объявите `PackageVersion` в
[Directory.Packages.props](../Directory.Packages.props) и `PackageReference` без версии в проекте.

> **Простыми словами.** `Directory.Packages.props` — один общий список версий на всё решение. Так
> все проекты используют одинаковые версии библиотек, и обновлять их нужно в одном месте.

## Естественный язык

| Артефакт | Язык |
|---|---|
| Комментарии в коде и XML-документация | **Русский** — XML-документация контроллеров и `AscLocal.Core` публикуется в Swagger |
| Сообщения журнала | Русский (как в существующем коде) |
| Наборы `docs-ru/` и `docs-en/` | **Зеркальные пары**: русская и английская версии с одинаковыми файлами и разделами; `docs-ru/` — основной для команды. Правка страницы требует правки её пары |
| Спеки, тикеты, `GLOSSARY.md`, описания merge request | Русский (см. [agents/domain.md](agents/domain.md)) |
| ADR | Оригиналы на русском в `docs-ru/adr/`, английские переводы в `docs-en/adr/` |

Новое действие контроллера получает русский `/// <summary>` — он становится описанием эндпоинта в
Swagger. Всё, что вы добавляете в документацию, нужно вносить в обе версии: `docs-ru/` и `docs-en/`.
Спеки и тикеты в `docs-ru/work/` и служебные файлы `docs-ru/agents/` существуют только на русском:
это рабочие артефакты процесса, а не документация разработчика.

## Асинхронность

Библиотечный код (`AscLocal.Core`, `AscLocal`, общие проекты):

- каждый асинхронный метод принимает `CancellationToken` и передаёт его дальше;
- каждый `await` сопровождается `.ConfigureAwait(false)`.

Контроллерам и хабам `.ConfigureAwait(false)` не нужен, но токен они должны принимать и передавать.

> **Зачем это знать.** `.ConfigureAwait(false)` не даёт асинхронному продолжению вернуться в
> контекст запроса. Для библиотеки это правильно: у неё нет своего `HttpContext`, а захват
> контекста замедляет работу и может привести к взаимной блокировке.

## Entity Framework

- Именование snake_case (`EFCore.NamingConventions`). В сыром SQL используйте имена в snake_case.
- Lazy-loading прокси включены: **навигационные свойства должны быть `virtual`**, иначе
  подгрузка молча не работает.
- `Npgsql.EnableLegacyTimestampBehavior = true`: колонки — `timestamp without time zone`, значения
  `DateTime` автоматически не преобразуются.
- Идентификаторы: `long` для справочников и журнала, `Ulid` (хранится строкой из 26 символов) для
  карточек скважин и синхронизации. Подробности — в
  [database-and-migrations.md](database-and-migrations.md#идентификаторы-long-против-ulid).
- Конфигурация сущности идёт в новый класс `IEntityTypeConfiguration<T>` в
  `Models/EntityConfigurations`, а не внутрь `OnModelCreating`.

## Два соглашения, живущие одновременно

Кодовая база находится в середине перехода по двум пунктам. Новый код должен выбирать более новый
вариант и не трогать существующий, если вы его всё равно не правите.

| Тема | Старое | Предпочтительно в новом коде |
|---|---|---|
| Результаты сервисов | `OneOf<TDto, NotFound>`, `OneOf<TDto, NotFound, Error>` со встроенными типами OneOf | `OneOf<T, ErrorBase>` с типами из [AscLocal/Errors](../AscLocal/Errors): `ErrorType` *и есть* HTTP-статус, а `GetProblemDetails` отображает его автоматически |
| Размещение DTO | общий `Models/Dto` для всего | DTO, фильтр и маппер рядом с сервисом в `Services/<Feature>/`; в `Models/Dto` — только сквозные транспортные DTO |

Маппинг остаётся ручным: `internal static class XMapper` с методами-расширениями `MapToDto()` и
`MapToEntity()` в [Models/Mapper](../AscLocal.Core/Models/Mapper). Не вводите для этого AutoMapper
или генератор исходников.

> **Простыми словами.** Раньше ошибки возвращали встроенными типами `OneOf`, теперь — своими
> классами ошибок. Оба варианта встречаются в коде. В новом коде берите `ErrorBase`: меньше
> магии, и HTTP-код получается сам собой.

## Непреложные правила

Две ошибки в этой кодовой базе дороги, поэтому они вынесены отдельно.

1. **Каждый новый запрос по сущностям журнала скважины или справочникам проходит через
   `FilterByUser`**, иначе он раскрывает иерархию месторождений другого заказчика. См.
   [data-access-and-security.md](data-access-and-security.md#построчное-сужение-filterbyuser).
2. **Каждая новая опция конфигурации добавляется в `EfConfigurationDefaults`**, иначе её нет в
   чистой БД. См.
   [configuration.md](configuration.md#поведение-при-загрузке--и-две-вещи-которые-удивляют-всех).

Сервисы регистрируются вручную в `AddCore()`. Сканирования сборок нет, поэтому забытая регистрация
— это сбой разрешения во время выполнения, а не ошибка компиляции.

> **Осторожно.** Оба правила не проверяет компилятор. Первое — утечка данных, второе — настройка,
> которая «не работает» на чистой установке. Именно поэтому они вынесены в начало страницы.

## Опечатки в идентификаторах, которые нужно искать буквально

Эти опечатки несущие. Их переименование — отдельный осознанный рефакторинг. Поиск по правильному
написанию ничего не находит.

| В коде | Как было бы правильно |
|---|---|
| `AscLocal.Core/Extentions/`, `AscLocal.Identity/Extentions/` | `Extensions` |
| `IQueryableFiltersByUserExtesions` | `...Extensions` |
| `UserDeparmentReadAccess`, его свойство `DeparmentId`, `RefDepartment.UserDeparments` | `Department`, `DepartmentId` |
| `SyncronizationChannelsValuesCacheService` | `Synchronization` |
| `ApplyMigraions()` | `ApplyMigrations` |
| `Services/DailyReports/FIlter/` (пространство имён внутри правильное — `...Filter`) | `Filter` |
| `UserAccessContoller.cs` **и класс `UserAccessContoller`** | `Controller` |
| `MeasurmentsController.cs` (класс `MeasurementsController` — файл неверный, класс верный) | `Measurements` |
| `RefWellWorkStatusConfuguration` | `Configuration` |
| `DrillingOperationEnum.Extention` | `Extension` — член перечисления, легко спутать при поиске с папками `Extentions` |
| `VersionService.GetVerisonAsString()` | `GetVersionAsString` |
| `_dataRetrivalService` / `dataRetrivalService` в `ArchiveDataService` | `Retrieval` |
| `importedWorkOpeartions` в `WellWorksService` | `Operations` |
| `"One or more errors occured"` в [ValidationError.cs](../AscLocal/Errors/ValidationError.cs) | `occurred` — эта строка уходит клиентам в `detail` ProblemDetails, поэтому исправление видно в API |
| `AutodrillingStatus` (класс) против `AutoDrillingStatus.cs` (файл), `EntityTypes.RefAutoDrillingStatus`, `RefAutodrillingStatusSyncMessage`, `GetOrAddRefAutoDrillingStatusAsync`, `AutoDrillingStatusMapper.cs` | одно понятие, пять написаний одной и той же буквы `d`. Здесь нет «неправильного», поэтому само ничего не исправится — ищите без учёта регистра |
| `WellCardExtendendDto` | `Extended` — он входит в контракт `DesktopHub` по сети (`SendWellCardDtosToCentralServer`), так что переименование — изменение протокола |
| `{SuccesfulCount}` в четырёх шаблонах журнала `MappingService` (в том же файле есть и правильный `{SuccessfulCount}`) | `Successful` — структурные логи не группируются по двум написаниям |
| `"Неизветная сущность"` в `MappingService` (дважды) | `Неизвестная` — этот текст попадает в логи через `UnknownEntityException` |
| `entitys` — имя параметра в `IQueryableFiltersByUserExtesions` | `entities` |

Не опечатка, но ловушка того же рода: два свойства `DbSet` названы в единственном числе, когда все
остальные во множественном, — `DbSet<DailyGeneralInformation> DailyGeneralInformation` и
`DbSet<EngineerInStage> EngineerInStage`.

Родственная ловушка: пространства имён в проекте `AscLocal` не следуют его папкам и даже между
собой несогласованны:

| Символ | Физическое расположение | Объявленное пространство имён |
|---|---|---|
| `IUserAccessor` | `AscLocal/Services/` | `AscLocal.Core.Abstract` |
| `ServiceBase` | `AscLocal/Services/` | `AscLocal.Services` |
| `ErrorBase`, `ErrorType`, `NotFoundError`, `ValidationError`, `InternalError`, `ReferenceNotFoundError` | `AscLocal/Errors/` | `AscLocal.Core.Errors` |
| `ConflictError` | `AscLocal/Errors/` | `AscLocal.Errors` — белая ворона среди соседей |
| `User`, `Role` | `AscLocal/Models/Entity/Auth/` | `AscLocal.Models.Entity.Auth` |
| `UserManager` | `AscLocal.Identity/Managers/` | `AscLocal.Identity.Store` |
| `DesktopHub` (partial-класс хаба) | `AscLocal.Core/Hubs/DesktopHub/` | `AscLocal.Core.DesktopHub`, тогда как `IDesktopHub` и типы подписчиков в той же папке — `AscLocal.Core.Hubs.DesktopHub`; отсюда `IHubContext<DesktopHub.DesktopHub, IDesktopHub>` в заданиях |

Ориентируйтесь по символу, а не по папке, и не выводите пространство имён типа из соседнего файла.

> **Совет.** Если не находится класс, ищите по имени символа без учёта регистра (`Ctrl+T` в Visual
> Studio или «Go to Symbol» в Rider), а не по предполагаемому пути файла.

## Проверка изменения без тестов

Тестовых проектов нет. Ожидаемый цикл:

```bash
dotnet build AscLocal.slnx
```

Плюс, в зависимости от того, что вы затронули:

| Изменение | Что ещё сделать |
|---|---|
| Поверхность API | запустить `WebApi.DEVELOPMENT` и проверить эндпоинт через `http://localhost:5000/swagger` |
| Модель EF | выполнить `dotnet ef migrations script --idempotent ...` и просмотреть сгенерированный SQL |
| Доступ к данным | перепроверить покрытие `FilterByUser`; в репозитории есть субагент-аудитор только для чтения, [.claude/agents/data-access-audit.md](../.claude/agents/data-access-audit.md) |
| Опция конфигурации | убедиться, что она появляется в чистой БД: удалить строки приложения и перезапустить, чтобы провайдер засеял заново |
| Синхронизация | запустить оба хоста с включённым клиентом синхронизации и наблюдать строки лога батчей и ACK |
| Контракт SignalR | пересобрать оба конца: набор резолверов MessagePack настраивается в трёх местах |

## Инструменты для агентов

Репозиторий настроен для разработки с помощью агентов; конфигурация процесса лежит вне этого
набора документации:

- [CLAUDE.md](../CLAUDE.md) — руководство по архитектуре для агента и каталог скилов.
- [agents/issue-tracker.md](agents/issue-tracker.md) — спеки и тикеты как markdown-файлы в
  `docs-ru/work/<feature-slug>/`.
- [agents/domain.md](agents/domain.md) — где лежат глоссарий и ADR и когда ADR обязателен (любое
  дорого обратимое решение).
- [.claude/skills/README.md](../.claude/skills/README.md) — происхождение вендорённых скилов.
- [.claude/agents/](../.claude/agents) — два субагента проекта (`ef-migrations`,
  `data-access-audit`).
