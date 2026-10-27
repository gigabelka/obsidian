# Эксплуатация и развёртывание

Эта страница о том, как код доезжает до сервера и что с ним делать дальше. Здесь конвейер CI (непрерывная интеграция: автоматическая сборка и проверка после каждого коммита), публикация без Docker, накат БД, логи, health-check (проверка «я жив») и список известных проблем.

## Коротко для новичка

- В CI пять этапов: `cleanup` → `build-app` → `build-container` → `test-container` → `push-registry`.
- Конвейер работает только на ветке `master` и публикует только `AscLocal.WebApi`.
- `test-container` — единственный автотест: контейнер должен ответить 200 на `GET /swagger/index.html`.
- Тестовый этап ходит в **общую** БД и накатывает на неё миграции.
- Миграции сами применяются только в Development. На проде — SQL-скрипты по порядку.
- Опции из БД не перечитываются: после изменения перезапустите хост.
- `GET /_health` виден только с localhost.
- Учётные данные БД и пароль `admin` закоммичены — считайте их скомпрометированными.

## Конвейер CI

[.gitlab-ci.yml](../.gitlab-ci.yml) — собственный GitLab, тег раннера `srv-gitlabrunner`, каждое задание привязано к `$CI_COMMIT_BRANCH == "master"`. Пять этапов:

| Этап | Что делает |
|---|---|
| `cleanup` | запускает контейнер Alpine, чтобы вернуть владельца рабочей области (`chown`) на uid раннера, освобождая файлы, оставшиеся у root после предыдущих шагов Docker |
| `build-app` | выполняет `dotnet publish AscLocal.WebApi -c Release` внутри контейнера `sdk:8.0`, результат — в `datavizor_artifacts/` (хранится 1 час как артефакт задания). Контейнер запускается **от root** — `--user` в `docker run` не передаётся, — поэтому владельца файлов возвращает отдельный шаг `chown` и этап `cleanup` |
| `build-container` | **генерирует тривиальный Dockerfile построчно через `echo`** (`WORKDIR /app`, `COPY . .`, `EXPOSE 8080`, `ENTRYPOINT ["dotnet","AscLocal.WebApi.dll"]`), собирает его поверх опубликованных артефактов и отправляет `$CI_REGISTRY_IMAGE:$CI_COMMIT_SHORT_SHA`. Базовые образы берутся **не из Docker Hub**, а из зеркал в приватном реестре: `git.ivelabs.ru:5050/datavizor-group/datavizor-server/aspnet:8.0` (и аналогично `sdk:8.0` на этапе сборки) |
| `test-container` | запускает образ на порту 9090 с `ASPNETCORE_ENVIRONMENT=Development` и строкой подключения к **реальной общей БД** (`DB_CONNECTION_STRING` в `variables:`), ждёт 15 с и проверяет, что `GET /swagger/index.html` возвращает 200 |
| `push-registry` | переименовывает тег образа в `YYYYmmdd-HHMM` (время считается в TZ `Asia/Yekaterinburg`) и `latest`, а затем **публикует GitLab Release** через `POST $CI_API_V4_URL/projects/$CI_PROJECT_ID/releases`. Вызов завершается `|| true`, поэтому неудача публикации релиза конвейер не валит. Именно этот шаг наполняет список релизов, на который ссылается шапка корневого [README.md](../README.md) |

```mermaid
graph LR
    A["<b>cleanup</b><br/>Alpine + chown"]
    B["<b>build-app</b><br/>dotnet publish -c Release<br/>→ datavizor_artifacts/"]
    C["<b>build-container</b><br/>Dockerfile генерируется через echo<br/>→ :$CI_COMMIT_SHORT_SHA"]
    D["<b>test-container</b><br/>порт 9090, ASPNETCORE_ENVIRONMENT=Development<br/>GET /swagger/index.html == 200"]
    E["<b>push-registry</b><br/>:YYYYmmdd-HHMM и :latest<br/>+ GitLab Release"]
    DB[("общая БД<br/>DB_CONNECTION_STRING")]

    A --> B --> C --> D --> E
    D -.->|"накатывает миграции<br/>и сидит Identity"| DB

    style D fill:#fff3cd,stroke:#b8860b
```

Что нужно усвоить:

- **Закоммиченный `Dockerfile` — не то, что собирает CI.** CI генерирует свой. Файл репозитория [AscLocal.WebApi/Dockerfile](../AscLocal.WebApi/Dockerfile) (многоэтапный, `sdk:8.0` → `aspnet:8.0`, порты 8080/8081) содержит опечатку в пути на строке 21 — `AscLocl.Sync.Shared/` вместо `AscLocal.Sync.Shared/`, — поэтому его этап restore в таком виде выполниться не может. Исправьте его, прежде чем полагаться на него локально. Dockerfile для `AscLocal.Sync.Server` и `docker-compose` в репозитории нет.
- **Код 200 на `/swagger/index.html` — единственный автоматический тест в репозитории.** Всё остальное проверяется вручную; см. [conventions.md](conventions.md#проверка-изменения-без-тестов).
- **Этап тестирования пишет в общую БД.** Поскольку он запускает контейнер как `Development`, каждый конвейер на `master` применяет миграции обоих контекстов к БД, указанной в `DB_CONNECTION_STRING`, и запускает против неё `IdentityInitializer` — включая `EnsureCreatedAsync()` и учётную запись `admin`. Это окружение — также единственная причина, по которой проверка проходит: вне Development `SwaggerAuthMiddleware` ответил бы 403, а не 200. Так что утверждение «миграции применяются автоматически только в Development» (ниже) справедливо для кода и вводит в заблуждение на практике — CI это процесс Development, направленный на не-девелоперскую БД.
- **Через CI проходит только `AscLocal.WebApi`.** `AscLocal.Sync.Server` конвейером не публикуется, не упаковывается в контейнер и не тестируется.

## Публикация без Docker

```bash
dotnet publish AscLocal.WebApi -c Release -r linux-x64 --self-contained false
dotnet publish AscLocal.Sync.Server -c Release -r linux-x64 --self-contained false
```

**Профилей публикации в репозитории нет** — ни `*.pubxml`, ни папки `PublishProfiles/`. Публикуйте из командной строки, как выше, или создайте профиль локально.

`RuntimeIdentifier` не объявлен ни в одном csproj, так что `-r` выше — единственное место, где указана целевая платформа. Версия, которую клиенты видят через `GET /api/Assembly/GetVersion`, берётся из `AssemblyVersion` в `AscLocal.WebApi.csproj` — это единственное, что при релизе нужно поднимать вручную.

`AscLocal.WebApi.csproj` и `AscLocal.Core.csproj` включают `GenerateDocumentationFile` — описания в Swagger берутся из XML-файлов `AscLocal.Core.xml` и `AscLocal.WebApi.xml`, на которые в `Program.cs` ссылаются **по имени файла**. Переименование проекта молча ломает документацию Swagger; поправьте и `Program.cs`. (У `AscLocal.Sync.Server` нет файла документации, и терять в Swagger нечего.)

WebApi также встраивает пять шаблонов Excel из [AscLocal.WebApi/ExcelTemplates](../AscLocal.WebApi/ExcelTemplates) (суточный отчёт, план, замеры, распределение работ, периоды работ) — они должны поставляться рядом с бинарником.

> **Осторожно.** Пути к шаблонам считаются от рабочего каталога процесса. Подробности — в [reports.md](reports.md#пять-шаблонов).

## Накат БД

Миграции применяются автоматически **только в Development**. Для любого другого окружения применяйте идемпотентные SQL-скрипты по порядку — `config-schema.sql`, `main-schema.sql`, затем `timescaledb.sql`. Полная процедура, включая перегенерацию скриптов, — в [database-and-migrations.md](database-and-migrations.md#накат-в-прод).

> **Простыми словами.** Идемпотентный скрипт можно запускать повторно: он не сломает уже применённые изменения.

```mermaid
graph LR
    N[("свежая БД")]
    S1["1. config-schema.sql<br/>таблица конфигурации + дефолты"]
    S2["2. main-schema.sql<br/>домен + справочные данные<br/>≈4600 строк"]
    S3["3. timescaledb.sql<br/>гипертаблицы, если есть расширение"]
    OK[("схема готова")]
    APP(["только теперь — первый запуск хоста"])
    W(["⚠ скрипт отстаёт на 2 миграции →<br/>догнать dotnet ef database update"])

    N --> S1 --> S2 --> S3 --> OK --> APP
    S2 -.-> W

    style W fill:#f8d7da,stroke:#b22222
```

Порядок важен: запуск хоста до наката приведёт к тому, что `EnsureCreatedAsync()` внутри `IdentityInitializer` создаст схему **без истории миграций**, и она начнёт конфликтовать со скриптами.

Чек-лист перед релизом, затрагивающим модель EF (Entity Framework — слой, который отображает C#-классы на таблицы):

1. Миграция добавлена в нужный проект, стартовый проект — `AscLocal.WebApi`.
2. Соответствующий `--idempotent` скрипт переэкспортирован в `AscLocal.Core/Migrations/Scripts/`.
3. Сгенерированный SQL просмотрен (разрушающие операции, смена типов колонок, перестроение индексов на гипертаблицах).
4. Сделана резервная копия БД.
5. Новые ключи конфигурации есть в `EfConfigurationDefaults` **и** вставляются миграцией для существующих установок ([configuration.md](configuration.md)).

## Конфигурация во время работы

Эксплуатационные настройки живут в БД, а не в файлах на сервере, и **не перечитываются во время работы**: после изменения опции перезапустите хост. Оба контроллера опций предоставляют эндпоинт остановки именно для этого. См. [configuration.md](configuration.md).

## Логирование

Serilog (библиотека структурированного логирования) настраивается секцией `Serilog` в `appsettings.json` каждого хоста (и может быть переопределён из БД):

| Приёмник | Назначение |
|---|---|
| Console | форматированный шаблон вывода |
| File | ежедневная ротация; `logs/log-.log` в `appsettings.json` каждого хоста, тогда как `/var/log/datavizor/`, `/var/log/sync-server/` и `/var/log/devclient/` приходят из значений по умолчанию **в БД** в `EfConfigurationDefaults` (и миграции, которая их засевает) — то есть путь в развёрнутой системе не тот, что в JSON-файле |
| SignalR | хаб `/serilogs`, клиентский метод `ReceiveLogs` — логи в реальном времени в desktop-клиенте |

Обогатители: `FromLogContext`, `WithMachineName`, `WithThreadId`. `Microsoft.EntityFrameworkCore` зафиксирован на `Error`, поэтому логирование команд EF по умолчанию выключено — повышайте его осознанно и временно, при диагностике запроса.

Регистрация: `AddSerilogLogging` в [ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) и в [AscLocal.Sync.Server/DI.cs](../AscLocal.Sync.Server/DI.cs). Небольшое расхождение: WebApi читает метод хаба SignalR из конфигурации, Sync.Server зашивает `"ReceiveLogs"`.

> **Зачем это знать.** Путь к файлу лога в конфигурации и в развёрнутой системе может отличаться. Если логов нет там, где вы ждали, проверьте значение в БД.

## Проверки здоровья

Оба хоста отображают `GET /_health` с писателем ответов HealthChecks-UI и `.RequireHost("localhost", "127.0.0.1")` — снаружи машины он **недоступен**, поэтому внешнему мониторингу нужен локальный агент или правило на обратном прокси.

> **Простыми словами.** Health-check — эндпоинт, который отвечает «я жив» и заодно проверяет зависимости.

| Хост | Проверки |
|---|---|
| WebApi | `Database` (Npgsql) и `DevClient` — [DevClientHealthCheck.cs](../AscLocal.Core/Health/DevClientHealthCheck.cs) отправляет ping подключённому опроснику по `DevClientHub` и сообщает задержку обмена |
| Sync.Server | `Database` (Npgsql) |

## Заметки о сети и хостинге

- Оба хоста вызывают `UseForwardedHeaders` (`XForwardedFor | XForwardedProto`) и применяют **полностью разрешающую политику CORS** (CORS — правила, какому сайту разрешено обращаться к API; здесь любой источник с учётными данными). Для развёртывания в локальной сети за обратным прокси это намеренно; выставлять так напрямую в интернет небезопасно.
- Политика cookie в WebApi устанавливает `SameSite=None` для запросов по HTTPS, чтобы desktop-клиент с другого источника сохранял сессию.
- В `Program.cs` **WebApi** настройка CORS/forwarded-headers зарегистрирована *после* отображения эндпоинтов. Это работает, но необычно — не «наводите порядок» без проверки кросс-доменным клиентом. `AscLocal.Sync.Server` делает по-обычному и регистрирует оба *до* `MapHub`, так что здесь два хоста действительно различаются.

## Известные проблемы

Все они реальны и актуальны — о них стоит знать с первого дня.

| Проблема | Где | Влияние |
|---|---|---|
| Учётные данные БД закоммичены | `appsettings.json` обоих хостов, `variables:` в `.gitlab-ci.yml` | считайте учётные данные скомпрометированными; перенесите их в переменные окружения или хранилище секретов |
| Начальный пароль admin зашит | [IdentityInitializer.cs](../AscLocal.WebApi/Extensions/Identity/IdentityInitializer.cs) | учётная запись `admin` создаётся с известным паролем в каждой свежей БД; на общих окружениях немедленно смените его |
| Закоммиченный Dockerfile не собирается | [AscLocal.WebApi/Dockerfile](../AscLocal.WebApi/Dockerfile) строка 21 | опечатка в пути `AscLocl.Sync.Shared/`; на CI это не влияет, потому что он генерирует свой Dockerfile |
| Нет `[DisallowConcurrentExecution]` у заданий Quartz | [Jobs/Quartz.cs](../AscLocal.Core/Jobs/Quartz.cs) | секундное задание, начавшее блокироваться, будет накладываться само на себя; держите такие задания только на кэшах |
| Конфигурация никогда не перечитывается | [EfConfigurationProvider.cs](../AscLocal.Configuration.Shared/Services/EfConfigurationProvider.cs) | любое изменение опции требует перезапуска |
| PUT опции не вставляет новые ключи | [OptionsServiceBase.cs](../AscLocal.Core/Services/Options/OptionsServiceBase.cs) | ключ, отсутствующий в таблице, нельзя создать через API |
| `ConfigureAndAddProblemDetails()` определён, но не вызывается | [ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) | мёртвый код; `AddProblemDetails()` тоже не вызывается, поэтому обогащение `traceId`/`timestamp`/`instance` до ответа не доходит — клиенты получают то, что `GetProblemDetails` строит из `Problem()` / `ValidationProblem()` |
| `WorkDistributionService` запрашивает карточки скважин без `FilterByUser` | [WorkDistributionService.cs](../AscLocal.Core/Services/WorkDistribution/WorkDistributionService.cs) | его эндпоинты отвечают по любому идентификатору карточки скважины, игнорируя привязки вызывающего |
| Плановая генерация отчётов ничего не производит | [ReportsGenerationJob.cs](../AscLocal.Core/Jobs/ReportsGenerationJob.cs) | задание отбрасывает сформированный файл; `PathToReportsDirectory` и `ArchiveDepthMonth` не читаются никогда |
| `Quartz.SetScheduler()` не вызывается никогда | [Jobs/Quartz.cs](../AscLocal.Core/Jobs/Quartz.cs) | статическое `Quartz.Scheduler` всегда `null`; код, обращающийся к нему, чтобы запустить задание, бросит исключение |
| Опции DevClient не валидируются при старте | [ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) | их шесть `IValidateOptions<T>` срабатывают только при сохранении оператором, поэтому неверное значение, лежащее в таблице, обнаружит прибор, а не хост |
| CI применяет миграции к общей БД | этап `test-container` в [.gitlab-ci.yml](../.gitlab-ci.yml) | этап запускает образ как `Development` против БД из `DB_CONNECTION_STRING`, поэтому каждый конвейер `master` мигрирует её и запускает на ней `IdentityInitializer` |
| Старт падает с непрозрачным `NullReferenceException`, если нет `ReportsGenerationConfig` | [ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs) → [Jobs/Quartz.cs](../AscLocal.Core/Jobs/Quartz.cs) | секция привязывается через `.Get<DailyReportsGenerationOptions>()`, который возвращает `null`, а cron-выражение затем читается из него |
| **`main-schema.sql` отстаёт от миграций на две** | [Migrations/Scripts](../AscLocal.Core/Migrations/Scripts) | в скрипте история до `20260903120630`, а в коде есть ещё `20260924070739_ChannelsValuesNew_Duplicate` и `20260928070700_Remove_ChartsConfs_Tables_And_Add_ClientConfs_Tables`. **Накат скриптами на свежую БД сейчас даёт неполную схему** — без гипертаблицы `channels_values_new` и без таблиц клиентских конфигураций. См. [database-and-migrations.md](database-and-migrations.md#работа-с-миграциями) |
| `WellWorksService.UpdateOperationsPartially` пишет без проверок | [WellWorksService.cs](../AscLocal.Core/Services/Central/WellWorks/WellWorksService.cs) | единственный **изменяющий** путь без `FilterByUser` и без `[Authorize]` на действии: роль только для чтения патчит операции любой карточки, причём поля задаются рефлексией по строковому имени из тела запроса |
| Чтение `WellCards` без сужения в архиве и каналах | [ChannelService.cs](../AscLocal.Core/Services/Channel/ChannelService.cs), [ArchiveDataRetrievalService.cs](../AscLocal.Core/Services/Archive/ArchiveDataRetrievalService.cs) | подставив чужой `wellCardId`, клиент получает контекст чужой карточки — тот же класс проблемы, что у `WorkDistributionService` |
| Мёртвые опции отчётов всё равно валидируются при старте | [DailyReportsGenerationOptionsValidator.cs](../AscLocal.Configuration.Shared/Options/AscLocal/Validators/DailyReportsGenerationOptionsValidator.cs) | `PathToReportsDirectory` и `ArchiveDepthMonth` ни на что не влияют, но стоят на `ValidateOnStart()`: мусорное значение роняет старт WebApi |
| `TimeSendingJob` глотает исключения | [TimeSendingJob.cs](../AscLocal.Core/Jobs/SignalR/TimeSendingJob.cs) | пустой `catch { }`: сбой рассылки времени сервера не попадёт ни в логи, ни в метрики |
| Пути шаблонов xlsx относительны рабочего каталога | [StaticData/FileConstants.cs](../AscLocal.Core/StaticData/FileConstants.cs) | все отчёты падают, если процесс запущен из другого каталога (systemd без `WorkingDirectory=`, контейнер с другим `WORKDIR`) |
