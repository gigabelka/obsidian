# Доступ к данным и безопасность

Контроль доступа в этой системе состоит из **двух независимых слоёв**, и применять нужно оба. Слой 1 — политика авторизации на эндпоинте: может ли этот пользователь вообще вызвать эту операцию. Слой 2 — построчное сужение через `FilterByUser` в запросе: какие строки иерархии скважин он вправе видеть.

Если правильно сделать слой 1 и забыть про слой 2, вы раскроете иерархию месторождений другого заказчика. Это самое важное правило во всей кодовой базе.

## Коротко для новичка

- **Политика авторизации** — именованное правило, чаще всего «у пользователя есть такая-то роль». Её ставят на класс контроллера или на отдельное действие.
- **`FilterByUser`** — расширение для `IQueryable` (это запрос к БД, который ещё не выполнен). Оно дописывает в запрос условие «только доступные мне строки».
- Это два разных слоя. Политика отвечает «можно ли звать метод», `FilterByUser` — «какие строки вернутся». Нужны оба.
- `FilterByUser` — не шлюз авторизации. Анонимного пользователя он пропускает без фильтра, а администратору показывает всё (исключение — `PrivateClientConfiguration`).
- Аутентификация — ASP.NET Core Identity на **cookie**, схема `Identity.Application`. JWT нет, авторизация ролевая.
- `Auth:Enabled = false` — режим для локальной разработки. Он не делает систему безопасной и не гарантирует, что всё работает.
- Любой новый запрос по иерархии скважин или журналу должен идти через `FilterByUser`. Иначе утечёт чужая иерархия.

## Аутентификация

**Аутентификация** отвечает на вопрос «кто вы». Здесь её делает ASP.NET Core Identity, а вход хранится в **cookie** — наборе данных, который клиент присылает с каждым запросом.

Схема — `Identity.Application`. JWT нет, своих claims приложение не добавляет: авторизация чисто ролевая, на основе cookie.

> **Простыми словами.** Claim — это утверждение о пользователе, например его идентификатор или роль. Здесь отдельные claims не заводятся, вся проверка идёт по ролям.

Настраивается в `ConfigureAndAddIdentity` в [ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs):

- `User`/`Role` с ключами `long` ([AscLocal/Models/Entity/Auth](../AscLocal/Models/Entity/Auth)).
- Правила пароля: строчные + прописные + цифра + не буквенно-цифровой символ, 6 уникальных символов.
- Cookie приложения: скользящее истечение 14 дней, то есть срок продлевается при каждом обращении. Вместо перенаправлений API отвечает **401** (не вошёл) и **403** (доступ запрещён) — это API, а не веб-приложение.
- Проверка security stamp — отметки об изменениях учётной записи — каждые 5 секунд. Поэтому изменение ролей вступает в силу почти сразу.
- `Lockout.AllowedForNewUsers = false`: блокировки после неудачных попыток нет.
- Эндпоинты в [AccountController](../AscLocal.WebApi/Controllers/AccountController.cs): `POST /api/Account/Login`, `POST /api/Account/Logout` и `HEAD /api/Account/CheckAuthorization` (дешёвая проверка «я ещё вошёл?»).

Обратите внимание, как `Login` оказывается анонимным: у контроллера **нет `[Authorize]` на уровне класса**, и у действия нет `[AllowAnonymous]`. Глобальной политики-запасного варианта нет, поэтому действие без `[Authorize]` просто открыто.

> **Осторожно.** Добавление `[Authorize]` на класс здесь заблокировало бы сам вход — и ничто в системе типов вас не предупредит.

`IdentityInitializer` выполняется при каждом старте в любом окружении. Сначала он вызывает `dbContext.Database.EnsureCreatedAsync()` — создание схемы, а не миграции, — а затем создаёт недостающие роли.

В Development это безвредно: непосредственно перед ним уже отработал `ApplyMigraions()`. Вне Development этого не было, поэтому для пустой БД он создаёт схему без истории миграций, которая затем конфликтует с SQL-скриптами (см. [database-and-migrations.md](database-and-migrations.md#накат-в-прод)).

Пользователь `admin`, напротив, создаётся **безусловно**: `CreateAsync` вызывается при каждом старте с зашитым паролем. Неуспешный `IdentityResult` для уже существующей учётной записи молча отбрасывается. См. [getting-started.md](getting-started.md#что-происходит-при-первом-старте) и записи об учётных данных в [operations-and-deployment.md](operations-and-deployment.md#известные-проблемы).

## Роли и политики

Роли — [RoleNames.cs](../AscLocal.Identity/Constants/RoleNames.cs): `Admin`, `IDT.Report user`, `IDT.Report editor`, `IDT.Datavizor user`, `IDT.Datavizor editor`.

**Политика авторизации** — это имя, за которым стоит правило. Все правила здесь одинаковые: у пользователя должна быть хотя бы одна из перечисленных ролей.

Политики — [AuthorizationPolicies.cs](../AscLocal.Identity/Constants/AuthorizationPolicies.cs), связываются с ролями в [IdentityPolicySettings.cs](../AscLocal.Identity/Extentions/IdentityPolicySettings.cs) (`AddCustomPolicies()`):

| Политика | Роли, которые ей удовлетворяют |
|---|---|
| `Admin` | Admin |
| `IDT.Report.ReadOnly` | Admin, IDT.Report user, IDT.Report editor |
| `IDT.Report` | Admin, IDT.Report editor |
| `IDT.Datavizor.ReadOnly` | Admin, IDT.Datavizor user, IDT.Datavizor editor |
| `IDT.Datavizor` | Admin, IDT.Datavizor editor |
| `Editors` | Admin, обе роли редакторов |
| `Default` | любая из пяти ролей |

Как их используют контроллеры:

| Область | Соглашение |
|---|---|
| Справочники / иерархия скважин (`Department`, `Field`, `Cluster`, `Well`, `Brigade`, `WellCard`) | `Default` на уровне класса, изменяющие действия — `Admin` |
| Телеметрия, тренды, архив, отчёты (область Datavizor) | `IDT.Datavizor.ReadOnly` для чтения, `IDT.Datavizor` для записи |
| Журнал скважины / суточные рапорты (область Report) | `IDT.Report.ReadOnly` для чтения, `IDT.Report` (или `Editors`) для записи |
| Опции, пользователи, роли, доступ пользователей, дескрипторы каналов | `Admin` |
| `AssemblyController` | авторизации нет вовсе (проверка версии) |

Соглашение — это соглашение, а не инвариант. Исключения: все достаточно намеренные, чтобы пережить ревью, но ни одно не очевидно:

| Контроллер | Что он делает на самом деле |
|---|---|
| [ServerController](../AscLocal.WebApi/Controllers/ServerController.cs) | только `[Authorize(AuthenticationSchemes = "Identity.Application")]`, **без политики** — любой аутентифицированный пользователь, какая бы у него ни была роль |
| [ClientConfigurationController](../AscLocal.WebApi/Controllers/ClientConfigurationController.cs) | `Default`; конфигурации клиента персональные, а `FilterByUser` сужает приватные |
| [BHAComponentTypesController](../AscLocal.WebApi/Controllers/BHAComponentTypesController.cs), [FluidTypesController](../AscLocal.WebApi/Controllers/FluidTypesController.cs) | справочные данные, но закрыты `IDT.Report.ReadOnly`, а не `Default` — их читают только из журнала скважины |
| [MeasurmentsController](../AscLocal.WebApi/Controllers/MeasurmentsController.cs) | изменения идут под `Editors`, а не `IDT.Report`, и два действия опускаются до `Default` |
| [UserController](../AscLocal.WebApi/Controllers/UserController.cs) | `Admin`, кроме одного действия на `Default` |
| [AccountController](../AscLocal.WebApi/Controllers/AccountController.cs) | авторизации на уровне класса нет вовсе (см. выше) |

Два из этих исключений — пробелы, а не решения. Оба позволяют вызывающему сделать больше, чем подразумевает соглашение области:

| Где | Что может вызывающий |
|---|---|
| `WorksController.UpdateWellWork` (`PATCH`) | не объявляет `[Authorize]`, поэтому действует `IDT.Datavizor.ReadOnly` с уровня класса: роль Datavizor только для чтения может изменять операции работ |
| `ClientConfigurationController.DeletePublicConfiguration` | стоит на `Default` и не сужается `FilterByUser` (публичные конфигурации общие, а не личные), поэтому любая из пяти ролей может удалить чужую общую конфигурацию |

Они записаны здесь, потому что источник истины — код; ни одно из них не исправлено.

Разбивка всех 35 контроллеров по областям — в [api-surface.md](api-surface.md).

## Переключатель `Auth:Enabled`

Когда `Auth:Enabled` равно `false`:

- `UseAuthentication()` **не** добавляется в конвейер ([Program.cs](../AscLocal.WebApi/Program.cs)),
- **политика авторизации по умолчанию** становится `RequireAssertion(_ => true)`.

`UseAuthorization()` остаётся в конвейере в любом случае. Поэтому эндпоинты, опирающиеся на политику по умолчанию, становятся открытыми. А эндпоинты с явным `[Authorize(Policy = ...)]` по-прежнему вычисляют свою политику — и без аутентифицированного пользователя теперь *проваливаются*.

> **Осторожно.** Используйте флаг только для локальной разработки и никогда не считайте, что «авторизация отключена» значит «всё работает».

Swagger защищён отдельно — [SwaggerAuthMiddleware.cs](../AscLocal.WebApi/Middleware/SwaggerAuthMiddleware.cs), который добавляется **только вне Development**. Там `/swagger/index.html` и `/swagger/v1/swagger.json` требуют аутентифицированного пользователя с ролью `Admin`, а всем остальным отдаётся 403.

Совпадение идёт по **двум точным путям**, остальные ресурсы Swagger не покрыты. Считайте это защитой «UI и документ нельзя просмотреть», а не закрытым префиксом маршрута.

## Построчное сужение: `FilterByUser`

Файл, который нужно знать: [AscLocal.Core/Extentions/IQueryableFiltersByUserExtesions.cs](../AscLocal.Core/Extentions/IQueryableFiltersByUserExtesions.cs). И папка (`Extentions`), и класс (`IQueryableFiltersByUserExtesions`, он же имя файла) в исходниках написаны с опечатками. Ищите по `FilterByUser`, оно написано верно.

`FilterByUser` не выполняет запрос, а возвращает новый — с добавленным условием. Все перегрузки, кроме одной, имеют одинаковую форму:

```csharp
if (user.IsNotAuthenticated() || user.IsAdmin())
    return query;                 // без ограничений
return query.Where(/* достижимо из привязки, принадлежащей user.GetUserId() */);
```

Исключение — перегрузка для `PrivateClientConfiguration`: она проверяет только `IsNotAuthenticated()` и вообще не имеет обхода для администратора — см. таблицу ниже.

> **Осторожно.** `FilterByUser` — инструмент сужения, а не шлюз авторизации. Для неаутентифицированного вызывающего он возвращает запрос *без фильтра* в расчёте на то, что аутентификацию уже обеспечил конвейер. Администраторы видят всё.

### Иерархия и привязки

```mermaid
graph TD
    U(("пользователь"))
    UD["UserDeparmentReadAccess"]
    UB["UserBrigadeReadAccess"]
    UW["UserWellCardReadAccess"]

    DEP["RefDepartment<br/><i>дерево НЕ наследуется</i>"]
    BR["RefBrigade"]
    FLD["RefField"]
    CLU["RefCluster"]
    WL["RefWell"]
    WC["WellCard"]
    ST["Stage"]
    CHD["DailyActivity, DailyGeneralInformation,<br/>BHAComponentInfo, FluidInfo, EngineerInStage<br/>(IFilterableByStage)"]
    ROWS["PlanRow, MeasurementRow, WellWorks"]
    OPS["WellWorkOperation"]

    U --> UD --> DEP
    U --> UB --> BR
    U --> UW --> WC

    DEP --> BR
    DEP --> FLD --> CLU --> WL
    FLD -->|"денормализованный FieldId"| WL
    FLD --> WC
    BR --> WC
    WC --> ST --> CHD
    WC --> ROWS --> OPS

    style UD fill:#d4edda,stroke:#2e8b57
    style UB fill:#d4edda,stroke:#2e8b57
    style UW fill:#d4edda,stroke:#2e8b57
```

Зелёным выделены **единственные три** точки, где доступ задаётся явно. Всё остальное достигается переходами по этому графу: собственных привязок у месторождения, куста и скважины нет.

Три пути к `WellCard` (через департамент, через бригаду, напрямую) объединяются по «или» — достаточно любого.

Доступ выдаётся тремя связующими таблицами в [AscLocal.Core/Models/Entities](../AscLocal.Core/Models/Entities): `UserDeparmentReadAccess` (sic), `UserBrigadeReadAccess`, `UserWellCardReadAccess`.

> **Простыми словами.** «Привязка» — это строка в одной из этих таблиц: пользователь → департамент, пользователь → бригада или пользователь → карточка скважины. Больше никаких источников доступа нет.

`RefWell` несёт и `ClusterId`, и `FieldId`. Фильтр использует денормализованный `FieldId`, чтобы дойти до департамента одним переходом, а не через куст.

> **Осторожно.** Дерево департаментов не даёт унаследованного доступа. `RefDepartment` ссылается сам на себя, но перегрузка для `RefDepartment` сопоставляет только **прямые** строки `UserDeparments` пользователя: привязка к родительскому департаменту не даёт доступа к дочерним. Если нужен доступ к поддереву, его придётся написать — сегодня ничто в `FilterByUser` по дереву не ходит.

У `RefDepartment` есть ещё коллекция `Devices` (`ICollection<RefDevice>`) — так иерархия добирается до области Datavizor. Эндпоинты, привязанные к прибору, через неё не сужаются (см. [api-surface.md](api-surface.md)).

### По чему фильтрует каждая перегрузка

| Запрос по | Предикат | Вызывается? |
|---|---|---|
| `PrivateClientConfiguration` | `UserId == текущий пользователь` — **единственная перегрузка без обхода для администратора** (конфигурации личные) | да, 5 мест |
| `RefDepartment` | есть строка `UserDeparments` для этого пользователя | да |
| `RefBrigade` | собственная привязка к бригаде **или** привязка к её департаменту | да |
| `RefField` | привязка к департаменту | да |
| `RefCluster` | привязка месторождение → департамент | да |
| `RefWell` | привязка месторождение → департамент (через `FieldId`) | да |
| `WellCard` | привязка месторождение → департамент **или** привязка к бригаде **или** прямая привязка к карточке скважины | да |
| `Stage` | та же тройка, достигаемая через `WellCard` | да |
| `WellWorks` | та же тройка через `WellCard` | **нет** |
| `PlanRow` | та же тройка через `WellCard` | **нет** |
| `MeasurementRow` | та же тройка через `WellCard` | **нет** |
| `WellWorkOperation` | та же тройка через `WellCardWorksSummary.WellCard` | **нет** |
| любой `TEntity : class, IFilterableByStage` | та же тройка через `Stage.WellCard` — универсальная перегрузка для потомков суточного рапорта, привязанных к этапу | да (5 сущностей) |

Это все 13 перегрузок; ничто в журнале скважины не фильтруется иным способом.

**Четыре перегрузки из тринадцати не вызываются нигде.** Это не значит, что соответствующие данные открыты. `MeasurementsService` сужает доступ к замерам и плану не через их собственные перегрузки, а проверяя карточку: все его шесть запросов идут по `DbContext.WellCards.AsQueryable()…FilterByUser(_user)`. Эффект тот же, но при чтении кода легко решить, что перегрузка для `PlanRow` работает, хотя её никто не зовёт. С `WellWorkOperation` хуже — см. пробелы ниже.

Странность, о которой стоит знать: перегрузка для `PlanRow` объявлена с неиспользуемым обобщённым параметром (`FilterByUser<TEntity>(this IQueryable<PlanRow>, ...)`). Поэтому вызывающим приходится передавать аргумент типа, который игнорируется.

### Правило для нового кода

> **Известные пробелы на момент написания.** Во всех случаях карточка скважины загружается по переданному идентификатору без сужения, поэтому эндпоинт отвечает и по карточке, к которой у вызывающего нет привязки. Не копируйте этот приём; если вы уже правите такой файл — закройте пробел.

| Место | Что делает | Чем опасно |
|---|---|---|
| [WorkDistributionService](../AscLocal.Core/Services/WorkDistribution/WorkDistributionService.cs) | `WellCards.FirstOrDefaultAsync(x => x.Id == wellcardId)` в четырёх местах | чтение распределения работ по чужой карточке. См. [reports.md](reports.md#авторизация) |
| [ChannelService.GetArchiveChannels](../AscLocal.Core/Services/Channel/ChannelService.cs) | `DbContext.WellCards.AsQueryable()` без `FilterByUser` | контекст чужой карточки по подставленному `wellCardId` |
| [ArchiveDataRetrievalService](../AscLocal.Core/Services/Archive/ArchiveDataRetrievalService.cs) | то же | то же, на пути чтения архива |
| [WellWorksService.UpdateOperationsPartially](../AscLocal.Core/Services/Central/WellWorks/WellWorksService.cs) | `WellWorkOperations.Where(x => operationIds.Contains(x.Id))` — **ни `FilterByUser`, ни `[Authorize]`** на действии контроллера | **запись**, а не чтение: см. ниже |

> **Осторожно.** Последний случай стоит особняком, потому что это единственный пробел на **изменяющем** пути. `UpdateOperationsPartially` патчит поля рефлексией по строковому имени из тела запроса (`typeof(WellWorkOperation).GetProperty(field.Key)` + `Convert.ChangeType`), то есть позволяет записать произвольное writable-свойство сущности, выбранной по голому `Id`. Остальные три метода `WellWorksService` — `GetWellTrajectories`, `GetWellWorksAsync`, `ImportWellWorksPlanFact` — сужение **выполняют**.

**Любой новый запрос по сущностям журнала скважины или справочникам должен проходить через `FilterByUser`.**

- Добавьте перегрузку, если ваша сущность не покрыта.
- Либо реализуйте [IFilterableByStage](../AscLocal.Core/Services/DailyReports/FIlter/IFilterableByStage.cs) и получите универсальную перегрузку бесплатно. `BHAComponentInfo`, `DailyActivity`, `DailyGeneralInformation`, `EngineerInStage` и `FluidInfo` уже так сделаны.
- Обратите внимание на написание: папка называется `FIlter` с заглавной I, а пространство имён внутри — правильное `...DailyReports.Filter`.
- Обоснование того, почему это делается в `IQueryable`, а не только политиками, записано в [adr/0004-filter-by-user.md](adr/0004-filter-by-user.md).
- В репозитории есть субагент только для чтения, [.claude/agents/data-access-audit.md](../.claude/agents/data-access-audit.md). Его единственная задача — проверять изменённый код на это.

## `IUserAccessor`

[IUserAccessor.cs](../AscLocal/Services/IUserAccessor.cs) — абстракция из трёх методов, от которой зависят фильтры: `long? GetUserId()`, `bool IsAdmin()`, `bool IsNotAuthenticated()`.

Ещё одна ловушка для поиска: файл лежит в проекте `AscLocal`, но его пространство имён — `AscLocal.Core.Abstract`.

У него ровно одна реализация, [AspNetUserAccessor.cs](../AscLocal.WebApi/Extensions/Identity/AspNetUserAccessor.cs), зарегистрированная как scoped только в WebApi. Scoped значит «один экземпляр на HTTP-запрос». Реализация оборачивает `IHttpContextAccessor` и инициализируется лениво при первом обращении — так claims читаются *после* отработки middleware аутентификации. Затем она кэширует идентификатор пользователя, признак аутентификации и признак администратора на время scope.

Один острый угол: `GetUserId()` возвращает `Convert.ToInt64(...)` от claim name-identifier, который для анонимного вызывающего равен **`0`, а не `null`**. Поэтому проверка `GetUserId() is null` для определения «пользователя нет» не работает. Для этого и существует `IsNotAuthenticated()`, и именно поэтому каждая перегрузка фильтра проверяет `IsNotAuthenticated()`, а не идентификатор.

**У фоновой работы нет `HttpContext`.** Поэтому задания Quartz, hosted-сервисы и конвейер синхронизации не могут использовать `AspNetUserAccessor`. Они либо вообще работают вне фильтра (синхронизация пишет доверенные данные из другой установки), либо нуждаются в собственной реализации `IUserAccessor`.

> **Осторожно.** Не тянитесь к `IHttpContextAccessor` внутри задания.

## Частые ошибки новичка

- `[Authorize]` на `AccountController` «чтобы закрыть всё» блокирует `Login`.
- Политика без `FilterByUser`: пользователь пройдёт проверку, но увидит чужие строки.
- Поиск файла фильтров по правильному написанию: в исходниках `Extentions` и `IQueryableFiltersByUserExtesions`.
- Ожидание, что привязка к родительскому департаменту откроет дочерние: дерево не наследуется.
- Мысль, что при `Auth:Enabled = false` всё работает: явные политики начнут отказывать.
- Проверка `GetUserId() is null` вместо `IsNotAuthenticated()`.
- Прямое обращение к `WellCards` в новом сервисе — так и появляются пробелы из таблицы выше.
