# Поверхность REST API

Эта страница сопоставляет 35 контроллеров `AscLocal.WebApi` с их политикой авторизации,
сервисом за ними и тем, сужаются ли их запросы по пользователю. Это навигационное пособие, а не
справочник по формам запросов и ответов — они берутся из Swagger, который генерируется из
русской XML-документации на самих действиях (`http://localhost:5000/swagger`, см.
[getting-started.md](getting-started.md)).

## Как строится маршрут

Большинство контроллеров наследуют
[CustomControllerBase](../AscLocal.WebApi/Abstract/CustomControllerBase.cs) (обычно через
[AppServiceControllerBase&lt;TService&gt;](../AscLocal.WebApi/Abstract/AppServiceControllerBase.cs)),
который несёт `[ApiController]`, `[Route("api/[controller]/[action]")]` и
`[Authorize(AuthenticationSchemes = "Identity.Application")]`. Поэтому форма по умолчанию —
**`api/{Controller}/{Action}`**. Три контроллера, уже наследующие этот шаблон, объявляют его
дословно ещё раз — [BrigadeController.cs](../AscLocal.WebApi/Controllers/BrigadeController.cs),
[ClientConfigurationController.cs](../AscLocal.WebApi/Controllers/ClientConfigurationController.cs)
и [DailyGeneralInformationController.cs](../AscLocal.WebApi/Controllers/DailyGeneralInformationController.cs) —
поэтому попадание по `[Route(` **не** означает, что контроллер отклоняется от формы по умолчанию.

Шесть контроллеров стоят вне этой базы и повторяют атрибуты сами. Три из них используют
`api/[controller]` **без** `[action]`, поэтому их маршруты берутся из HTTP-глагола и собственного
шаблона метода:

| Контроллер | Базовый тип | Шаблон маршрута |
|---|---|---|
| `AccountController` | `ControllerBase` | `api/[controller]` |
| `RolesController` | `ControllerBase` | `api/[controller]` |
| `WorkDistributionByHourController` | `ControllerBase` (первичный конструктор) | `api/[controller]` |
| `AssemblyController` | `ControllerBase` | `api/[controller]/[action]` |
| `ServerController` | `ControllerBase` | `api/[controller]/[action]` |
| `DeviceController` | `Controller` | `api/[controller]/[action]` |

Две ловушки именования вытекают из того, что `[controller]` берётся из имени **класса**, а не
файла:

- `RolesController.cs` объявляет `public class RoleController`, поэтому маршрут —
  **`api/Role`**, а не `api/Roles`.
- `MeasurmentsController.cs` объявляет `public class MeasurementsController`, поэтому маршрут —
  **`api/Measurements`** (написано верно), хотя файл назван неверно.

Единственный **абсолютный** маршрут в API — алиас на `DailyValuesController`: действие
`GetDailyValuesInfo` помимо обычного `api/DailyValues/GetDailyValuesInfo` объявляет
`[HttpGet("/api/DailyParamsEditor/GetAll")]`. Ведущий слэш выводит его из шаблона класса, так
что контроллера `DailyParamsEditor` в решении нет, а путь такой есть. Больше таких случаев нет
ни одного.

`UserAccessContoller.cs` написан с ошибкой и в файле, и в классе, поэтому его маршрут на самом
деле — `api/UserAccessContoller`. См.
[conventions.md](conventions.md#опечатки-в-идентификаторах-которые-нужно-искать-буквально).

Один контроллер удваивает сегмент действия. `ReportController` наследует
`api/[controller]/[action]` **и** объявляет `[HttpGet("[action]")]` на обоих действиях; шаблоны
конкатенируются, поэтому реальные маршруты —
`api/Report/GetExcelReport/GetExcelReport` и
`api/Report/GenerateExcelReportForToday/GenerateExcelReportForToday` — см. [reports.md](reports.md).
`AccountController` и `RolesController` используют тот же стиль `[HttpVerb("[action]")]`, но их
собственный шаблон не содержит `[action]`, поэтому их маршруты остаются односегментными, как
указано выше.

## Справочные данные и иерархия скважин

`Default` на уровне класса (любая из пяти ролей), изменяющие действия — `Admin`. Каждый из этих
сервисов сужает свои запросы через `FilterByUser`, поэтому два пользователя с разными
привязками к департаментам видят разные строки из одного и того же эндпоинта.

| Контроллер | Сервис | Политика | `FilterByUser` |
|---|---|---|---|
| `DepartmentController` | `RefServices/Department/DepartmentService` | `Default` / `Admin` | да |
| `FieldController` | `RefServices/Field/FieldService` | `Default` / `Admin` | да |
| `ClusterController` | `RefServices/Cluster/ClusterService` | `Default` / `Admin` | да |
| `WellController` | `RefServices/Well/WellService` | `Default` / `Admin` | да |
| `BrigadeController` | `RefServices/Brigade/BrigadeService` | `Default` / `Admin` | да |
| `WellCardController` | `Central/WellCards/WellCardService` | `Default` / `Admin` | да |

## Телеметрия, архив и тренды (область Datavizor)

Чтение — `IDT.Datavizor.ReadOnly`, запись — `IDT.Datavizor`. Эти эндпоинты привязаны в основном
к прибору, а не к иерархии: они ключуются серийными номерами приборов и читают singleton-кэши
или архив, поэтому `FilterByUser` к большинству из них не применяется.

«В основном» — потому что два из них всё-таки читают `WellCards` из БД по переданному `Ulid`, и
читают **без сужения**: `ChannelService.GetArchiveChannels` (строка 115) и
`ArchiveDataRetrievalService` (строка 44). Подставив чужой `wellCardId`, клиент с ролью
`IDT.Datavizor user` получит контекст чужой карточки. Это тот же класс пробела, что и в
`WorkDistributionService`, — полный список в
[data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).

| Контроллер | Сервис | Политика |
|---|---|---|
| `ArchiveController` | `Archive/ArchiveDataService` (через `IArchiveDataRetrievalService`, который DI разрешает в кэширующий декоратор `CachedArchiveDataRetrievalService`) | `IDT.Datavizor.ReadOnly` |
| `ChannelController` | `Channel/ChannelService` | `IDT.Datavizor.ReadOnly` (на каждое действие) |
| `DailyValuesController` | `DailyValues/DailyValuesService` | `IDT.Datavizor.ReadOnly` |
| `DrillingOperationController` | `DrillingOperations/DrillingOperationsService` | `IDT.Datavizor.ReadOnly` |
| `WorkModeOperationsController` | `RefServices/WorkModeOperation/WorkModeOperationService` | `IDT.Datavizor.ReadOnly` |
| `DeviceController` | `Device/DeviceConnectionsService` | `IDT.Datavizor.ReadOnly` |
| `WorksController` | `Central/WellWorks/WellWorksService` | `IDT.Datavizor.ReadOnly`; только `ImportWellWorks` повышает её до `IDT.Datavizor`. Три метода из четырёх сужаются через `FilterByUser`, потому что работы по скважине привязаны к карточке |

`WorksController` — исключение из правила этого раздела: его сервис работает по иерархии, а не
по прибору. Сужение есть у `GetWellTrajectories`, `GetWellWorksAsync` и `ImportWellWorksPlanFact`,
но **не** у `UpdateOperationsPartially`. И именно он ещё и не объявляет собственного
`[Authorize]`, поэтому работает под `IDT.Datavizor.ReadOnly` уровня класса. Итог: роль только
для чтения может патчить операции работ по **любой** карточке, подставив идентификаторы операций.
Подробности — в
[data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).

## Журнал скважины (область Report)

Политики объявляются **на каждое действие**: `IDT.Report` для изменений, `IDT.Report.ReadOnly`
для чтения. Все они — потомки `Stage` или `WellCard`, и все сужаются через `FilterByUser` — пять
привязанных к этапу через
[IFilterableByStage](../AscLocal.Core/Services/DailyReports/FIlter/IFilterableByStage.cs).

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

`MeasurmentsController` — тот, что отклоняется: изменения требуют `Editors`, а не `IDT.Report`,
и два его действия опускаются до `Default`.

Справочные данные, читаемые только из журнала, тоже сидят на политиках Report, поэтому эти два
**не** на `Default`, как остальная иерархия:

| Контроллер | Сервис | Политика |
|---|---|---|
| `BHAComponentTypesController` | `RefServices/BHAComponentType/BHAComponentTypeService` | `IDT.Report.ReadOnly` |
| `FluidTypesController` | `RefServices/FluidType/FluidTypeService` | `IDT.Report.ReadOnly` |

## Отчёты

| Контроллер | Сервис | Политика |
|---|---|---|
| `ReportController` | `DailyValues/DailyValuesReportService` | `IDT.Datavizor.ReadOnly` |
| `WorkDistributionByHourController` | `WorkDistribution/WorkDistributionService` | `IDT.Datavizor.ReadOnly` |

Оба возвращают xlsx, собранный из встроенных шаблонов, — см. [reports.md](reports.md).

## Конфигурация

`Admin` на каждом действии. Эти контроллеры пишут строки `configuration_values` через
`OptionsServiceBase` и являются единственным предусмотренным способом изменить опцию во время
работы; см. [configuration.md](configuration.md).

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

1. Наследуйтесь от `AppServiceControllerBase<TService>`, если нет причин иначе, — вы получаете
   маршрут, схему аутентификации, `GetCurrentUserId()` и `GetProblemDetails(ErrorBase)`.
2. Выбирайте политику по области, а не по сущности: одни и те же строки `RefFluidType` —
   `Default` через иерархию и `IDT.Report.ReadOnly` через журнал.
3. Если запрос затрагивает иерархию скважин или журнал, пропустите его через `FilterByUser` — см.
   [data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).
4. Зарегистрируйте сервис вручную в `AddCore()`; сканирования сборок нет.
5. Возвращайте `OneOf<T, ErrorBase>` и распаковывайте через `result.Match(...)` —
   [architecture.md](architecture.md#слои-запроса-от-контроллера-к-сервису-и-к-ef) объясняет,
   почему сосуществуют два диалекта результата и каким пользоваться.
