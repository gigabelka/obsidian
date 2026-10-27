# Поверхность REST API

Эта страница сопоставляет 35 контроллеров `AscLocal.WebApi` с их политикой авторизации, сервисом за ними и тем, сужаются ли их запросы по пользователю. Это навигационное пособие, а не справочник по формам запросов и ответов.

Формы запросов и ответов берите из Swagger. Он генерируется из русской XML-документации на самих действиях: `http://localhost:5000/swagger` (см. [getting-started.md](getting-started.md)).

## Коротко для новичка

- Маршрут по умолчанию — **`api/{Controller}/{Action}`**. Сегмент `[controller]` берётся из имени **класса**, а не файла.
- **Политика авторизации** — именованное правило вроде «роль Admin». Она может стоять на классе контроллера или на отдельном действии; смотрите на оба уровня.
- `FilterByUser` сужает строки по привязкам пользователя. У эндпоинтов области Datavizor его обычно нет: они работают по прибору, а не по иерархии.
- Два места в этой области всё же читают карточку скважины без сужения — это известный пробел.
- Все контроллеры собраны в таблицы ниже: контроллер, сервис, политика, наличие сужения.
- Опечатки в именах классов меняют маршрут. Ищите контроллер по классу, а не по имени файла.
- Новый эндпоинт наследуйте от готовой базы и не забудьте `FilterByUser`, если он трогает иерархию.

## Как строится маршрут

Большинство контроллеров наследуют [CustomControllerBase](../AscLocal.WebApi/Abstract/CustomControllerBase.cs) — обычно через [AppServiceControllerBase&lt;TService&gt;](../AscLocal.WebApi/Abstract/AppServiceControllerBase.cs). База несёт готовый набор атрибутов: `[ApiController]`, `[Route("api/[controller]/[action]")]` и `[Authorize(AuthenticationSchemes = "Identity.Application")]`.

Поэтому форма по умолчанию — **`api/{Controller}/{Action}`**.

Три контроллера, уже наследующие этот шаблон, объявляют его дословно ещё раз — [BrigadeController.cs](../AscLocal.WebApi/Controllers/BrigadeController.cs), [ClientConfigurationController.cs](../AscLocal.WebApi/Controllers/ClientConfigurationController.cs) и [DailyGeneralInformationController.cs](../AscLocal.WebApi/Controllers/DailyGeneralInformationController.cs). Поэтому попадание по `[Route(` **не** означает, что контроллер отклоняется от формы по умолчанию.

Шесть контроллеров стоят вне этой базы и повторяют атрибуты сами. Три из них используют `api/[controller]` **без** `[action]`, поэтому их маршруты берутся из HTTP-глагола и собственного шаблона метода:

| Контроллер | Базовый тип | Шаблон маршрута |
|---|---|---|
| `AccountController` | `ControllerBase` | `api/[controller]` |
| `RolesController` | `ControllerBase` | `api/[controller]` |
| `WorkDistributionByHourController` | `ControllerBase` (первичный конструктор) | `api/[controller]` |
| `AssemblyController` | `ControllerBase` | `api/[controller]/[action]` |
| `ServerController` | `ControllerBase` | `api/[controller]/[action]` |
| `DeviceController` | `Controller` | `api/[controller]/[action]` |

Две ловушки именования вытекают из того, что `[controller]` берётся из имени **класса**, а не файла:

- `RolesController.cs` объявляет `public class RoleController`, поэтому маршрут — **`api/Role`**, а не `api/Roles`.
- `MeasurmentsController.cs` объявляет `public class MeasurementsController`, поэтому маршрут — **`api/Measurements`** (написано верно), хотя файл назван неверно.

> **Зачем это знать.** Искать контроллер удобнее по имени файла. Но класс и маршрут могут называться иначе, чем файл, — тогда поиск приведёт не туда.

Единственный **абсолютный** маршрут в API — алиас на `DailyValuesController`. Действие `GetDailyValuesInfo` помимо обычного `api/DailyValues/GetDailyValuesInfo` объявляет `[HttpGet("/api/DailyParamsEditor/GetAll")]`. Ведущий слэш выводит его из шаблона класса, так что контроллера `DailyParamsEditor` в решении нет, а путь такой есть. Больше таких случаев нет ни одного.

`UserAccessContoller.cs` написан с ошибкой и в файле, и в классе, поэтому его маршрут на самом деле — `api/UserAccessContoller`. См. [conventions.md](conventions.md#опечатки-в-идентификаторах-которые-нужно-искать-буквально).

Один контроллер удваивает сегмент действия. `ReportController` наследует `api/[controller]/[action]` **и** объявляет `[HttpGet("[action]")]` на обоих действиях. Шаблоны конкатенируются, поэтому реальные маршруты — `api/Report/GetExcelReport/GetExcelReport` и `api/Report/GenerateExcelReportForToday/GenerateExcelReportForToday` (см. [reports.md](reports.md)).

`AccountController` и `RolesController` используют тот же стиль `[HttpVerb("[action]")]`, но их собственный шаблон не содержит `[action]`. Поэтому их маршруты остаются односегментными, как указано выше.

## Справочные данные и иерархия скважин

`Default` на уровне класса (любая из пяти ролей), изменяющие действия — `Admin`.

Каждый из этих сервисов сужает свои запросы через `FilterByUser`. Поэтому два пользователя с разными привязками к департаментам видят разные строки из одного и того же эндпоинта.

| Контроллер | Сервис | Политика | `FilterByUser` |
|---|---|---|---|
| `DepartmentController` | `RefServices/Department/DepartmentService` | `Default` / `Admin` | да |
| `FieldController` | `RefServices/Field/FieldService` | `Default` / `Admin` | да |
| `ClusterController` | `RefServices/Cluster/ClusterService` | `Default` / `Admin` | да |
| `WellController` | `RefServices/Well/WellService` | `Default` / `Admin` | да |
| `BrigadeController` | `RefServices/Brigade/BrigadeService` | `Default` / `Admin` | да |
| `WellCardController` | `Central/WellCards/WellCardService` | `Default` / `Admin` | да |

## Телеметрия, архив и тренды (область Datavizor)

Чтение — `IDT.Datavizor.ReadOnly`, запись — `IDT.Datavizor`.

Эти эндпоинты привязаны в основном к прибору, а не к иерархии. Их ключ — серийные номера приборов. Они читают singleton-кэши (один объект на весь процесс) или архив, поэтому `FilterByUser` к большинству из них не применяется.

«В основном» — потому что два из них всё-таки читают `WellCards` из БД по переданному `Ulid`, и читают **без сужения**: `ChannelService.GetArchiveChannels` и `ArchiveDataRetrievalService`. Подставив чужой `wellCardId`, клиент с ролью `IDT.Datavizor user` получит контекст чужой карточки. Это тот же класс пробела, что и в `WorkDistributionService`; полный список — в [data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).

| Контроллер | Сервис | Политика |
|---|---|---|
| `ArchiveController` | `Archive/ArchiveDataService` (через `IArchiveDataRetrievalService`, который DI разрешает в кэширующий декоратор `CachedArchiveDataRetrievalService`) | `IDT.Datavizor.ReadOnly` |
| `ChannelController` | `Channel/ChannelService` | `IDT.Datavizor.ReadOnly` (на каждое действие) |
| `DailyValuesController` | `DailyValues/DailyValuesService` | `IDT.Datavizor.ReadOnly` |
| `DrillingOperationController` | `DrillingOperations/DrillingOperationsService` | `IDT.Datavizor.ReadOnly` |
| `WorkModeOperationsController` | `RefServices/WorkModeOperation/WorkModeOperationService` | `IDT.Datavizor.ReadOnly` |
| `DeviceController` | `Device/DeviceConnectionsService` | `IDT.Datavizor.ReadOnly` |
| `WorksController` | `Central/WellWorks/WellWorksService` | `IDT.Datavizor.ReadOnly`; только `ImportWellWorks` повышает её до `IDT.Datavizor`. Три метода из четырёх сужаются через `FilterByUser`, потому что работы по скважине привязаны к карточке |

`WorksController` — исключение из правила этого раздела: его сервис работает по иерархии, а не по прибору. Сужение есть у `GetWellTrajectories`, `GetWellWorksAsync` и `ImportWellWorksPlanFact`, но **не** у `UpdateOperationsPartially`. И именно он ещё и не объявляет собственного `[Authorize]`, поэтому работает под `IDT.Datavizor.ReadOnly` уровня класса.

> **Осторожно.** Итог: роль только для чтения может патчить операции работ по **любой** карточке, подставив идентификаторы операций. Подробности — в [data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).

## Журнал скважины (область Report)

Политики объявляются **на каждое действие**: `IDT.Report` для изменений, `IDT.Report.ReadOnly` для чтения.

Сущности журнала — потомки `Stage` или `WellCard`, и доступ к ним сужается через `FilterByUser`. Пять сущностей привязаны к этапу и получают универсальную перегрузку через [IFilterableByStage](../AscLocal.Core/Services/DailyReports/FIlter/IFilterableByStage.cs). Исключение — `EngineerController`: инженеры не привязаны к карточке (см. таблицу).

| Контроллер | Сервис | Сужение через |
|---|---|---|
| `StageController` | `DailyReports/StageService` | перегрузка для `Stage`, плюс перегрузка для `WellCard` в одном запросе |
| `DailyActivityController` | `DailyReports/DailyActivityService` | `IFilterableByStage` |
| `DailyGeneralInformationController` | `DailyReports/DailyGeneralInformationService` | `IFilterableByStage` |
| `BHAComponentInfoController` | `DailyReports/BHAComponentInfoService` | `IFilterableByStage` |
| `FluidInfoController` | `DailyReports/FluidInfoService` | `IFilterableByStage` |
| `EngineerInStageController` | `DailyReports/EngineerInStageService` | `IFilterableByStage` |
| `EngineerController` | `DailyReports/EngineerService` | **нет** — инженеры это плоский список на всю установку, а не сущность на карточку |
| `MeasurmentsController` | `DailyReports/MeasurementsService` | перегрузка для `WellCard` — все шесть запросов сервиса идут через `DbContext.WellCards…FilterByUser(_user)`; собственные перегрузки для `MeasurementRow` и `PlanRow` существуют, но **не вызываются** |

`MeasurmentsController` — тот, что отклоняется: изменения требуют `Editors`, а не `IDT.Report`, и два его действия опускаются до `Default`.

Справочные данные, которые читают только из журнала, тоже закрыты политиками Report. Поэтому эти два **не** на `Default`, как остальная иерархия:

| Контроллер | Сервис | Политика |
|---|---|---|
| `BHAComponentTypesController` | `RefServices/BHAComponentType/BHAComponentTypeService` | `IDT.Report.ReadOnly` |
| `FluidTypesController` | `RefServices/FluidType/FluidTypeService` | `IDT.Report.ReadOnly` |

## Отчёты

| Контроллер | Сервис | Политика |
|---|---|---|
| `ReportController` | `DailyValues/DailyValuesReportService` | `IDT.Datavizor.ReadOnly` |
| `WorkDistributionByHourController` | `WorkDistribution/WorkDistributionService` | `IDT.Datavizor.ReadOnly` |

Оба возвращают xlsx — книгу Excel, собранную из встроенных шаблонов. См. [reports.md](reports.md).

## Конфигурация

`Admin` на каждом действии. Эти контроллеры пишут строки `configuration_values` через `OptionsServiceBase`. Это единственный предусмотренный способ изменить опцию во время работы; см. [configuration.md](configuration.md).

| Контроллер | Пишет опции для | Примечание |
|---|---|---|
| `DatavizorOptionsController` | `Datavizor` | его `ShutdownApplication` останавливает **этот хост** через `IHostApplicationLifetime` |
| `DevClientOptionsController` | `DevClient` | его `ShutdownApplication` останавливает **опросник приборов** по `DevClientHub`; `AppConfiguration:ServerOptions:Uri` исключён из обновлений |

## Администрирование

| Контроллер | Сервис | Политика |
|---|---|---|
| `UserController` | пользовательские сервисы `AscLocal.Identity` | `Admin`, кроме одного действия на `Default` |
| `RolesController` (класс `RoleController`) | менеджер ролей Identity | `Admin` |
| `UserAccessContoller` | `UserAccess/UserAccessService` | `Admin` — здесь выдаются привязки к департаментам, бригадам и карточкам скважин, то есть именно отсюда `FilterByUser` берёт данные |
| `ChannelDescriptorsController` | `ChannelDescriptors/ChannelDescriptorService` | `Admin` |

## Эндпоинты сессии и служебные

| Контроллер | Эндпоинты | Авторизация |
|---|---|---|
| `AccountController` | `POST api/Account/Login`, `POST api/Account/Logout`, `HEAD api/Account/CheckAuthorization` | на уровне класса нет — `Login` открыт потому, что авторизацию ничто не требует, а не из-за `[AllowAnonymous]` |
| `AssemblyController` | `GET api/Assembly/GetVersion`, `GET api/Assembly/IsMonitoringServer` (возвращает `CentralServerHubConnectionOptions:IsCentral`, то есть является ли эта установка центральной) | нет — оба анонимные проверки |
| `ServerController` | только `GET api/Server/GetServerTime`, возвращает `DateTime.Now` | `[Authorize]` **без политики**: любой аутентифицированный пользователь, какая бы ни была роль |
| `ClientConfigurationController` | публичные и приватные конфигурации клиента, всего десять действий | `Default` на классе и ничего выше ни на одном действии; приватные конфигурации сужаются перегрузкой `FilterByUser` для `PrivateClientConfiguration`, единственной без обхода для администратора. Публичные конфигурации не личные, поэтому не сужаются — а значит, `DeletePublicConfiguration` позволяет любой из пяти ролей удалить общую конфигурацию |

## Что это говорит при добавлении эндпоинта

1. Наследуйтесь от `AppServiceControllerBase<TService>`, если нет причин иначе. Вы получаете маршрут, схему аутентификации, `GetCurrentUserId()` и `GetProblemDetails(ErrorBase)`.
2. Выбирайте политику по области, а не по сущности. Одни и те же строки `RefFluidType` доступны через `Default` в иерархии и через `IDT.Report.ReadOnly` в журнале.
3. Если запрос затрагивает иерархию скважин или журнал, пропустите его через `FilterByUser` — см. [data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).
4. Зарегистрируйте сервис вручную в `AddCore()`; сканирования сборок нет.
5. Возвращайте `OneOf<T, ErrorBase>` и распаковывайте через `result.Match(...)`. [architecture.md](architecture.md#слои-запроса-от-контроллера-к-сервису-и-к-ef) объясняет, почему сосуществуют два диалекта результата и каким пользоваться.

## Частые ошибки новичка

- Поиск маршрута по имени файла: `RolesController.cs` даёт `api/Role`, а `MeasurmentsController.cs` — `api/Measurements`.
- Мысль, что `[Route(` в файле означает отказ от базового шаблона: три контроллера просто повторяют его дословно.
- Ожидание коротких маршрутов у `ReportController`: сегмент действия удваивается.
- Расчёт только на политику класса: на части контроллеров политика стоит на каждом действии.
- Поиск `FilterByUser` у Datavizor-эндпоинтов: они работают по прибору, а не по иерархии.
- Поиск контроллера `DailyParamsEditor`: это алиас `GetDailyValuesInfo`, а не отдельный класс.
