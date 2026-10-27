# Отчёты

Каждый отчёт в системе — это файл xlsx, собранный MiniExcel по шаблону. Ничего не хранится:
`DbSet` для отчётов нет, таблицы сформированных файлов нет, и — см. предупреждение в конце — нет
даже каталога с ними.

## Пять шаблонов

Они лежат в [AscLocal.WebApi/ExcelTemplates](../AscLocal.WebApi/ExcelTemplates). Пути собраны в
[StaticData/FileConstants.cs](../AscLocal.Core/StaticData/FileConstants.cs), там же хранится тип
содержимого xlsx.

> **Пути отсчитываются от рабочего каталога процесса**, а не от расположения сборки:
> `Path.Combine("ExcelTemplates", "...")` без `AppContext.BaseDirectory`. Csproj копирует
> шаблоны в выходной каталог, поэтому это работает, когда процесс запущен из собственной папки, —
> и ломает *каждый* отчёт, когда нет (юнит systemd без `WorkingDirectory=`, контейнер с другим
> `WORKDIR`). Если отчёты сломались после изменения развёртывания, сначала проверьте рабочий
> каталог.

| Шаблон | Кто формирует | Через что доступен |
|---|---|---|
| `daily_report_template.xlsx` | `DailyValues/DailyValuesReportService` | `GET api/Report/GetExcelReport/GetExcelReport`, `GET api/Report/GenerateExcelReportForToday/GenerateExcelReportForToday` (сегмент действительно удвоен — см. ниже) |
| `measurements_template.xlsx` | `DailyReports/MeasurementsService` | `GET api/Measurements/ExportMeasurements` |
| `plan_template.xlsx` | `DailyReports/MeasurementsService` | `GET api/Measurements/ExportPlanRows` |
| `work_distribution_template.xlsx` | `WorkDistribution/WorkDistributionService` | `GET api/WorkDistributionByHour/excel` |
| `work_periods_template.xlsx` | `WorkDistribution/WorkDistributionService` | `GET api/WorkDistributionByHour/periods-excel` |

`ReportController` — единственное место в API, где сегмент действия встречается дважды:
контроллер наследует `api/[controller]/[action]` от `CustomControllerBase`, а его действия
добавляют сверху `[HttpGet("[action]")]`, и ASP.NET конкатенирует оба шаблона. Остальные
эндпоинты отчётов маршрутизируются обычно, потому что `WorkDistributionByHourController`
объявляет собственный шаблон `api/[controller]` — он также стоит вне `CustomControllerBase`,
поэтому несёт не `[Authorize(AuthenticationSchemes = "Identity.Application")]`, а только свою
политику.

`MeasurementsService` и `WorkDistributionService` вызывают `SaveAsByTemplateAsync`;
`DailyValuesReportService` по-прежнему вызывает синхронный `SaveAsByTemplate`. Шаблоны
заполняются из плоского DTO, поэтому добавление поля в отчёт означает добавление его в DTO *и*
в шаблон — шаблон это данные, а не код, и компилятор не сообщит о плейсхолдере, за которым нет
свойства.

## Суточный отчёт

[DailyValuesReportService](../AscLocal.Core/Services/DailyValues/DailyValuesReportService.cs)
строит его в три шага:

1. **Выбор прибора.** Если вызывающий не передал серийный номер, берётся последний подключённый
   прибор из `DeviceInfoCacheService` — так что «суточный отчёт» без аргументов означает «по тому
   прибору, который отозвался последним», а в установке с несколькими приборами это нестабильный
   выбор.
2. **Сбор данных.** `DailyValuesCalculationService.GetDailyValuesAsync(date, deviceId)` — для
   чисел, `DeviceConnectionsService.GetDeviceInfoBySerialNumberAsync` — для шапки (заказчик,
   подрядчик, месторождение, куст). Если прибор неизвестен, весь вызов возвращает `null`, и
   эндпоинт отвечает соответственно — отсутствующий прибор выглядит так же, как день без данных.
3. **Формирование.** `GenerateExcelDocument` записывает шаблон в поток в памяти, обёрнутый в
   `FileDto` с именем `Отчет от <дата>.xlsx`, и контроллер возвращает его как загрузку файла.

Отдельные показатели извлекаются из суточных значений по члену `DailyParamEnum` — время
циркуляции, время бурения по режимам, пробег талевого каната и так далее. Эти значения
перечисления **и есть** засеянные идентификаторы `DailyParam`, поэтому засеянные идентификаторы
нельзя перенумеровывать (см.
[database-and-migrations.md](database-and-migrations.md#конфигурация-сущностей-и-начальные-данные)).

## Замеры и план: экспорт и импорт

`MeasurementsService` — единственный, кто работает в обоих направлениях. Экспорт формирует два
шаблона для карточки скважины (`ExportMeasurements`, `ExportPlanRows`, оба принимают `Ulid`).
Импорт идёт в другую сторону — `PUT ImportMeasurements` и `PUT ImportPlanRows` принимают
загруженный `IFormFile` и код формата (`MeasurementsExcelFormatCode`, `PlanExcelFormatCode`),
потому что файлы инклинометрии приходят в нескольких сторонних раскладках.
`GetMeasurementsTemplateTypes` и `GetPlanTemplateTypes` перечисляют эти коды для клиента.

Так что шаблоны xlsx здесь описывают только форму *вывода*; формы ввода перечислены в кодах
форматов, и поддержка новой раскладки означает расширение перечисления и разбора, а не
шаблонов.

## Отчёты о распределении работ

[WorkDistributionService](../AscLocal.Core/Services/WorkDistribution/WorkDistributionService.cs)
отвечает на вопрос «на что ушло время» для карточки скважины и прибора за окно, в двух формах:
по часам (`work_distribution_template.xlsx`) и по непрерывным периодам
(`work_periods_template.xlsx`). Ось группировки — **режим работы** (`RefWorkModeOperation`), а не
буровая операция — см. [domain.md](domain.md#телеметрия).

Все три его эндпоинта принимают `wellcardId` как `Ulid` плюс серийный номер прибора и окно,
поэтому находятся на стыке журнала и телеметрии.

## Генерация по расписанию

[ReportsGenerationJob](../AscLocal.Core/Jobs/ReportsGenerationJob.cs) запускается по
cron-выражению из `ReportsGenerationConfig:CronTriggerExpression` (по умолчанию `0 15 0 ? * * *`,
то есть 00:15 ежедневно) и вызывает `GetOrGenerateReport(DateTime.Today.AddDays(-1), null, ct)` —
вчерашний отчёт по последнему подключённому прибору.

```mermaid
graph LR
    subgraph ONDEMAND["по запросу"]
        R1["ReportController.GetExcelReport"]
        S1["DailyValuesReportService"]
        C1["DailyValuesCalculationService → цифры"]
        C2["DeviceInfoCacheService → шапка"]
        M1["MiniExcel.SaveAsByTemplate<br/>(синхронный!)"]
        T1[("daily_report_template.xlsx")]
        F1["FileDto → File(...) клиенту"]
    end
    subgraph CRON["по расписанию"]
        J["ReportsGenerationJob<br/>cron 00:15"]
        S2["тот же GetOrGenerateReport<br/>за вчера"]
        GC(["FileDto отбрасывается,<br/>MemoryStream уходит в GC"])
    end

    R1 --> S1
    S1 --> C1
    S1 --> C2
    C1 --> M1
    T1 --> M1 --> F1
    J --> S2 --> GC

    style GC fill:#f8d7da,stroke:#b22222
```

> **Задание отбрасывает свой результат.** `GetOrGenerateReport` возвращает `FileDto` с потоком в
> памяти, а задание игнорирует возвращаемое значение. Ничто не записывает файл куда-либо, так что
> плановый запуск не имеет наблюдаемого результата — он только расходует вычисления. В согласии с
> этим две опции, намекающие на обратное, **мёртвые**: `DailyReportsGenerationOptions`
> внедряется и в `DailyValuesReportService`, **и** в `ReportsGenerationJob`, и не читается ни тем,
> ни другим, поэтому `PathToReportsDirectory` (`/var/lib/datavizor/export` в засеянных значениях
> по умолчанию, `./Отчеты` в `appsettings.json` — им и не нужно было совпадать, ведь никто не
> читает ни то, ни другое) и `ArchiveDepthMonth` ни на что не влияют. Что-то делает только
> `CronTriggerExpression`, и делает это из
> [Jobs/Quartz.cs](../AscLocal.Core/Jobs/Quartz.cs), а не из сервиса.
>
> **Но «не используется» не значит «можно писать что угодно».** Обе мёртвые опции проверяет
> [DailyReportsGenerationOptionsValidator](../AscLocal.Configuration.Shared/Options/AscLocal/Validators/DailyReportsGenerationOptionsValidator.cs),
> который стоит на `ValidateOnStart()`: путь должен быть синтаксически корректным, а
> `ArchiveDepthMonth` — лежать в диапазоне 1–36. Мусорное значение в любой из них **уронит старт
> WebApi**, хотя на поведение отчётов оно не влияет. Это самый неочевидный способ не поднять
> хост из всех, что есть в проекте.
>
> Итак: отчёты доходят до пользователей только скачиванием из API. Если нужно, чтобы плановый
> экспорт действительно создавал файлы, это функциональность, которую нужно реализовать, а не
> настройка, которую нужно поправить.

Две мелкие заметки об этом же задании: его триггер несёт и `StartNow()`, и cron-расписание
(побеждает cron, поэтому `StartNow()` ничего не делает), и, как и у любого задания здесь, нет
`[DisallowConcurrentExecution]` — формирование отчётов самое медленное задание в наборе,
поэтому cron-выражение, срабатывающее быстрее завершения запуска, будет накладываться само на
себя.

## Авторизация

Эндпоинты отчётов находятся в области Datavizor: `IDT.Datavizor.ReadOnly` и на
`ReportController`, и на `WorkDistributionByHourController`. Экспорт замеров и плана
следует политикам своего контроллера (`Editors` для изменений, `IDT.Report.ReadOnly` или
`Default` для чтения) — см. [api-surface.md](api-surface.md).

Обратите внимание, что это значит для изоляции данных. Суточный отчёт привязан к прибору и **не**
проходит через `FilterByUser`, поэтому любой пользователь с `IDT.Datavizor.ReadOnly` может
запросить отчёт по любому серийному номеру прибора, который сможет назвать.

Эндпоинты распределения работ хуже: они принимают `Ulid` карточки скважины, а
`WorkDistributionService` ищет эту карточку простым
`_dbContext.WellCards.FirstOrDefaultAsync(x => x.Id == wellcardId)` — **ни одного `FilterByUser`
во всём сервисе**. Пользователь, который может угадать или получить идентификатор карточки
другого заказчика, получает данные шапки этой карточки и её распределение работ. Считайте это
известным пробелом, а не проектным решением, и добавьте сужение, если трогаете этот сервис;
нарушаемое правило изложено в
[data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).
