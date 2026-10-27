# Отчёты

Каждый отчёт в системе — это файл xlsx, который собирает библиотека MiniExcel по шаблону. Готовые отчёты нигде не хранятся: в БД нет ни `DbSet` для них, ни таблицы сформированных файлов, ни даже каталога на диске. Почему так — в разделе «Генерация по расписанию».

## Коротко для новичка

- Отчёт — это xlsx, собранный по одному из пяти шаблонов в `AscLocal.WebApi/ExcelTemplates`.
- Файл уходит клиенту сразу из памяти и никуда не сохраняется.
- Шаблон — это данные, а не код: новое поле добавляют и в DTO, и в xlsx.
- Пути к шаблонам считаются от рабочего каталога процесса, а не от папки сборки.
- Суточный отчёт без серийного номера строится по последнему подключённому прибору.
- Плановое задание по cron собирает отчёт и выбрасывает результат.
- Суточный отчёт и распределение работ не сужаются через `FilterByUser`.

## Пять шаблонов

Шаблоны лежат в [AscLocal.WebApi/ExcelTemplates](../AscLocal.WebApi/ExcelTemplates). Пути к ним собраны в [StaticData/FileConstants.cs](../AscLocal.Core/StaticData/FileConstants.cs). Там же хранится тип содержимого xlsx.

> **Осторожно.** Пути отсчитываются от рабочего каталога процесса, а не от расположения сборки. В коде стоит `Path.Combine("ExcelTemplates", "...")` без `AppContext.BaseDirectory`.
>
> Csproj копирует шаблоны в выходной каталог. Пока процесс запущен из собственной папки, всё работает. Когда это не так — ломается *каждый* отчёт. Примеры: юнит systemd без `WorkingDirectory=`, контейнер с другим `WORKDIR`.
>
> **Зачем это знать.** Если отчёты сломались после изменения развёртывания, сначала проверьте рабочий каталог.

| Шаблон | Кто формирует | Через что доступен |
|---|---|---|
| `daily_report_template.xlsx` | `DailyValues/DailyValuesReportService` | `GET api/Report/GetExcelReport/GetExcelReport`, `GET api/Report/GenerateExcelReportForToday/GenerateExcelReportForToday` (сегмент действительно удвоен — см. ниже) |
| `measurements_template.xlsx` | `DailyReports/MeasurementsService` | `GET api/Measurements/ExportMeasurements` |
| `plan_template.xlsx` | `DailyReports/MeasurementsService` | `GET api/Measurements/ExportPlanRows` |
| `work_distribution_template.xlsx` | `WorkDistribution/WorkDistributionService` | `GET api/WorkDistributionByHour/excel` |
| `work_periods_template.xlsx` | `WorkDistribution/WorkDistributionService` | `GET api/WorkDistributionByHour/periods-excel` |

`ReportController` — единственное место в API, где сегмент действия встречается дважды. Причина в маршрутизации. Контроллер наследует шаблон `api/[controller]/[action]` от `CustomControllerBase`. Его действия добавляют сверху `[HttpGet("[action]")]`. ASP.NET конкатенирует оба шаблона.

Остальные эндпоинты отчётов маршрутизируются обычно. `WorkDistributionByHourController` объявляет собственный шаблон `api/[controller]`. Он тоже стоит вне `CustomControllerBase`, поэтому несёт не `[Authorize(AuthenticationSchemes = "Identity.Application")]`, а только свою политику.

`MeasurementsService` и `WorkDistributionService` вызывают `SaveAsByTemplateAsync`. `DailyValuesReportService` по-прежнему вызывает синхронный `SaveAsByTemplate`.

Шаблоны заполняются из плоского DTO. Добавление поля в отчёт означает добавление его в DTO *и* в шаблон.

> **Осторожно.** Шаблон — это данные, а не код. Компилятор не сообщит о плейсхолдере, за которым нет свойства.

## Суточный отчёт

[DailyValuesReportService](../AscLocal.Core/Services/DailyValues/DailyValuesReportService.cs) строит его в три шага.

1. **Выбор прибора.** Если вызывающий не передал серийный номер, берётся последний подключённый прибор из `DeviceInfoCacheService`. Значит, «суточный отчёт» без аргументов — это отчёт по тому прибору, который отозвался последним. В установке с несколькими приборами выбор нестабильный.
2. **Сбор данных.** `DailyValuesCalculationService.GetDailyValuesAsync(date, deviceId)` даёт числа. `DeviceConnectionsService.GetDeviceInfoBySerialNumberAsync` даёт шапку: заказчик, подрядчик, месторождение, куст. Если прибор неизвестен, весь вызов возвращает `null`. Эндпоинт отвечает соответственно — отсутствующий прибор выглядит так же, как день без данных.
3. **Формирование.** `GenerateExcelDocument` записывает шаблон в поток в памяти. Поток оборачивается в `FileDto` с именем `Отчет от <дата>.xlsx`. Контроллер возвращает его как загрузку файла.

Отдельные показатели извлекаются из суточных значений по члену `DailyParamEnum`: время циркуляции, время бурения по режимам, пробег талевого каната и так далее.

Эти значения перечисления **и есть** засеянные идентификаторы `DailyParam`. Поэтому засеянные идентификаторы нельзя перенумеровывать (см. [database-and-migrations.md](database-and-migrations.md#конфигурация-сущностей-и-начальные-данные)).

> **Зачем это знать.** Числовые значения членов перечисления менять нельзя: они совпадают с засеянными идентификаторами `DailyParam`. Отчёт начнёт брать чужой показатель.

## Замеры и план: экспорт и импорт

`MeasurementsService` — единственный, кто работает в обоих направлениях.

- **Экспорт.** Формирует два шаблона для карточки скважины: `ExportMeasurements` и `ExportPlanRows`. Оба принимают `Ulid` (идентификатор, который хранится строкой).
- **Импорт.** Идёт в другую сторону: `PUT ImportMeasurements` и `PUT ImportPlanRows`. Принимают загруженный `IFormFile` и код формата: `MeasurementsExcelFormatCode` или `PlanExcelFormatCode`. Причина: файлы инклинометрии приходят в нескольких сторонних раскладках.
- **Справочник кодов.** `GetMeasurementsTemplateTypes` и `GetPlanTemplateTypes` перечисляют эти коды для клиента.

Так что шаблоны xlsx здесь описывают только форму *вывода*. Формы ввода перечислены в кодах форматов. Поддержка новой раскладки означает расширение перечисления и разбора, а не шаблонов.

## Отчёты о распределении работ

[WorkDistributionService](../AscLocal.Core/Services/WorkDistribution/WorkDistributionService.cs) отвечает на вопрос «на что ушло время». Ответ строится для карточки скважины и прибора за окно. Формы две: по часам (`work_distribution_template.xlsx`) и по непрерывным периодам (`work_periods_template.xlsx`).

Ось группировки — **режим работы** (`RefWorkModeOperation`), а не буровая операция. Подробнее — [domain.md](domain.md#телеметрия).

Все три его эндпоинта принимают `wellcardId` как `Ulid`, серийный номер прибора и окно. Поэтому они находятся на стыке журнала и телеметрии.

## Генерация по расписанию

[ReportsGenerationJob](../AscLocal.Core/Jobs/ReportsGenerationJob.cs) запускается по cron-выражению из `ReportsGenerationConfig:CronTriggerExpression`. По умолчанию там `0 15 0 ? * * *` — это 00:15 ежедневно. Задание вызывает `GetOrGenerateReport(DateTime.Today.AddDays(-1), null, ct)`: собирает вчерашний отчёт по последнему подключённому прибору.

> **Простыми словами.** cron-выражение — строка-расписание, по которой планировщик Quartz решает, когда запускать задание.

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

> **Осторожно.** Задание отбрасывает свой результат. `GetOrGenerateReport` возвращает `FileDto` с потоком в памяти. Задание игнорирует возвращаемое значение, и ничто не записывает файл куда-либо. Плановый запуск не имеет наблюдаемого результата — он только расходует вычисления.

> **Простыми словами.** Две опции намекают, что файлы всё-таки сохраняются. Обе **мёртвые**. `DailyReportsGenerationOptions` внедряется и в `DailyValuesReportService`, **и** в `ReportsGenerationJob`, и не читается ни тем, ни другим.
>
> Поэтому `PathToReportsDirectory` и `ArchiveDepthMonth` ни на что не влияют. У пути два разных значения по умолчанию: `/var/lib/datavizor/export` в засеянных значениях и `./Отчеты` в `appsettings.json`. Совпадать им было не нужно, ведь никто не читает ни то, ни другое.
>
> Что-то делает только `CronTriggerExpression`. И делает это из [Jobs/Quartz.cs](../AscLocal.Core/Jobs/Quartz.cs), а не из сервиса.

> **Осторожно.** «Не используется» не значит «можно писать что угодно». Обе мёртвые опции проверяет [DailyReportsGenerationOptionsValidator](../AscLocal.Configuration.Shared/Options/AscLocal/Validators/DailyReportsGenerationOptionsValidator.cs), который стоит на `ValidateOnStart()` (проверка при старте хоста).
>
> Путь должен быть синтаксически корректным, а `ArchiveDepthMonth` — лежать в диапазоне 1–36. Мусорное значение в любой из них **уронит старт WebApi**, хотя на поведение отчётов оно не влияет.
>
> Это самый неочевидный способ не поднять хост из всех, что есть в проекте.

> **Зачем это знать.** Отчёты доходят до пользователей только скачиванием из API. Если нужно, чтобы плановый экспорт действительно создавал файлы, это функциональность, которую нужно реализовать, а не настройка, которую нужно поправить.

Две мелкие заметки об этом же задании:

- Триггер несёт и `StartNow()`, и cron-расписание. Побеждает cron, поэтому `StartNow()` ничего не делает.
- `[DisallowConcurrentExecution]` нет, как и у любого задания здесь. Формирование отчётов — самое медленное задание в наборе. Cron, срабатывающий быстрее завершения запуска, будет накладываться сам на себя.

## Авторизация

Эндпоинты отчётов находятся в области Datavizor: `IDT.Datavizor.ReadOnly` стоит и на `ReportController`, и на `WorkDistributionByHourController`.

Экспорт замеров и плана следует политикам своего контроллера: `Editors` для изменений, `IDT.Report.ReadOnly` или `Default` для чтения. См. [api-surface.md](api-surface.md).

Вот что это значит для изоляции данных. Суточный отчёт привязан к прибору и **не** проходит через `FilterByUser`. Поэтому любой пользователь с `IDT.Datavizor.ReadOnly` может запросить отчёт по любому серийному номеру прибора, который сможет назвать.

Эндпоинты распределения работ хуже. Они принимают `Ulid` карточки скважины, а `WorkDistributionService` ищет эту карточку простым `_dbContext.WellCards.FirstOrDefaultAsync(x => x.Id == wellcardId)` — **ни одного `FilterByUser` во всём сервисе**. Пользователь, который может угадать или получить идентификатор карточки другого заказчика, получает данные шапки этой карточки и её распределение работ.

Считайте это известным пробелом, а не проектным решением. Добавьте сужение, если трогаете этот сервис. Нарушаемое правило изложено в [data-access-and-security.md](data-access-and-security.md#правило-для-нового-кода).

## Что проверить, трогая отчёты

- Новое поле отчёта добавили в DTO — добавьте плейсхолдер в xlsx-шаблон.
- Проверьте рабочий каталог процесса: от него зависят пути ко всем пяти шаблонам.
- Помните, что плановый запуск файл не создаёт.
- Трогаете `WorkDistributionService` — добавьте `FilterByUser`.
- Не меняйте числовые значения `DailyParamEnum`.
