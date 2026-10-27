# Быстрый старт

## Требования

| Требование | Примечания |
|---|---|
| .NET SDK 9.0.200 или новее | Проекты нацелены на `net8.0` (уровень языка C# 12), но решение лежит в файле [AscLocal.slnx](../AscLocal.slnx), а `dotnet build` понимает формат `.slnx` только начиная с SDK 9.0.200. `global.json` нет, поэтому используется любой установленный SDK — одним лишь .NET 8 SDK решение не открыть (отдельные `.csproj` при этом собираются) |
| PostgreSQL 14+ | Одна БД обслуживает оба хоста и оба `DbContext` |
| Расширение TimescaleDB | Локально необязательно, в проде ожидается. Работает два разных механизма: миграция превращает `channels_values_new` в гипертаблицу под условием `extname = 'timescaledb'`, поэтому на обычном PostgreSQL миграции всё равно проходят, а `channels_values` обрабатывается вручную написанным `Migrations/Scripts/timescaledb.sql` — см. [database-and-migrations.md](database-and-migrations.md#timescaledb) |
| Инструменты EF Core | Локальный манифест инструментов: [AscLocal.WebApi/.config/dotnet-tools.json](../AscLocal.WebApi/.config/dotnet-tools.json) → `dotnet tool restore --tool-manifest AscLocal.WebApi/.config/dotnet-tools.json` (голый `dotnet tool restore` из корня репозитория манифест не находит) |

## Сборка

```bash
dotnet build AscLocal.slnx
```

Версии пакетов в `.csproj` **не** указываются — они централизованно зафиксированы в
[Directory.Packages.props](../Directory.Packages.props). Новый пакет добавляется так: `PackageVersion`
туда и `PackageReference` без версии в проект.

Тестовых проектов в репозитории нет. Что CI проверяет вместо тестов — в
[operations-and-deployment.md](operations-and-deployment.md#конвейер-ci), а ручной цикл проверки,
который выполняется вместо тестов, — в
[conventions.md](conventions.md#проверка-изменения-без-тестов).

## Настройка подключения к БД

`ConnectionStrings:DefaultConnection` в
[AscLocal.WebApi/appsettings.Development.json](../AscLocal.WebApi/appsettings.Development.json)
указывает на локальный экземпляр PostgreSQL. Перед первым запуском направьте его на свою БД; этот
же ключ читают оба хоста и design-time фабрики, которыми пользуется `dotnet ef`.

Всё остальное настраивается из БД, а не из JSON — прочитайте
[configuration.md](configuration.md), прежде чем искать настройку в `appsettings.json`.

## Запуск

### WebApi

```bash
dotnet run --project AscLocal.WebApi --launch-profile "WebApi.DEVELOPMENT"
```

| Профиль | Окружение | URL |
|---|---|---|
| `WebApi.DEVELOPMENT` | Development | `http://localhost:5000`, открывает `/swagger` |
| `WebApi.STAGING` | Staging | `http://localhost:5000`, открывает `/swagger` |
| `AscLocal.WebApi LocalDB` | Development | `http://localhost:5000`, открывает `/swagger` |
| `IIS Express` | Development | `http://localhost:36458` (SSL 44344), открывает `/swagger` |
| `Container (Dockerfile)` | — | порты контейнера 8080 / 8081 |

### Sync.Server

```bash
dotnet run --project AscLocal.Sync.Server --launch-profile "https"
```

Профили: `http` на `:5292`, `https` на `:7241` (+ `:5292`) и ещё `IIS Express` на `:55359`
(SSL 44316). Все они открывают браузер на `/swagger`. Профили лежат в
`Properties/launchSettings.json` каждого хоста.

### Оба сразу

Составного профиля запуска в репозитории нет. Мультистарт Visual Studio хранится в
`*.slnLaunch.user`, а `.gitignore` исключает `*.user`, поэтому профиль
**«SyncServer + WebApi»** создаётся локально — в репозиторий он не попадёт, а упоминания о нём
в старых документах не соответствуют файлу, который можно получить из репозитория.

Из командной строки — две команды выше в двух терминалах.

В любом случае учтите: WebApi *работает как* клиент синхронизации, только если
`SynchronizationClientConnectionOptions:Enabled` равно `true`, а по умолчанию там `false` —
одного запуска обоих хостов недостаточно, чтобы увидеть трафик.

## Что происходит при первом старте

Пройдите по [AscLocal.WebApi/Program.cs](../AscLocal.WebApi/Program.cs) — порядок важен:

```mermaid
sequenceDiagram
    autonumber
    participant H as хост WebApi
    participant DB as PostgreSQL
    participant CV as configuration_values
    participant ID as Identity

    H->>CV: AddConfigurationFromDbForDatavizor<br/>(ещё до builder.Build())
    alt строк для Datavizor нет
        CV-->>H: пусто
        H->>CV: вставить дефолты из EfConfigurationDefaults
    end
    CV-->>H: ключи конфигурации (перекрывают appsettings.json)
    H->>H: Add* — сборка DI, в том числе по флагам
    opt только Development
        H->>DB: ApplyMigraions(): Migrate() конфигурации, затем домена
    end
    H->>ID: InitIdentityDbData() — в ЛЮБОМ окружении
    ID->>DB: EnsureCreatedAsync()
    ID->>DB: недостающие роли из RoleNames.Names
    ID->>DB: пользователь admin, если его нет
    H->>H: RunAsync — слушает http://localhost:5000
```

1. `AddConfigurationFromDbForDatavizor` добавляет источник конфигурации из БД **поверх**
   `appsettings.json`, поэтому значения из БД побеждают. Если в таблице `configuration_values`
   для приложения нет строк, провайдер сам вставляет свои значения по умолчанию.
2. DI собирается расширениями `Add*` в
   [ServiceCollectionExtensions.cs](../AscLocal.WebApi/Extensions/ServiceCollectionExtensions.cs).
3. **Только в Development** `ApplyMigraions()` (да, именно с такой опечаткой) применяет миграции
   `EfConfigurationDbContext`, а затем `ApplicationDbContext`. В Staging/Production миграции
   автоматически не применяются — SQL-скрипты накатываются вручную, см.
   [database-and-migrations.md](database-and-migrations.md#накат-в-прод).
4. `IdentityInitializer.InitIdentityDbData()` выполняется **всегда, в любом окружении**: вызывает
   `EnsureCreatedAsync()`, затем создаёт недостающие роли из `RoleNames.Names` и пользователя
   `admin`, если его ещё нет. Два следствия: начальный пароль зашит в
   [IdentityInitializer.cs](../AscLocal.WebApi/Extensions/Identity/IdentityInitializer.cs) — на
   любом общем окружении его нужно сразу сменить, — а запуск хоста против *пустой* БД не в
   Development создаст схему без истории миграций, которая потом конфликтует с SQL-скриптами.
   Сначала накатывайте скрипты.

## Проверка, что всё поднялось

| Проверка | Эндпоинт |
|---|---|
| Swagger UI (WebApi) | `http://localhost:5000/swagger` — в Development открыт всем, в остальных окружениях нужна роль `Admin` |
| Swagger UI (Sync.Server) | подключён **только** в Development и без какой-либо авторизации |
| Health | `GET /_health` — на обоих хостах ограничен `localhost` / `127.0.0.1`. В WebApi проверяет PostgreSQL **и** выполняет пробный обмен с DevClient; на сервере синхронизации — только PostgreSQL |
| Логи в реальном времени | SignalR-хаб `/serilogs` на обоих хостах |
| Версия | `GET /api/Assembly/GetVersion` (анонимно) |
| Роль установки | `GET /api/Assembly/IsMonitoringServer` (анонимно) — `true` на центральной установке |
| Сервер синхронизации слушает | `GET api/test/ping?ping=hi` → `hi pong`; в отличие от `/_health` не ограничен по хосту, поэтому это единственный эндпоинт сервера синхронизации, доступный снаружи |

Вход — `POST /api/Account/login` (анонимный эндпоинт). Аутентификация — cookie, схема
`Identity.Application`; «Try it out» в Swagger работает после установки cookie.

## С чего начать чтение кода

| Что нужно понять | Откуда начать |
|---|---|
| Типичный запрос | любой контроллер в [AscLocal.WebApi/Controllers](../AscLocal.WebApi/Controllers) → его сервис в [AscLocal.Core/Services](../AscLocal.Core/Services) |
| Модель данных | [ApplicationDbContext.cs](../AscLocal.Core/Data/ApplicationDbContext.cs) |
| Живая телеметрия | вход — [DevClientHub](../AscLocal.Core/Hubs/DevClientHub), кэши — [Services/Cache](../AscLocal.Core/Services/Cache), выход — [Jobs/SignalR](../AscLocal.Core/Jobs/SignalR) |
| Фоновая работа | [Jobs/Quartz.cs](../AscLocal.Core/Jobs/Quartz.cs) |
| Синхронизация | [AscLocal.Sync.Shared/Batch.cs](../AscLocal.Sync.Shared/Batch.cs), затем [synchronization.md](synchronization.md) |
